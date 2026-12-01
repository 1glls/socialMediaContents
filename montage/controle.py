"""Contrôle technique des films montés (sans LLM) et rapport du lot : outputs/<video>/montage/rapport.md.

Pour chaque chapitre :
- durée du film = extrait + intro + enseignement + ending - fondu (à 0,5 s près), 1920×1080, son présent ;
- volume de l'enseignement : -14 LUFS ± 1,5 (mesuré au milieu du film, hors musique) ;
- images noires ou figées aux raccords (blackdetect / freezedetect autour de chaque raccord) ;
- textes trop longs (textes.verifier, y compris les versets comparés à la Segond 1910) ;
- chapitres que Claude ou les agents locaux n'ont pas su rédiger (agents_journal.json) → /rediger NN ;
- miniature refusée par la relecture (relecture.json, montage/relecture.py), ou corrigée par les agents.
Le rapport liste d'abord ce qui est à regarder à la publication.
"""
import json
import re
from pathlib import Path

from decoupage.utils import run

from . import assemblage, textes

TOLERANCE_DUREE = 0.6
TOLERANCE_LUFS = 1.5
MESSAGES_AGENTS = {
    "claude": "Claude n'a pas rédigé ce chapitre dans les règles (voir agents_journal.json) : textes à relire",
    "*": "agent {r} en échec : texte de secours, à reprendre (Claude Code : /rediger {sid})",
}


def infos_film(path):
    out = run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height:format=duration",
               "-of", "json", path]).stdout
    d = json.loads(out)
    v = [s for s in d["streams"] if s["codec_type"] == "video"]
    return {"duree": float(d["format"]["duration"]), "largeur": v[0]["width"] if v else 0,
            "hauteur": v[0]["height"] if v else 0, "son": any(s["codec_type"] == "audio" for s in d["streams"])}


def evenements(path, debut, duree):
    """Intervalles noirs ou figés (secondes du film) dans [debut, debut + duree]."""
    r = run(["ffmpeg", "-hide_banner", "-nostats", "-ss", round(max(0.0, debut), 2), "-t", round(duree, 2), "-i", path,
             "-vf", "blackdetect=d=0.4:pix_th=0.08,freezedetect=n=0.003:d=1.5", "-an", "-f", "null", "-"]).stderr
    noirs = [(round(debut + float(a), 1), round(debut + float(b), 1))
             for a, b in re.findall(r"black_start:([\d.]+)\s+black_end:([\d.]+)", r)]
    figes = [round(debut + float(a), 1) for a in re.findall(r"freeze_start:\s*([\d.]+)", r)]
    return noirs, figes


def controler_film(path, attendu, raccords, voix_lufs=-14):
    """Liste d'alertes pour un film. `attendu` = durée prévue (s) ; `raccords` = instants (s) des collages."""
    al = []
    f = infos_film(path)
    if abs(f["duree"] - attendu) > TOLERANCE_DUREE:
        al.append(f"durée {f['duree']:.1f} s au lieu de {attendu:.1f} s")
    if (f["largeur"], f["hauteur"]) != (1920, 1080):
        al.append(f"image {f['largeur']}×{f['hauteur']} au lieu de 1920×1080")
    if not f["son"]:
        al.append("pas de son")
    corps_debut, corps_fin = raccords[-2] + 5, raccords[-1] - 5        # enseignement seul, sans musique
    if corps_fin - corps_debut > 20:
        lufs = assemblage.mesurer_volume(path, corps_debut, corps_fin - corps_debut)
        if lufs is None or abs(lufs - voix_lufs) > TOLERANCE_LUFS:
            al.append(f"volume de l'enseignement {lufs} LUFS (visé {voix_lufs})")
    for t in raccords:
        noirs, figes = evenements(path, t - 2, 4)
        if noirs:
            al.append(f"image noire vers {t:.1f} s : {noirs}")
        if figes:
            al.append(f"image figée vers {t:.1f} s")
    return al


def echecs_agents(journal_path, a_reprendre=None):
    """{chapitre: [rôles]} des appels d'agents qui n'ont jamais réussi.

    `a_reprendre` ({chapitre: "redaction,structure" ou ""}, d'après textes.yaml) : seuls les chapitres encore marqués
    sont gardés — un échec ancien rattrapé ensuite (autre agent, nouvel essai) n'est plus signalé."""
    if not Path(journal_path).exists():
        return {}
    j = json.loads(Path(journal_path).read_text(encoding="utf-8"))
    reussis = {(e["role"], e["cle"]) for e in j if e["ok"]}
    par_claude = {cle for role, cle in reussis if role == "claude"}      # Claude a repris l'échec d'un agent local
    out = {}
    for e in j:
        if (e["role"], e["cle"]) not in reussis and e["cle"].startswith("chapitre ") and \
                not (e["role"] != "claude" and e["cle"] in par_claude):
            sid = int(e["cle"].split()[1])
            out.setdefault(sid, set()).add(e["role"])
    if a_reprendre is not None:
        out = {k: v for k, v in out.items() if a_reprendre.get(k)}
    return {k: sorted(v) for k, v in out.items()}


def alertes_relecture(path, chapitres=None):
    """{chapitre: [messages]} d'après relecture.json : miniature refusée, non relue, ou texte corrigé par les agents.
    `chapitres` : seulement ceux-là (ceux du contrôle) ; None = tous."""
    if not Path(path).exists():
        return {}
    out = {}
    for k, e in json.loads(Path(path).read_text(encoding="utf-8")).items():
        sid = int(k)
        if chapitres is not None and sid not in chapitres:
            continue
        msgs = []
        if e.get("corrige"):
            msgs.append(f"miniature corrigée : « {e['corrige']['avant']} » → « {e['corrige']['apres']} » "
                        f"({' / '.join(e['corrige'].get('problemes_avant', []))})")
        if not e.get("relu"):
            msgs.append(f"miniature « {e.get('texte', '')} » non relue (le modèle n'a pas répondu dans les règles)")
        elif e.get("problemes"):
            msgs.append(f"miniature « {e.get('texte', '')} » à revoir : " + " / ".join(e["problemes"]))
        if msgs:
            out[sid] = msgs
    return out


RE_LIGNE = re.compile(r"^- \*\*Chapitre (\d+)\*\* : (.*)$")
RE_TEXTE = re.compile(r"^chapitre (\d+) · ")


def lire_rapport(path):
    """({chapitre: [messages]}, [alertes de textes]) d'un rapport.md existant ; ({}, []) s'il manque."""
    if not Path(path).exists():
        return {}, []
    par, txt, section = {}, [], ""
    for l in Path(path).read_text(encoding="utf-8").splitlines():
        if l.startswith("## "):
            section = l[3:].strip().lower()
        elif (m := RE_LIGNE.match(l)) and section != "textes":
            par[int(m.group(1))] = [] if m.group(2).strip() == "ok" else m.group(2).split("; ")
        elif section == "textes" and l.startswith("- "):
            txt.append(l[2:])
    return par, txt


def fusionner_rapport(path, par_chapitre, textes_alertes):
    """Garde du rapport précédent les chapitres qui ne sont pas dans ce contrôle (relance d'un seul chapitre) ;
    les messages des agents en sont retirés (recalculés pour tous par ecrire_rapport)."""
    ancien, ancien_txt = lire_rapport(path)
    agents = tuple(m.split("{")[0] for m in MESSAGES_AGENTS.values())
    par = {sid: [m for m in msgs if not m.startswith(agents)] for sid, msgs in ancien.items() if sid not in par_chapitre}
    par.update(par_chapitre)
    txt = [l for l in ancien_txt if (m := RE_TEXTE.match(l)) and int(m.group(1)) not in par_chapitre] + list(textes_alertes)
    return par, txt


def ecrire_rapport(path, video_id, par_chapitre, textes_alertes, agents_ko):
    a_voir = sorted(set(k for k, v in par_chapitre.items() if v) | set(agents_ko))
    l = [f"# Rapport du montage · {video_id}", "",
         ("**À regarder en priorité à la publication** : chapitres " + ", ".join(map(str, a_voir))) if a_voir
         else "Aucun problème technique détecté.", ""]
    for sid in sorted(par_chapitre):
        alertes = par_chapitre[sid] + [MESSAGES_AGENTS.get(r, MESSAGES_AGENTS["*"]).format(r=r, sid=sid)
                                       for r in agents_ko.get(sid, [])]
        l.append(f"- **Chapitre {sid}** : " + ("; ".join(alertes) if alertes else "ok"))
    if textes_alertes:
        l += ["", "## Textes", ""] + [f"- {a}" for a in textes_alertes]
    Path(path).write_text("\n".join(l) + "\n", encoding="utf-8")
    return path
