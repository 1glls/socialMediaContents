"""Corrections manuelles depuis la fiche vidéo.

- `problemes` : ce qui a été détecté pour un chapitre (rapport.md, relecture.json), rattaché au champ à corriger ;
- `douteux` / `sous_titres_douteux` : mots inconnus du lexique (agents/lexique.py), recalculés à chaque lecture ;
- `enregistrer` : écrit les champs dans textes.yaml (sans toucher au reste) et les lignes corrigées dans
  NN/sous_titres.srt ; un texte de miniature corrigé à la main est marqué « manuel » : la relecture ne le réécrit pas ;
- `ajouter_glossaire` : un mot juste (nom propre) refusé à tort rejoint data/glossaire.yaml ;
- `commande_refaire` : la commande qui refait la miniature ou le film des seuls chapitres corrigés.
"""
import json
import re
import sys
from pathlib import Path

from agents import lexique as L
from montage import sous_titres as ST
from montage import textes as T

MAX_SOUS_TITRES = 60                 # lignes douteuses montrées par chapitre
_cache_srt = {}
_version = [0]                       # augmente quand le glossaire change (lexique rechargé)

ETAPES_REFAIRE = {
    "film": "animation,assemblage,exports,relecture,controle",
    "miniature": "exports,relecture,controle",
    "textes": "exports,controle",
}
DUREES = {"film": 420, "miniature": 150, "textes": 40}


def lexique_video(video):
    return L.charger((str(video.get("orateur") or ""), str(video.get("evenement") or "")))


def problemes(sid, rapport, relecture):
    """[{"champ": champ de textes.yaml ou None, "message": ..., "type": "texte" | "technique"}] d'un chapitre."""
    out = []
    for l in rapport.get("textes", []):
        m = re.match(r"chapitre (\d+) · (\w+)", l)
        if m and int(m.group(1)) == sid:
            champ = m.group(2) if m.group(2) in T.CHAMPS_EDITABLES else None
            out.append({"champ": champ, "message": l.split(" · ", 1)[1], "type": "texte"})
    for msg in filter(None, (rapport.get("chapitres", {}).get(sid) or "").split("; ")):
        mini = msg.startswith("miniature")
        out.append({"champ": "miniature_texte" if mini else None, "message": msg, "type": "texte" if mini else "technique"})
    e = relecture.get(str(sid)) or {}
    if e and not e.get("ok"):
        msg = (f"miniature « {e.get('texte', '')} » à revoir : " + " / ".join(e.get("problemes") or [])
               if e.get("relu") else "miniature non relue")
        if not any(p["champ"] == "miniature_texte" and e.get("texte", "") in p["message"] for p in out):
            out.append({"champ": "miniature_texte", "message": msg, "type": "texte"})
    return out


def douteux(c, lex):
    """{champ: [mots inconnus]} des champs modifiables d'un chapitre."""
    return {k: m for k in T.CHAMPS_EDITABLES if (m := lex.inconnus(str(c.get(k) or "")))}


def sous_titres_douteux(srt, lex):
    """Lignes de NN/sous_titres.srt qui contiennent un mot inconnu : [{"i", "debut", "fin", "texte", "mots"}]."""
    p = Path(srt)
    if not p.exists():
        return []
    cle = (str(p), p.stat().st_mtime, _version[0], id(lex))
    if cle not in _cache_srt:
        out = []
        for i, (a, b, t) in enumerate(ST.lire_srt(p)):
            mots = lex.inconnus(t)
            if mots:
                out.append({"i": i, "debut": round(a, 1), "fin": round(b, 1), "texte": t, "mots": mots})
        _cache_srt.clear() if len(_cache_srt) > 200 else None
        _cache_srt[cle] = out[:MAX_SOUS_TITRES]
    return _cache_srt[cle]


def a_refaire(champs, sous_titres_modifies):
    """"film", "miniature", "textes" ou None selon ce qui a changé."""
    if sous_titres_modifies or any(k in T.CHAMPS_FILM for k in champs):
        return "film"
    if any(k in T.CHAMPS_MINIATURE for k in champs):
        return "miniature"
    return "textes" if champs else None


def enregistrer(dossier, sid, champs=None, sous_titres=None):
    """Écrit les corrections d'un chapitre ; renvoie {"modifies": [...], "refaire": ...}."""
    m = Path(dossier) / "montage"
    p = m / "textes.yaml"
    if not p.exists():
        raise FileNotFoundError("textes.yaml absent : lance d'abord les textes")
    ancien = T.charger(p)["chapitres"].get(sid)
    if ancien is None:
        raise KeyError(f"chapitre {sid} absent de textes.yaml")
    norm = lambda v: str(v if v is not None else "").strip()
    changes = {k: norm(v) for k, v in (champs or {}).items()
               if k in T.CHAMPS_EDITABLES and norm(v) != norm(ancien.get(k))}
    if changes:
        p.write_text(T.remplacer_champs(p.read_text(encoding="utf-8"), sid, changes), encoding="utf-8")
    st_modifies = False
    srt = m / f"{sid:02d}" / "sous_titres.srt"
    if sous_titres and srt.exists():
        cues = ST.lire_srt(srt)
        for i, t in sous_titres.items():
            i, t = int(i), norm(t)
            if 0 <= i < len(cues) and t and t != cues[i][2]:
                cues[i] = (cues[i][0], cues[i][1], t)
                st_modifies = True
        if st_modifies:
            ST.ecrire_srt(cues, srt)
    if "miniature_texte" in changes:                 # corrigé à la main : la relecture ne le réécrira pas
        rp = m / "relecture.json"
        etat = json.loads(rp.read_text(encoding="utf-8")) if rp.exists() else {}
        etat.setdefault(str(sid), {})["manuel"] = changes["miniature_texte"]
        rp.write_text(json.dumps(etat, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"modifies": list(changes) + (["sous_titres"] if st_modifies else []),
            "refaire": a_refaire(changes, st_modifies)}


def ajouter_glossaire(mot, path=L.GLOSSAIRE):
    """Ajoute `mot` à mots_admis de data/glossaire.yaml (commentaires gardés) ; recharge le lexique."""
    mot = str(mot or "").strip()
    if not mot or not re.fullmatch(rf"[{L.LETTRES}0-9'’-]{{2,40}}", mot):
        raise ValueError("un seul mot, sans espace")
    p = Path(path)
    lignes = p.read_text(encoding="utf-8").splitlines() if p.exists() else []
    if "mots_admis:" not in lignes:
        lignes += ["", "mots_admis:"]
    i = lignes.index("mots_admis:") + 1
    deja = set()
    while i < len(lignes) and (lignes[i].startswith("  ") or not lignes[i].strip()):
        if lignes[i].strip().startswith("- "):
            deja.add(L.normaliser(lignes[i].strip()[2:].split("#")[0].strip()))
        i += 1
    while i > 0 and not lignes[i - 1].strip():
        i -= 1
    if L.normaliser(mot) not in deja:
        lignes.insert(i, f"  - {mot}")
        p.write_text("\n".join(lignes) + "\n", encoding="utf-8")
    L.charger.cache_clear()
    _version[0] += 1
    return {"mot": mot, "ajoute": L.normaliser(mot) not in deja}


def ajouter_correction_glossaire(faute, forme, path=L.GLOSSAIRE):
    """Ajoute « faute: forme » à la rubrique corrections de data/glossaire.yaml (commentaires gardés) : la faute sera
    corrigée sans modèle dans les prochaines vidéos. Une faute déjà présente garde sa forme."""
    faute, forme = str(faute or "").strip(), str(forme or "").strip()
    if not re.fullmatch(rf"[{L.LETTRES}0-9'’-]{{2,40}}", faute) or not forme or len(forme) > 60 or ":" in forme:
        raise ValueError("faute : un seul mot ; forme correcte : 60 caractères au plus")
    p = Path(path)
    lignes = p.read_text(encoding="utf-8").splitlines() if p.exists() else []
    if "corrections:" not in lignes:
        lignes += ["", "corrections:"]
    i = lignes.index("corrections:") + 1
    deja = set()
    while i < len(lignes) and (lignes[i].startswith("  ") or not lignes[i].strip()):
        cle = lignes[i].strip().split(":", 1)[0]
        if cle and not cle.startswith("#"):
            deja.add(L.normaliser(cle))
        i += 1
    while i > 0 and not lignes[i - 1].strip():
        i -= 1
    nouveau = L.normaliser(faute) not in deja
    if nouveau:
        lignes.insert(i, f"  {faute}: {forme}      # retenu à la validation")
        p.write_text("\n".join(lignes) + "\n", encoding="utf-8")
    L.charger.cache_clear()
    _version[0] += 1
    return {"faute": faute, "forme": forme, "ajoute": nouveau}


def ajouter_note_glossaire(mot, note, path=L.GLOSSAIRE):
    """Écrit (ou remplace) « mot: "note" » dans la rubrique notes de data/glossaire.yaml : le sens du mot, donné aux
    agents (Correcteur, Analyste, Rédacteur) quand il apparaît dans leur texte."""
    mot, note = str(mot or "").strip(), " ".join(str(note or "").split())
    if not re.fullmatch(rf"[{L.LETTRES}0-9'’ -]{{2,40}}", mot) or not note or len(note) > 300:
        raise ValueError("note : un mot et 300 caractères au plus")
    p = Path(path)
    lignes = p.read_text(encoding="utf-8").splitlines() if p.exists() else []
    if "notes:" not in lignes:
        lignes += ["", "notes:"]
    i = lignes.index("notes:") + 1
    ligne = f"  {json.dumps(mot, ensure_ascii=False)}: {json.dumps(note, ensure_ascii=False)}"
    while i < len(lignes) and (lignes[i].startswith("  ") or not lignes[i].strip()):
        cle = lignes[i].strip().split(":", 1)[0].strip().strip('"')
        if cle and L.normaliser(cle) == L.normaliser(mot):           # note remplacée, écriture du mot gardée
            mot = cle
            lignes[i] = f"  {json.dumps(mot, ensure_ascii=False)}: {json.dumps(note, ensure_ascii=False)}"
            break
        i += 1
    else:
        while i > 0 and not lignes[i - 1].strip():
            i -= 1
        lignes.insert(i, ligne)
    p.write_text("\n".join(lignes) + "\n", encoding="utf-8")
    L.charger.cache_clear()
    _version[0] += 1
    return {"mot": mot, "note": note}


def commande_refaire(vid, sections, quoi):
    """Plan d'un traitement qui refait `quoi` ("film", "miniature", "textes") pour les chapitres `sections`."""
    if quoi not in ETAPES_REFAIRE:
        raise ValueError(f"quoi : {', '.join(ETAPES_REFAIRE)}")
    secs = sorted({int(s) for s in sections})
    if not secs:
        raise ValueError("aucun chapitre")
    projet = f"outputs/{vid}"
    argv = [sys.executable, "-m", "montage", projet, "--sections", ",".join(map(str, secs)), "--etapes", ETAPES_REFAIRE[quoi]]
    libelle = {"film": "Film", "miniature": "Miniature", "textes": "Texte YouTube"}[quoi]
    plan_ = {"commandes": [{"argv": argv, "libelle": f"{libelle} corrigé · chapitre(s) {', '.join(map(str, secs))}",
                            "pipeline": "montage"}], "sorties": [], "projet": projet}
    estimation = {"temps_s": DUREES[quoi] * len(secs), "disque_go": 0, "ram_go": 12 if quoi != "textes" else 2,
                  "chapitres_estimes": len(secs)}
    return plan_, estimation
