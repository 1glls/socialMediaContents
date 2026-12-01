"""Registre des séries : un thème qui revient (même journée ou day suivant) = une série d'épisodes numérotés.

Fichier `data/series.yaml` (modifiable à la main) :

    series:
      les-saisons-spirituelles:
        titre: "Les saisons spirituelles et leur importance dans la vie chrétienne"
        titre_court: "Les saisons spirituelles"     # surtitre de l'opening, « À suivre », titre YouTube
        episodes:                                   # ordre de publication = numéro de partie
          - {video: cpj2026-day1, section: 1}
          - {video: cpj2026-day1, section: 2}

Construction pour une nouvelle vidéo :
1. dans `sections.json`, `part_of` relie chaque partie à la précédente : on remonte la chaîne jusqu'à sa tête ;
2. chaque chaîne est rattachée à une série existante (autre vidéo) si son titre lui ressemble assez,
   sinon elle crée une nouvelle série ;
3. une vidéo déjà présente dans le registre n'est jamais recalculée (tes corrections sont gardées),
   sauf si on le demande (`force=True`).
"""
import difflib
import json
import re
import unicodedata
from pathlib import Path

import yaml

from decoupage.utils import slugify

MOTS_VIDES = {"le", "la", "les", "de", "des", "du", "d", "l", "et", "a", "au", "aux", "en", "dans", "pour", "par",
              "sur", "un", "une", "leur", "leurs", "son", "sa", "ses", "vie", "chretienne"}


def normaliser(titre):
    s = unicodedata.normalize("NFKD", titre or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\(partie \d+/\d+\)", " ", s)
    mots = [m for m in re.split(r"[^a-z0-9]+", s) if m and m not in MOTS_VIDES]
    return " ".join(mots)


def ressemblance(a, b):
    """0-1 : ressemblance de deux titres (ordre des mots et mots communs)."""
    na, nb = normaliser(a), normaliser(b)
    if not na or not nb:
        return 0.0
    seq = difflib.SequenceMatcher(None, na, nb).ratio()
    ea, eb = set(na.split()), set(nb.split())
    jac = len(ea & eb) / len(ea | eb)
    return max(seq, jac)


def chaines(sections):
    """Regroupe les sections d'une vidéo par chaîne `part_of` : {id de la tête: [ids dans l'ordre]}."""
    par_index = {i: s for i, s in enumerate(sections)}
    tete_de = {}
    for i, s in enumerate(sections):
        j = i
        vus = set()
        while par_index[j].get("part_of") is not None and j not in vus:
            vus.add(j)
            j = par_index[j]["part_of"]
        tete_de[s["id"]] = sections[j]["id"]
    groupes = {}
    for s in sections:
        groupes.setdefault(tete_de[s["id"]], []).append(s["id"])
    return groupes


def q(texte):
    """Chaîne YAML entre guillemets (une chaîne JSON est du YAML valide)."""
    return json.dumps(texte or "", ensure_ascii=False)


def charger(path):
    p = Path(path)
    if not p.exists():
        return {"series": {}}
    d = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    d.setdefault("series", {})
    for s in d["series"].values():
        s.setdefault("episodes", [])
    return d


ENTETE = """# Registre des séries (thèmes qui reviennent d'une vidéo à l'autre). Modifiable à la main :
#  - titre_court : affiché dans l'opening (« Les saisons spirituelles · Partie 3 »), l'ending et le titre YouTube ;
#  - episodes : l'ordre de la liste donne le numéro de partie ; déplace, retire ou rattache un épisode
#    (video = nom du dossier dans outputs/, section = numéro du chapitre dans sections.json) ;
#  - playlist : (facultatif) lien de la playlist YouTube de la série, repris dans les descriptions.
# Une vidéo déjà présente ici n'est plus recalculée par le notebook : tes corrections sont gardées.
"""


def sauver(path, registre):
    lignes = [ENTETE, "series:"]
    for cle, s in registre["series"].items():
        lignes.append(f"  {cle}:")
        lignes.append(f"    titre: {q(s.get('titre', ''))}")
        lignes.append(f"    titre_court: {q(s.get('titre_court', ''))}")
        if s.get("playlist"):
            lignes.append(f"    playlist: {q(s['playlist'])}")
        lignes.append("    episodes:")
        for e in s["episodes"]:
            lignes.append(f"      - {{video: {e['video']}, section: {e['section']}}}")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text("\n".join(lignes) + "\n", encoding="utf-8")


def titre_court_defaut(titre, mots=4):
    """« Les saisons spirituelles et leur importance… » → « Les saisons spirituelles » (coupe avant « et », « dans », « : »)."""
    t = re.split(r"\s+(?:et|dans|pour|par|selon|après|durant|:)\s+|\s*[:,–-]\s+", titre.strip(), maxsplit=1)[0]
    m = t.split()
    return " ".join(m[:mots + 1]) if len(m) > mots + 1 else t


def mettre_a_jour(path, video_id, sections, seuil=0.72, force=False):
    """Ajoute les sections de `video_id` au registre ; renvoie le registre."""
    reg = charger(path)
    deja = any(e["video"] == video_id for s in reg["series"].values() for e in s["episodes"])
    if deja and not force:
        print(f"Séries : {video_id} est déjà dans {path} (tes corrections sont gardées).")
        return reg
    if deja:
        for s in reg["series"].values():
            s["episodes"] = [e for e in s["episodes"] if e["video"] != video_id]
        reg["series"] = {k: s for k, s in reg["series"].items() if s["episodes"]}

    par_id = {s["id"]: s for s in sections}
    anciennes = list(reg["series"].items())         # séries venues des autres vidéos
    for tete, ids in chaines(sections).items():
        titre = par_id[tete]["theme"]
        meilleure, score = None, 0.0
        for cle, s in anciennes:
            sc = max([ressemblance(titre, s.get("titre", "")), ressemblance(titre, s.get("titre_court", ""))])
            if sc > score:
                meilleure, score = cle, sc
        if meilleure and score >= seuil:
            cle = meilleure
            print(f"Séries : « {titre} » rejoint la série existante « {reg['series'][cle]['titre_court']} » ({score:.2f}).")
        else:
            cle = slugify(titre_court_defaut(titre), 50)
            base, n = cle, 2
            while cle in reg["series"]:
                cle, n = f"{base}-{n}", n + 1
            reg["series"][cle] = {"titre": titre, "titre_court": titre_court_defaut(titre), "episodes": []}
        reg["series"][cle]["episodes"] += [{"video": video_id, "section": i} for i in ids]
    sauver(path, reg)
    return reg


def position(reg, video_id, section):
    """(clé de série, numéro de partie, nombre d'épisodes connus) pour un chapitre, ou (None, 0, 0)."""
    for cle, s in reg["series"].items():
        for k, e in enumerate(s["episodes"], 1):
            if e["video"] == video_id and int(e["section"]) == int(section):
                return cle, k, len(s["episodes"])
    return None, 0, 0


def suivant(reg, cle, partie):
    """Épisode suivant d'une série ({video, section}) ou None s'il n'existe pas encore."""
    if not cle:
        return None
    eps = reg["series"][cle]["episodes"]
    return eps[partie] if partie < len(eps) else None
