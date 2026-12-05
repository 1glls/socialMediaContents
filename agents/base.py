"""Agent local à rôle fixe : prompt système + sortie JSON imposée (schéma Ollama `format`) + validation par le code.

Un agent ne décide jamais de l'enchaînement : c'est le code Python qui l'appelle, valide sa réponse et la range.
Cycle d'un appel :
    1. modèle principal, jusqu'à `essais` fois ; à chaque échec, l'erreur de validation lui est renvoyée ;
    2. modèle de repli (s'il est défini), même cycle ;
    3. sinon : None, et l'échec est noté dans le journal (le chapitre est signalé dans le rapport).

Transport : API native d'Ollama (/api/chat), ou un `decoupage.llm.LLMClient` déjà initialisé (autre serveur
compatible OpenAI, Anthropic), auquel cas le schéma est seulement décrit dans le prompt.
"""
import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

import requests

from decoupage import consommation
from decoupage import progression as prog
import yaml

FICHIER_MODELES = Path(__file__).with_name("modeles.yaml")


def reglages(fichier=FICHIER_MODELES):
    return yaml.safe_load(Path(fichier).read_text(encoding="utf-8")) or {}


def url_ollama(base=None):
    """ "http://localhost:11434/v1" (style OpenAI) → "http://localhost:11434"."""
    base = base or reglages().get("ollama_url", "http://localhost:11434")
    return re.sub(r"/v1/?$", "", base.rstrip("/"))


def extraire_json(texte):
    """Premier objet JSON d'une réponse (tolère du texte ou des balises ```json autour)."""
    texte = re.sub(r"<think>.*?</think>", "", texte or "", flags=re.S)
    m = re.search(r"\{.*\}", texte, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return None


@dataclass
class Agent:
    role: str                                  # clé dans modeles.yaml (redacteur, monteur, ...)
    systeme: str                               # consignes permanentes du rôle
    schema: dict                               # schéma JSON de la réponse
    valider: object = None                     # fonction (réponse, contexte) -> liste d'erreurs (vide = valide)
    essais: int = 3
    client: object = None                      # LLMClient facultatif (sinon Ollama natif)
    journal: list = field(default_factory=list)

    def __post_init__(self):
        r = reglages()
        self.base = url_ollama(r.get("ollama_url"))
        self.r = {**r.get("defaut", {}), **r.get("roles", {}).get(self.role, {})}

    # ------------------------------------------------------------------ transport
    def _ollama(self, modele, messages):
        options = {"temperature": self.r.get("temperature", 0.2), "num_ctx": self.r.get("num_ctx", 8192),
                   "num_predict": self.r.get("max_tokens", 900)}
        corps = {"model": modele, "messages": messages, "stream": False, "format": self.schema, "options": options,
                 "keep_alive": self.r.get("keep_alive", "10m")}
        if "think" in self.r and self._reflechit(modele):    # qwen3... : false = réponse directe ; refusé par les autres
            corps["think"] = self.r["think"]
        rep = requests.post(f"{self.base}/api/chat", json=corps, timeout=self.r.get("timeout", 1800))
        rep.raise_for_status()
        d = rep.json()
        return d["message"]["content"], {"tokens_entree": d.get("prompt_eval_count"), "tokens_sortie": d.get("eval_count")}

    def _reflechit(self, modele):
        """Le modèle sait-il « réfléchir » (capacité thinking d'Ollama) ?"""
        try:
            rep = requests.post(f"{self.base}/api/show", json={"model": modele}, timeout=30)
            return "thinking" in (rep.json().get("capabilities") or [])
        except (requests.RequestException, ValueError):
            return False

    def installes(self):
        """Noms des modèles présents dans Ollama ; None si le serveur ne répond pas."""
        try:
            noms = [m["name"] for m in requests.get(f"{self.base}/api/tags", timeout=10).json().get("models", [])]
        except (requests.RequestException, ValueError, KeyError):
            return None
        return noms + [n.removesuffix(":latest") for n in noms]

    def modeles(self):
        """Modèle principal puis repli, sans ceux qui ne sont pas installés (ex. modèle pas encore téléchargé)."""
        m = [self.r.get("modele")] + ([self.r["repli"]] if self.r.get("repli") and self.r["repli"] != self.r.get("modele") else [])
        if self.client is not None:
            return m
        inst = self.installes()
        presents = [x for x in m if inst is None or x in inst]
        if inst is not None and len(presents) < len(m):
            print(f"   [{self.role}] absent(s) d'Ollama, ignoré(s) : {', '.join(x for x in m if x not in presents)}")
        return presents or m

    def _client(self, messages):
        prompt = "\n\n".join(m["content"] for m in messages)
        prompt += "\n\nRéponds UNIQUEMENT par un objet JSON conforme à ce schéma :\n" + json.dumps(self.schema, ensure_ascii=False)
        return self.client.call(prompt, max_tokens=self.r.get("max_tokens", 900)), {}

    def appeler(self, modele, messages):
        if self.client is not None:
            return self._client(messages)
        return self._ollama(modele, messages)

    # ------------------------------------------------------------------ cycle
    def executer(self, demande, contexte=None, cle="", images=None):
        """Réponse validée (dict) ou None. `cle` identifie l'appel dans le journal (ex. « chapitre 3 »).
        `images` : images jointes à la demande, en base64 (modèle qui voit les images, Ollama seulement).

        `self.derniere` garde la dernière réponse JSON lue, même refusée (banc d'essai, diagnostic)."""
        self.derniere = None
        for modele in self.modeles():
            messages = [{"role": "system", "content": self.systeme},
                        {"role": "user", "content": demande, **({"images": list(images)} if images else {})}]
            for essai in range(1, self.essais + 1):
                t0 = time.time()
                try:
                    texte, info = self.appeler(modele, messages)
                except Exception as e:                       # serveur coupé, délai dépassé, mémoire saturée
                    self._noter(cle, modele, essai, time.time() - t0, [f"appel impossible : {type(e).__name__} {str(e)[:120]}"], {})
                    time.sleep(self.r.get("pause_erreur", 20))
                    continue
                if self.client is None:                      # LLMClient : compté dans decoupage.llm
                    consommation.noter("local", modele, info.get("tokens_entree"), info.get("tokens_sortie"),
                                       tache=self.role, detail=cle, secondes=time.time() - t0)
                d = extraire_json(texte)
                self.derniere = d if d is not None else self.derniere
                erreurs = ["réponse qui n'est pas un objet JSON"] if d is None else list(self.valider(d, contexte) if self.valider else [])
                self._noter(cle, modele, essai, time.time() - t0, erreurs, info)
                if not erreurs:
                    return d
                messages += [{"role": "assistant", "content": texte},
                             {"role": "user", "content": "Ta réponse a ces erreurs :\n- " + "\n- ".join(erreurs)
                              + "\nCorrige-les et renvoie l'objet JSON complet."}]
        return None

    def _noter(self, cle, modele, essai, duree, erreurs, info):
        self.journal.append({"role": self.role, "cle": cle, "modele": modele or "client", "essai": essai,
                             "secondes": round(duree, 1), "ok": not erreurs, "erreurs": erreurs, **info})
        prog.info(modele=modele or "client")
        prog.avance(None, None, f"{cle} · {self.role} · essai {essai}" + ("" if not erreurs else " (à corriger)"), force=True)
        etat = "ok" if not erreurs else "; ".join(erreurs)[:160]
        print(f"   [{self.role} · {modele or 'client'} · essai {essai}] {duree:.0f} s · {etat}", flush=True)

    def decharger(self):
        """Libère la RAM (keep_alive=0) avant un rendu Chrome / ffmpeg."""
        if self.client is not None:
            return
        for modele in {self.r.get("modele"), self.r.get("repli")} - {None, ""}:
            try:
                requests.post(f"{self.base}/api/generate", json={"model": modele, "keep_alive": 0}, timeout=30)
            except requests.RequestException:
                pass


def sauver_journal(path, journal):
    """Ajoute les entrées au journal JSON (un fichier par vidéo : outputs/<video>/montage/agents_journal.json)."""
    path = Path(path)
    ancien = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    path.write_text(json.dumps(ancien + journal, ensure_ascii=False, indent=1), encoding="utf-8")
