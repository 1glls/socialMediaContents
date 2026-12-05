"""Compteur unique des tokens : chaque appel d'un modèle de langage, quelle que soit la tâche, ajoute une ligne à
`data/tokens.jsonl` (ou $SMC_TOKENS). L'interface additionne ce fichier ; rien d'autre ne compte les tokens.

    from decoupage import consommation
    consommation.noter("local", "ministral-3:14b", entree=812, sortie=95, tache="redacteur", detail="chapitre 3")
    consommation.noter("claude", "sonnet", entree=6100, sortie=900, tache="rédaction (repli Claude)")

Ligne : {"t", "moteur": "local"|"claude", "modele", "tache", "detail", "video", "pipeline", "etape", "entree",
"sortie", "secondes"}. `video`, `pipeline` et `etape` sont repris du suivi d'avancement (decoupage.progression)
quand l'appelant ne les donne pas. Bibliothèque standard seulement ; une erreur d'écriture ne gêne jamais le calcul.

    python -m decoupage.consommation               # totaux par moteur et par tâche
    python -m decoupage.consommation --reprendre   # une fois : reprend l'historique (agents_journal.json, sections.json)
"""
import json
import os
import time
from collections import defaultdict
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
FICHIER = RACINE / "data" / "tokens.jsonl"
_session = {"local": 0, "claude": 0}


def fichier():
    return Path(os.environ.get("SMC_TOKENS") or FICHIER)


def noter(moteur, modele, entree=0, sortie=0, tache=None, detail="", video=None, secondes=None):
    """Ajoute un appel au compteur (moteur « local » ou « claude ») et le total de la session au suivi d'avancement."""
    from . import progression as prog
    entree, sortie = int(entree or 0), int(sortie or 0)
    dossiers = prog._etat.get("dossiers") or []
    ligne = {"t": round(time.time(), 1), "moteur": moteur, "modele": modele or "", "tache": tache or prog._etat.get("etape") or prog._etat.get("pipeline") or "",
             "detail": detail or "", "video": video if video is not None else (dossiers[-1].parent.name if dossiers else ""),
             "pipeline": prog._etat.get("pipeline", ""), "etape": prog._etat.get("etape", ""), "entree": entree, "sortie": sortie,
             **({"secondes": round(secondes, 1)} if secondes is not None else {})}
    try:
        p = fichier()
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "a", encoding="utf-8") as f:
            f.write(json.dumps(ligne, ensure_ascii=False) + "\n")
    except OSError:
        pass
    _session[moteur] = _session.get(moteur, 0) + entree + sortie
    try:
        prog.info(tokens_locaux=_session.get("local", 0), tokens_claude=_session.get("claude", 0))
    except Exception:
        pass
    return ligne


def lire(chemin=None):
    p = Path(chemin) if chemin else fichier()
    out = []
    try:
        with open(p, encoding="utf-8") as f:
            for l in f:
                try:
                    out.append(json.loads(l))
                except json.JSONDecodeError:
                    continue
    except OSError:
        pass
    return out


def resume(lignes):
    """Totaux : par moteur, par tâche (et moteur), par vidéo (et moteur), nombre d'appels."""
    par_moteur, par_tache, par_video, appels = defaultdict(int), defaultdict(lambda: defaultdict(int)), defaultdict(lambda: defaultdict(int)), defaultdict(int)
    for l in lignes:
        n = (l.get("entree") or 0) + (l.get("sortie") or 0)
        m = l.get("moteur") or "local"
        par_moteur[m] += n
        appels[m] += 1
        par_tache[libelle_tache(l)][m] += n
        par_video[l.get("video") or ""][m] += n
    return {"local": par_moteur["local"], "claude": par_moteur["claude"], "appels": dict(appels),
            "taches": sorted(({"tache": t, "local": v["local"], "claude": v["claude"]} for t, v in par_tache.items()),
                             key=lambda x: -(x["local"] + x["claude"])),
            "videos": {k: dict(v) for k, v in par_video.items()}}


TACHES = {"themes": "Découpage : thèmes et titres", "redacteur": "Rédaction des textes", "monteur": "Montage (Monteur)",
          "relecteur": "Relecture des miniatures", "relecture": "Relecture des miniatures",
          "rédaction (repli Claude)": "Rédaction des textes", "miniature (repli Claude)": "Relecture des miniatures",
          "règles de style": "Règles de style (apprentissage)", "redacteur_miniature": "Relecture des miniatures"}


def libelle_tache(l):
    t = l.get("tache") or ""
    return TACHES.get(t, t[:1].upper() + t[1:] if t else "Autre")


# --------------------------------------------------------------------------- reprise de l'historique (une fois)
def reprendre(racine_outputs=None):
    """Ajoute au compteur les tokens notés avant lui : agents_journal.json (agents locaux et Claude) et
    sections.json (thèmes du découpage). Refusé si le compteur contient déjà une reprise."""
    if any(l.get("repris") for l in lire()):
        print("Historique déjà repris : rien à faire.")
        return 0
    racine = Path(racine_outputs or RACINE / "outputs")
    lignes = []
    for d in sorted(p for p in racine.iterdir() if p.is_dir()):
        j = d / "montage" / "agents_journal.json"
        if j.exists():
            t = round(j.stat().st_mtime, 1)
            for x in json.loads(j.read_text(encoding="utf-8")) or []:
                n_e, n_s = x.get("tokens_entree") or 0, x.get("tokens_sortie") or 0
                if not (n_e or n_s):
                    continue
                claude = x.get("role") == "claude"
                cle = str(x.get("cle", ""))
                tache = ("miniature (repli Claude)" if cle.startswith("miniature") else "rédaction (repli Claude)") if claude else x.get("role", "")
                lignes.append({"t": t, "moteur": "claude" if claude else "local", "modele": x.get("modele", ""), "tache": tache,
                               "detail": cle, "video": d.name, "pipeline": "montage", "etape": "", "entree": n_e, "sortie": n_s,
                               "secondes": x.get("secondes"), "repris": True})
        s = d / "sections.json"
        if s.exists():
            params = (json.loads(s.read_text(encoding="utf-8")).get("params") or {})
            if params.get("llm_tokens"):
                lignes.append({"t": round(s.stat().st_mtime, 1), "moteur": "local", "modele": params.get("llm_modele") or params.get("llm", ""),
                               "tache": "themes", "detail": "total du découpage", "video": d.name, "pipeline": "decoupage",
                               "etape": "themes", "entree": params["llm_tokens"], "sortie": 0, "repris": True})
    p = fichier()
    p.parent.mkdir(parents=True, exist_ok=True)
    anciennes = p.read_text(encoding="utf-8") if p.exists() else ""
    p.write_text("".join(json.dumps(l, ensure_ascii=False) + "\n" for l in sorted(lignes, key=lambda l: l["t"])) + anciennes,
                 encoding="utf-8")
    print(f"Historique repris : {len(lignes)} ligne(s), {sum(l['entree'] + l['sortie'] for l in lignes)} tokens.")
    return len(lignes)


if __name__ == "__main__":
    import sys
    if "--reprendre" in sys.argv:
        reprendre()
    r = resume(lire())
    print(f"IA locale : {r['local']:,} tokens ({r['appels'].get('local', 0)} appels) · "
          f"Claude : {r['claude']:,} tokens ({r['appels'].get('claude', 0)} appels)".replace(",", " "))
    for t in r["taches"]:
        print(f"  {t['tache']:<38} local {t['local']:>10,}   claude {t['claude']:>9,}".replace(",", " "))
