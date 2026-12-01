"""Texte exact des versets (Louis Segond 1910, domaine public), lu dans un fichier local : le LLM choisit une
RÉFÉRENCE parmi celles que l'orateur a citées, le code fournit le texte. Aucun verset n'est écrit par un LLM.

Fichier : data/bible/lsg1910.json = {"livres": {"Jean": {"3": {"16": "Car Dieu a tant aimé..."}}}}.
S'il manque, il est téléchargé une fois depuis api.getbible.net (traduction « ls1910 ») et converti.
"""
import json
import re
import unicodedata
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

FICHIER = Path("data/bible/lsg1910.json")
URL = "https://api.getbible.net/v2/ls1910.json"

# Noms produits par textes.references_citees → noms du fichier, quand ils diffèrent.
ALIAS = {"psaume": "Psaumes", "actes": "Actes des Apôtres", "cantique": "Cantique des Cantiques",
         "cantique des cantiques": "Cantique des Cantiques"}
RE_REF = re.compile(r"^\s*((?:[123]\s+)?[^\d:]+?)\s+(\d{1,3})\s*:\s*(\d{1,3})(?:\s*[-–]\s*(\d{1,3}))?\s*$")


def telecharger(fichier=FICHIER):
    import requests
    d = requests.get(URL, timeout=120).json()
    out = {"source": f"Louis Segond 1910 (domaine public), via {URL}", "livres": {}}
    for b in d["books"]:
        out["livres"][b["name"]] = {str(c["chapter"]): {str(v["verse"]): " ".join(v["text"].split()) for v in c["verses"]}
                                    for c in b["chapters"]}
    Path(fichier).parent.mkdir(parents=True, exist_ok=True)
    Path(fichier).write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


@lru_cache(maxsize=2)
def livres(fichier=str(FICHIER)):
    p = Path(fichier)
    if not p.exists():
        print(f"Bible absente : téléchargement de la Louis Segond 1910 dans {p} ...")
        telecharger(p)
    return json.loads(p.read_text(encoding="utf-8"))["livres"]


def sans_accents(t):
    return "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn").lower()


def nom_canonique(livre, noms):
    cle = " ".join(livre.split())
    if cle.lower() in ALIAS:
        return ALIAS[cle.lower()]
    index = {sans_accents(n): n for n in noms}
    return index.get(sans_accents(cle)) or index.get(sans_accents(ALIAS.get(cle.lower(), cle)))


def analyser(ref):
    """ "1 Corinthiens 3:16-17" → ("1 Corinthiens", 3, 16, 17) ; None si illisible."""
    m = RE_REF.match(ref or "")
    if not m:
        return None
    livre, chap, v1, v2 = m.groups()
    return " ".join(livre.split()), int(chap), int(v1), int(v2 or v1)


def texte(ref, fichier=str(FICHIER)):
    """Texte Segond 1910 de la référence (un verset ou une suite « 3:16-17 »), ou "" si elle n'existe pas."""
    a = analyser(ref)
    if not a:
        return ""
    lv = livres(fichier)
    nom = nom_canonique(a[0], lv)
    if not nom:
        return ""
    chap = lv[nom].get(str(a[1]), {})
    versets = [chap.get(str(v)) for v in range(a[2], a[3] + 1)]
    return " ".join(versets) if all(versets) else ""


def mots_normalises(t):
    """Mots sans accents, ponctuation ni casse : « l’Éternel ! » et « l'Eternel » donnent les mêmes mots."""
    return re.sub(r"[^a-z0-9]+", " ", sans_accents(t or "")).split()


def ressemblance(a, b):
    return SequenceMatcher(None, mots_normalises(a), mots_normalises(b)).ratio()


def est_extrait(court, long_):
    """Les mots de `court` forment-ils une suite continue des mots de `long_` ?"""
    c, l = mots_normalises(court), mots_normalises(long_)
    return bool(c) and any(l[i:i + len(c)] == c for i in range(len(l) - len(c) + 1))


def verifier_verset(verset, ref, fichier=str(FICHIER), seuil=0.9):
    """(ok, texte de référence) : `verset` est-il le texte Segond de `ref` (ou un extrait fidèle de ce texte) ?"""
    vrai = texte(ref, fichier)
    if not vrai or not verset:
        return False, vrai
    if est_extrait(verset, vrai):
        return True, vrai                                    # extrait exact (à la ponctuation près)
    return ressemblance(verset, vrai) >= seuil, vrai
