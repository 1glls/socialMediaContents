"""Moteur de rédaction : un seul objet `LLMClient` pour les backends transformers (GPU), openai (Ollama, LM Studio...) et anthropic."""
import gc

import requests

from . import consommation
from .environment import free_gpu
from .utils import get_secret, quiet_hf_downloads


class LLMClient:
    def __init__(self, cfg, env):
        self.cfg, self.env = cfg, env
        self.mode = "none"
        self.tok = None
        self.model = None

    # ------------------------- serveurs openai-compatibles -------------------
    def openai_headers(self):
        key = self.cfg.LLM_API_KEY or get_secret("OPENAI_API_KEY") or ""
        return {"Content-Type": "application/json", **({"Authorization": f"Bearer {key}"} if key else {})}

    def ollama_base(self):
        """URL d'Ollama si LLM_BASE_URL pointe sur lui (API native : contexte, réflexion, JSON imposé), sinon None."""
        base = self.cfg.LLM_BASE_URL.rstrip("/").removesuffix("/v1")
        try:
            return base if requests.get(base + "/api/version", timeout=3).ok else None
        except Exception:
            return None

    def ollama_call(self, prompt, max_tokens):
        cfg = self.cfg
        corps = {"model": cfg.LLM_MODEL, "messages": [{"role": "user", "content": prompt}], "stream": False,
                 "format": "json", "keep_alive": "10m",
                 "options": {"temperature": 0.2, "num_predict": max_tokens, "num_ctx": getattr(cfg, "LLM_NUM_CTX", 12288)}}
        if self.reflechit:
            corps["think"] = False            # qwen3... : réponse directe, sans « réflexion » (bien plus rapide)
        r = requests.post(self.ollama + "/api/chat", json=corps, timeout=1800)
        r.raise_for_status()
        d = r.json()
        consommation.noter("local", cfg.LLM_MODEL, d.get("prompt_eval_count"), d.get("eval_count"))
        self.tokens_max = max(getattr(self, "tokens_max", 0), d.get("prompt_eval_count") or 0)
        self.tokens_total = getattr(self, "tokens_total", 0) + (d.get("prompt_eval_count") or 0) + (d.get("eval_count") or 0)
        return d["message"]["content"]

    def openai_up(self):
        try:
            return requests.get(self.cfg.LLM_BASE_URL.rstrip("/") + "/models", headers=self.openai_headers(), timeout=3).ok
        except Exception:
            return False

    # ------------------------- modèle local transformers ---------------------
    def load_hf_llm(self):
        import transformers
        from transformers import AutoTokenizer, AutoModelForCausalLM
        from packaging.version import Version
        quiet_hf_downloads()          # téléchargement de ~15 Go : pas de barre (voir utils.quiet_hf_downloads)
        cfg, env = self.cfg, self.env
        torch = env.torch
        dtype_key = "dtype" if Version(transformers.__version__.split("+")[0]) >= Version("4.56") else "torch_dtype"
        print(f"Chargement de {cfg.LLM_HF_MODEL} ({'4 bits' if env.has_cuda and cfg.LLM_4BIT else 'précision réduite'}) ...")
        tok = AutoTokenizer.from_pretrained(cfg.LLM_HF_MODEL)
        kwargs = {"device_map": "auto"}
        if env.has_cuda and cfg.LLM_4BIT:
            from transformers import BitsAndBytesConfig
            kwargs["quantization_config"] = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                                                               bnb_4bit_compute_dtype=torch.float16)
        else:
            kwargs[dtype_key] = torch.float16 if env.has_cuda else torch.bfloat16
        model = AutoModelForCausalLM.from_pretrained(cfg.LLM_HF_MODEL, **kwargs)
        model.eval()
        return tok, model

    # ------------------------- cycle de vie ------------------------------------
    def init(self):
        cfg = self.cfg
        mode = cfg.LLM_BACKEND
        if mode == "auto":
            mode = "transformers" if self.env.has_cuda else ("openai" if self.openai_up() else "none")
        if mode == "openai" and not self.openai_up():
            print(f"Serveur LLM injoignable ({cfg.LLM_BASE_URL}) : repli sur le résumé extractif.")
            mode = "none"
        if mode == "anthropic" and not get_secret("ANTHROPIC_API_KEY"):
            print("Clé ANTHROPIC_API_KEY introuvable : repli sur le résumé extractif.")
            mode = "none"
        if mode == "transformers":
            try:
                self.tok, self.model = self.load_hf_llm()
            except Exception as e:
                print("Chargement du LLM impossible :", str(e)[:300], "\nRepli sur le résumé extractif.")
                mode = "none"
        self.mode = mode
        self.ollama = self.ollama_base() if mode == "openai" else None
        self.reflechit = False
        if self.ollama:
            try:
                caps = requests.post(self.ollama + "/api/show", json={"model": cfg.LLM_MODEL}, timeout=30).json()
                self.reflechit = "thinking" in (caps.get("capabilities") or [])
            except Exception:
                pass
        print("Moteur de rédaction :", {"none": "aucun (résumé extractif)"}.get(mode, mode)
              + (f" · Ollama natif, {cfg.LLM_MODEL}, contexte {getattr(cfg, 'LLM_NUM_CTX', 12288)}" if self.ollama else ""))

    def free(self):
        if getattr(self, "ollama", None):          # libère la RAM du serveur Ollama
            try:
                requests.post(self.ollama + "/api/generate", json={"model": self.cfg.LLM_MODEL, "keep_alive": 0}, timeout=30)
            except Exception:
                pass
        self.tok = self.model = None
        gc.collect()
        free_gpu(self.env)

    # ------------------------- appel ---------------------------------------------
    def call(self, prompt, max_tokens=700):
        cfg = self.cfg
        if self.mode == "transformers":
            torch = self.env.torch
            tok, model = self.tok, self.model
            enc = tok.apply_chat_template([{"role": "user", "content": prompt}], add_generation_prompt=True,
                                          return_tensors="pt", return_dict=True)
            enc = {k: v.to(model.device) for k, v in enc.items()}
            with torch.no_grad():
                out = model.generate(**enc, max_new_tokens=max_tokens, do_sample=False)
            n_in = enc["input_ids"].shape[1]
            consommation.noter("local", cfg.LLM_HF_MODEL, n_in, out.shape[1] - n_in)
            return tok.decode(out[0][enc["input_ids"].shape[1]:], skip_special_tokens=True)
        if self.mode == "openai" and getattr(self, "ollama", None):
            return self.ollama_call(prompt, max_tokens)
        if self.mode == "openai":
            r = requests.post(cfg.LLM_BASE_URL.rstrip("/") + "/chat/completions", headers=self.openai_headers(), timeout=1200,
                              json={"model": cfg.LLM_MODEL, "temperature": 0.2, "max_tokens": max_tokens,
                                    "messages": [{"role": "user", "content": prompt}]})
            r.raise_for_status()
            u = r.json().get("usage") or {}
            consommation.noter("local", cfg.LLM_MODEL, u.get("prompt_tokens"), u.get("completion_tokens"))
            return r.json()["choices"][0]["message"]["content"]
        if self.mode == "anthropic":
            r = requests.post(cfg.ANTHROPIC_URL, timeout=600,
                              headers={"x-api-key": get_secret("ANTHROPIC_API_KEY"), "anthropic-version": "2023-06-01",
                                       "content-type": "application/json"},
                              json={"model": cfg.ANTHROPIC_MODEL, "max_tokens": max_tokens, "temperature": 0.2,
                                    "messages": [{"role": "user", "content": prompt}]})
            r.raise_for_status()
            u = r.json().get("usage") or {}
            consommation.noter("claude", cfg.ANTHROPIC_MODEL, u.get("input_tokens"), u.get("output_tokens"))
            return "".join(b.get("text", "") for b in r.json()["content"] if b.get("type") == "text")
        raise RuntimeError("Aucun LLM actif")
