"""Ce qui a été traité : une fiche par dossier de outputs/ (sorties présentes, chapitres, publication, alertes)."""
import json
import re
from datetime import datetime
from pathlib import Path

import yaml

from . import progres

RE_FILM = re.compile(r"^(\d\d)_.+\.mp4$")
RE_RAPPORT = re.compile(r"^- \*\*Chapitre (\d+)\*\* : (.+)$")


def _json(p, defaut=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defaut


def _yaml(p):
    try:
        return yaml.safe_load(Path(p).read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return {}


def _date(p):
    try:
        return datetime.fromtimestamp(Path(p).stat().st_mtime).isoformat(timespec="minutes")
    except OSError:
        return None


def rapport(chemin):
    """{"priorite": [numéros], "chapitres": {n: message}, "textes": [lignes]} depuis rapport.md."""
    out = {"priorite": [], "chapitres": {}, "textes": []}
    try:
        lignes = Path(chemin).read_text(encoding="utf-8").splitlines()
    except OSError:
        return out
    section = ""
    for l in lignes:
        if l.startswith("**À regarder en priorité"):
            out["priorite"] = [int(x) for x in re.findall(r"\d+", l.split(":", 1)[-1])]
        elif l.startswith("## "):
            section = l[3:].strip().lower()
        elif (m := RE_RAPPORT.match(l)) and m.group(2).strip() != "ok":
            out["chapitres"][int(m.group(1))] = m.group(2).strip()
        elif section == "textes" and l.startswith("- "):
            out["textes"].append(l[2:])
    return out


def journal_agents(chemin):
    """Tokens Claude, appels locaux, chapitres rédigés par chacun (agents_journal.json)."""
    j = _json(chemin, []) or []
    claude = [x for x in j if x.get("role") == "claude"]
    locaux = [x for x in j if x.get("role") != "claude"]
    ok_local = {x.get("cle") for x in locaux if x.get("ok") and x.get("role") == "redacteur"}
    ok_claude = {x.get("cle") for x in claude if x.get("ok") and str(x.get("cle", "")).startswith("chapitre")}
    return {"tokens_claude": sum((x.get("tokens_entree") or 0) + (x.get("tokens_sortie") or 0) for x in claude),
            "tokens_locaux": sum((x.get("tokens_entree") or 0) + (x.get("tokens_sortie") or 0) for x in locaux),
            "appels_claude": len([x for x in claude if str(x.get("cle", "")).startswith("lot")]),
            "appels_locaux": len(locaux), "secondes_locales": round(sum(x.get("secondes") or 0 for x in locaux)),
            "modeles": sorted({x.get("modele") for x in j if x.get("modele")}),
            "chapitres_ok_local": len(ok_local), "chapitres_ok_claude": len(ok_claude)}


def duree_transcription(chemin):
    """Fin du dernier segment de la transcription (vidéo sans chapitres) ; lit seulement la fin du fichier."""
    try:
        with open(chemin, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 4000))
            fin = f.read().decode(errors="replace")
        valeurs = re.findall(r'"end":\s*([\d.]+)', fin)
        return float(valeurs[-1]) if valeurs else 0
    except OSError:
        return 0


def a_valider(d):
    """Chapitres que le montage attend de voir validés (montage/validation.py : outputs/<id>/validation.json)."""
    v = _json(Path(d) / "validation.json", {}) or {}
    ok = {k for k, x in (v.get("chapitres") or {}).items() if isinstance(x, dict) and x.get("valide")}
    return [i for i in v.get("demandes") or [] if str(i) not in ok]


def fiche(dossier):
    """Résumé d'une vidéo (dossier de outputs/)."""
    d = Path(dossier)
    m = d / "montage"
    sec = _json(d / "sections.json", {}) or {}
    sections = sec.get("sections") or []
    textes = _yaml(m / "textes.yaml")
    chap = textes.get("chapitres") or {}
    video = textes.get("video") or {}
    man = _json(m / "manifest.json", {}) or {}
    films = sorted(f.name for f in m.glob("*.mp4") if RE_FILM.match(f.name)) if m.exists() else []
    arch = _json(d / "archive.json", {}) or {}
    films_archives = sorted(Path(x["chemin"]).name for x in arch.get("fichiers", [])
                            if RE_FILM.match(Path(x["chemin"]).name) and x["chemin"].startswith("montage/"))
    publies = [k for k, v in man.items() if isinstance(v, dict) and v.get("youtube_id")]
    a_reprendre = sorted(int(k) for k, v in chap.items() if isinstance(v, dict) and v.get("a_reprendre"))
    rap = rapport(m / "rapport.md")
    prog = progres.derniere(d / "progression.jsonl")
    titre = " · ".join(x for x in (video.get("evenement"), video.get("jour")) if x) or Path(sec.get("source", d.name)).stem
    return {
        "id": d.name, "titre": titre, "orateur": video.get("orateur", ""), "source": sec.get("source", ""),
        "evenement": video.get("evenement", ""), "jour": video.get("jour", ""),
        "duree_s": round(sec.get("duration") or duree_transcription(d / "transcript.json")), "date": _date(d / "sections.json") or _date(d / "transcript.json"),
        "modele_themes": (sec.get("params") or {}).get("llm_modele") or (sec.get("params") or {}).get("llm", ""),
        "chapitres": len(sections),
        "a_valider": a_valider(d),
        "sorties": {
            "transcription": (d / "transcript.json").exists(),
            "themes": bool(sections),
            "video_chapitres": any(d.glob("*_chapitres.mp4")),
            "sections_video": (d / "sections_video").exists(),
            "textes": len(chap),
            "sous_titres": len(list(m.glob("*_sous_titres_youtube.srt"))) if m.exists() else 0,
            "films": len(set(films) | set(films_archives)),
            "miniatures": len(list(m.glob("[0-9][0-9]_miniature.jpg"))) if m.exists() else 0,
            "publies": len(publies),
        },
        "a_reprendre": a_reprendre,
        "alertes": {"priorite": rap["priorite"], "nombre": len(rap["chapitres"]) + len(rap["textes"])},
        "agents": journal_agents(m / "agents_journal.json"),
        "tokens_themes": (sec.get("params") or {}).get("llm_tokens") or 0,
        "en_cours": bool(prog and prog["actif"]),
        "archive": {"elements": len(arch.get("fichiers", [])), "go": round(sum(x.get("taille", 0) for x in arch.get("fichiers", [])) / 1e9, 2),
                    "dossier": arch.get("dossier", ""), "date": arch.get("date", ""), "films": len(films_archives)},
    }


def detail(dossier):
    """Fiche complète : chapitres avec textes, fichiers, alertes, publication."""
    d = Path(dossier)
    m = d / "montage"
    f = fiche(d)
    sec = (_json(d / "sections.json", {}) or {}).get("sections") or []
    chap = (_yaml(m / "textes.yaml").get("chapitres") or {})
    man = _json(m / "manifest.json", {}) or {}
    rap = rapport(m / "rapport.md")
    films = {int(x.name[:2]): x.name for x in m.glob("*.mp4") if RE_FILM.match(x.name)} if m.exists() else {}
    archives = {int(Path(x["chemin"]).name[:2]): Path(x["chemin"]).name
                for x in (_json(d / "archive.json", {}) or {}).get("fichiers", [])
                if x["chemin"].startswith("montage/") and RE_FILM.match(Path(x["chemin"]).name)}
    from . import corrections
    relu = _json(m / "relecture.json", {}) or {}
    lex = corrections.lexique_video(_yaml(m / "textes.yaml").get("video") or {})
    chapitres = []
    for s in sec:
        sid = s.get("id")
        c = chap.get(sid) or {}
        entree = man.get(str(sid)) or {}
        rel = lambda nom: f"outputs/{d.name}/montage/{nom}" if nom and (m / nom).exists() else None
        chapitres.append({
            "id": sid, "debut": s.get("start"), "fin": s.get("end"), "duree_s": round((s.get("end") or 0) - (s.get("start") or 0)),
            "theme": s.get("theme"), "titre_section": s.get("chapter_title"), "methode": s.get("method"),
            "titre": c.get("titre"), "youtube_titre": c.get("youtube_titre"), "miniature_texte": c.get("miniature_texte"),
            "youtube_description": c.get("youtube_description"), "verset_ref": c.get("verset_ref"),
            "extrait_texte": c.get("extrait_texte"), "chapitres_youtube": c.get("chapitres_youtube"),
            "publier": c.get("publier", True), "a_reprendre": c.get("a_reprendre"),
            "film": rel(films.get(sid)) or (f"archives/{d.name}/montage/{archives[sid]}" if sid in archives else None),
            "film_archive": sid in archives and sid not in films, "miniature": rel(f"{sid:02d}_miniature.jpg"),
            "sous_titres": rel(f"{sid:02d}_sous_titres_youtube.srt"),
            "youtube_id": entree.get("youtube_id"), "etat_youtube": entree.get("etat"), "publish_at": entree.get("publish_at"), "playlists": entree.get("playlists") or [],
            "publie_le": entree.get("publie_le"), "alerte": rap["chapitres"].get(sid),
            "accroche": c.get("accroche"), "mot_fort": c.get("mot_fort"), "bandeau": c.get("bandeau"),
            "surtitre": c.get("surtitre"), "corrigeable": sid in chap,
            "problemes": corrections.problemes(sid, rap, relu),
            "douteux": corrections.douteux(c, lex),
            "sous_titres_douteux": corrections.sous_titres_douteux(m / f"{sid:02d}" / "sous_titres.srt", lex),
        })
    fichiers = [{"nom": p.name, "chemin": f"outputs/{d.name}/{p.name}", "taille": p.stat().st_size}
                for p in sorted(d.iterdir()) if p.is_file() and p.suffix in (".json", ".txt", ".md", ".ffmetadata", ".srt")]
    return {**f, "chapitres_detail": chapitres, "rapport": rap, "fichiers": fichiers,
            "progression": progres.derniere(d / "progression.jsonl")}


def videos(racine="outputs"):
    """Fiches de toutes les vidéos (dossiers sans « _ » au début qui contiennent un transcript ou des sections)."""
    out = []
    for d in sorted(Path(racine).iterdir()) if Path(racine).exists() else []:
        if d.is_dir() and not d.name.startswith((".", "_")) and ((d / "transcript.json").exists() or (d / "sections.json").exists()):
            out.append(fiche(d))
    return sorted(out, key=lambda v: v["date"] or "", reverse=True)


def tokens(chemin=None):
    """Compteur unique (data/tokens.jsonl) : tous les appels de modèles, quelle que soit la tâche."""
    from decoupage import consommation
    return consommation.resume(consommation.lire(chemin))


def totaux(fiches, compteur=None):
    s = lambda k: sum(v["sorties"][k] for v in fiches)
    c = compteur or tokens()
    return {"videos": len(fiches), "heures": round(sum(v["duree_s"] for v in fiches) / 3600, 1),
            "chapitres": sum(v["chapitres"] for v in fiches), "films": s("films"), "publies": s("publies"),
            "tokens_claude": c["claude"], "tokens_locaux": c["local"], "tokens_taches": c["taches"],
            "appels": c["appels"],
            "chapitres_local": sum(v["agents"]["chapitres_ok_local"] for v in fiches),
            "chapitres_claude": sum(v["agents"]["chapitres_ok_claude"] for v in fiches)}
