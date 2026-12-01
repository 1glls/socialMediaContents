"""Banc d'essai des agents locaux : chaque modèle candidat sur des chapitres DÉJÀ publiés, comparé aux textes définitifs.

    python Scripts/banc_agents.py outputs/cpj2026-day1 --sections 3,7,13 --modeles qwen2.5-7b-12k,qwen3:8b

Mesures par modèle et par rôle :
- réponses valides du premier coup / après nouvel essai, temps et tokens (journal des agents) ;
- Rédacteur : ressemblance (mots communs, 0-1) des titres et de la description avec tes textes, même référence biblique ;
- Monteur : recouvrement de l'extrait avec le tien (0-1), écart du début réel (s), nombre de sous-parties.
Résultat : outputs/<video>/montage/banc_agents.md (tableau) et banc_agents.json (toutes les propositions, à lire).
Rien n'est écrit dans textes.yaml.
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agents import roles                                               # noqa: E402
from decoupage.utils import load_json                                  # noqa: E402
from montage import pipeline as P, series as S, textes                 # noqa: E402
from montage.bible import ressemblance                                 # noqa: E402
from montage.config import MontageConfig                               # noqa: E402


def recouvrement(a, b):
    """Intersection / union de deux intervalles (secondes), 0 si l'un manque."""
    if not a or not b:
        return 0.0
    inter = max(0.0, min(a[1], b[1]) - max(a[0], b[0]))
    union = max(a[1], b[1]) - min(a[0], b[0])
    return round(inter / union, 2) if union > 0 else 0.0


def moyenne(v):
    v = [x for x in v if x is not None]
    return round(sum(v) / len(v), 2) if v else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video_dir")
    ap.add_argument("--sections", default="3,7,13")
    ap.add_argument("--modeles", default="qwen2.5-7b-12k")
    ap.add_argument("--roles", default="redacteur,monteur")
    a = ap.parse_args()
    sids = [int(x) for x in a.sections.split(",")]
    cfg = MontageConfig(VIDEO_DIR=a.video_dir, SECTIONS=sids)
    ctx = P.charger(cfg)
    ref = textes.charger(cfg.montage_dir / "textes.yaml")["chapitres"]
    units = load_json(cfg.video_dir / "transcript.json")["units"]
    langues = ctx.chaine["sous_titres"].get("langues", ["fr"])
    resultats, propositions = [], []
    for modele in a.modeles.split(","):
        for role in a.roles.split(","):
            agent = roles.redacteur() if role == "redacteur" else roles.monteur()
            agent.r["modele"], agent.r["repli"] = modele, ""
            if modele.startswith("qwen3"):                             # réponse directe, sans « réflexion »
                agent.r["think"] = False
            mesures = []
            for sid in sids:
                sec, r = ctx.par_id[sid], ref.get(sid, {})
                n0 = len(agent.journal)
                t0 = time.time()
                print(f"\n{modele} · {role} · chapitre {sid}", flush=True)
                if role == "redacteur":
                    cle, k, n = S.position(ctx.reg, cfg.video_id, sid)
                    serie = ctx.reg["series"][cle] if cle else None
                    tete = serie["titre"] if serie and n > 1 else ""
                    propo, court, ok = textes.rediger(cfg, agent, sec, units, tete)
                    m = {"titre": ressemblance(propo["titre"], r.get("titre", "")),
                         "youtube_titre": ressemblance(propo["youtube_titre"], r.get("youtube_titre", "")),
                         "description": ressemblance(propo["youtube_description"], r.get("youtube_description", "")),
                         "meme_verset": (propo.get("verset_ref") or "") == (r.get("verset_ref") or "")}
                else:
                    ph = textes.phrases_francaises(P.mots(ctx, sid), sec["_debut"], sec["_fin"], langues)
                    st = textes.structurer(agent, ph, cle=f"chapitre {sid}")
                    ok = bool(st.get("extrait"))
                    propo = {k: v for k, v in st.items()}
                    debut_ref = textes.secondes(r.get("coupe_debut")) or 0.0
                    m = {"extrait": recouvrement(st.get("extrait"), textes.intervalle(r.get("extrait"))),
                         "ecart_debut_s": round(abs((st.get("coupe_debut") or 0.0) - debut_ref), 1),
                         "sous_parties": len(st.get("chapitres") or [])}
                j = agent.journal[n0:]
                m.update({"ok": ok, "premier_coup": bool(j and j[0]["ok"]), "essais": len(j),
                          "secondes": round(time.time() - t0), "tokens_entree": sum(x.get("tokens_entree") or 0 for x in j),
                          "tokens_sortie": sum(x.get("tokens_sortie") or 0 for x in j)})
                mesures.append(m)
                propositions.append({"modele": modele, "role": role, "chapitre": sid, "mesures": m, "proposition": propo,
                                     "reponse_modele": getattr(agent, "derniere", None),
                                     "reference": {k: r.get(k) for k in ("titre", "youtube_titre", "miniature_texte",
                                                                         "youtube_description", "verset_ref", "extrait",
                                                                         "extrait_texte", "coupe_debut", "chapitres_youtube")}})
            agent.decharger()
            cles = [k for k in mesures[0] if k not in ("ok",)]
            resultats.append({"modele": modele, "role": role, "valides": f"{sum(m['ok'] for m in mesures)}/{len(mesures)}",
                              **{k: moyenne([float(m[k]) for m in mesures]) for k in cles}})
    out = cfg.montage_dir / "banc_agents.json"
    out.write_text(json.dumps({"resultats": resultats, "propositions": propositions}, ensure_ascii=False, indent=1,
                              default=list), encoding="utf-8")
    lignes = ["# Banc des agents locaux", "", f"Vidéo `{cfg.video_id}`, chapitres {sids} (moyennes par chapitre).", ""]
    for role in a.roles.split(","):
        rs = [r for r in resultats if r["role"] == role]
        cols = [k for k in rs[0] if k != "role"]
        lignes += [f"## {role}", "", "| " + " | ".join(cols) + " |", "|" + " --- |" * len(cols)]
        lignes += ["| " + " | ".join(str(r[k]) for k in cols) + " |" for r in rs] + [""]
    (cfg.montage_dir / "banc_agents.md").write_text("\n".join(lignes), encoding="utf-8")
    print("\n".join(lignes))


if __name__ == "__main__":
    main()
