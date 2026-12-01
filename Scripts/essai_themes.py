"""Rejoue l'étape « thèmes » du pipeline 1 avec un autre modèle Ollama, sans toucher à sections.json.

    python Scripts/essai_themes.py outputs/cpj2026-day1 qwen3:14b

Résultat : outputs/<video>/essai_modeles/themes_<modele>.json (temps par appel, tokens, sections), à comparer avec
sections.json (modèle actuel).
"""
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from decoupage.boundaries import initial_sections          # noqa: E402
from decoupage.config import Config                        # noqa: E402
from decoupage.environment import Env, detect_torch        # noqa: E402
from decoupage.llm import LLMClient                        # noqa: E402
from decoupage.themes import assemble_sections             # noqa: E402
from decoupage.utils import load_json                      # noqa: E402


def main():
    video, modele = Path(sys.argv[1]), sys.argv[2]
    sortie = video / "essai_modeles" / f"themes_{modele.replace(':', '-')}.json"
    sortie.parent.mkdir(exist_ok=True)
    torch, _ = detect_torch()
    cfg = Config(LLM_BACKEND="openai", LLM_MODEL=modele)
    env = Env(in_colab=False, has_cuda=False, device="cpu", gpu_name=None, cpu_threads=os.cpu_count(), whisper_model="",
              cpu_fallback_model="", work=Path("outputs"), download_dir=Path("data"), torch=torch)
    units = load_json(video / "transcript.json")["units"]
    t0 = time.time()
    raw = initial_sections(units, cfg, env)
    t1 = time.time()
    print(f"{len(raw)} sections initiales en {t1 - t0:.0f} s", flush=True)
    llm = LLMClient(cfg, env)
    llm.init()
    appels, orig = [], llm.call

    def call(prompt, max_tokens=700):
        a = time.time()
        r = orig(prompt, max_tokens)
        appels.append(round(time.time() - a, 1))
        print(f"   appel {len(appels)} : {appels[-1]:.0f} s", flush=True)
        return r

    llm.call = call
    secs = assemble_sections(units, raw, cfg, env, llm)
    t2 = time.time()
    llm.free()
    res = {"modele": modele, "sections_initiales": len(raw), "secondes_vecteurs": round(t1 - t0),
           "secondes_llm": round(t2 - t1), "appels": appels, "tokens_entree_max": getattr(llm, "tokens_max", None),
           "methodes": {m: sum(s["method"] == m for s in secs) for m in {s["method"] for s in secs}},
           "sections": [{k: s.get(k) for k in ("id", "start", "end", "theme", "chapter_title", "description", "part_of",
                                                "method")} for s in secs]}
    sortie.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k != "sections"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
