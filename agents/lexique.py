"""Mots connus : refuse un mot inventé ou mal transcrit (« Félochip » pour « fellowship ») dans les textes affichés.

Un mot est connu s'il est dans :
  - le dictionnaire français Hunspell du système (/usr/share/hunspell/fr_FR, lu par `spylls`, en pur Python) ;
  - le glossaire de la chaîne, data/glossaire.yaml (noms propres, sigles ; formes correctes des fautes connues) ;
  - la Bible Segond 1910 locale (noms bibliques, vocabulaire biblique) ;
Les textes publiés ne servent pas de référence : ils gardent quelques coquilles (« Chretiens »).
Sans dictionnaire (spylls ou Hunspell absents), le contrôle est inactif : aucun mot n'est refusé.

Utilisé par la validation du Rédacteur (agents/roles.py), le rapport (montage/textes.verifier) et la relecture des
miniatures (montage/relecture.py).
"""
import difflib
import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

import yaml

DICTIONNAIRE = "/usr/share/hunspell/fr_FR"
GLOSSAIRE = Path("data/glossaire.yaml")
BIBLE = Path("data/bible/lsg1910.json")

LETTRES = "A-Za-zÀ-ÖØ-öø-ÿŒœÆæ"
RE_MOT = re.compile(rf"[{LETTRES}0-9]+(?:['’-][{LETTRES}0-9]+)*")
ELISIONS = ("l", "d", "j", "m", "n", "s", "t", "c", "qu", "jusqu", "lorsqu", "puisqu", "quoiqu", "presqu")


def normaliser(mot):
    return (mot or "").replace("’", "'").strip("'-").lower()


def decouper(texte):
    """Mots d'un texte (« l'international », « trahit-elle » restent entiers ; les nombres sont gardés)."""
    return RE_MOT.findall((texte or "").replace("’", "'"))


class Lexique:
    """`verifier(mot) -> bool` : le dictionnaire (None = contrôle inactif). `admis` : mots ajoutés au dictionnaire.
    `corrections` : {faute connue: forme correcte} (glossaire), pour proposer la bonne forme."""

    def __init__(self, verifier=None, admis=(), corrections=None):
        self.verifier = verifier
        self.admis = {normaliser(m) for m in admis if m}
        self.corrections = {normaliser(k): v for k, v in (corrections or {}).items()}
        self.admis |= {normaliser(m) for v in self.corrections.values() for m in decouper(v)}

    @property
    def actif(self):
        return self.verifier is not None

    def _simple(self, mot):
        n = normaliser(mot)
        if not n or len(n) == 1 or n.isdigit() or any(ch.isdigit() for ch in n) or n in self.admis:
            return True
        if n in self.corrections:
            return False
        if mot.isupper() and len(mot) <= 5:                     # sigle (CMCI, ZTF...) : pas jugé
            return True
        return self.verifier(mot) or self.verifier(n)

    def connu(self, mot):
        if not self.actif:
            return True
        mot = mot.replace("’", "'").strip("'-")
        if self._simple(mot):
            return True
        base = mot
        for el in ELISIONS:                                     # l'international, qu'il, jusqu'au
            if normaliser(base).startswith(el + "'"):
                base = base[len(el) + 1:]
                break
        if base != mot and self._simple(base):
            return True
        parties = [p for p in re.split(r"[-']", base) if p]     # trahit-elle, cache-t-il, Jésus-Christ
        return len(parties) > 1 and all(self._simple(p) for p in parties)

    def inconnus(self, texte):
        """Mots inconnus du texte, sans doublon, dans l'ordre."""
        out = []
        for m in decouper(texte):
            if not self.connu(m) and m not in out:
                out.append(m)
        return out

    def message(self, champ, mots):
        """Erreur à renvoyer à un agent pour les mots inconnus d'un champ."""
        parties = []
        for m in mots:
            bon = self.corrections.get(normaliser(m))
            parties.append(f"« {m} » est une faute de transcription : écris « {bon} » ou reformule" if bon else
                           f"« {m} » n'est pas un mot français connu (faute de transcription ?) : reformule sans ce mot")
        return f"{champ} : " + " ; ".join(parties)


def glossaire(path=GLOSSAIRE):
    """{"mots_admis": [...], "corrections": {faute: forme correcte}, "notes": {mot: sens}} depuis data/glossaire.yaml."""
    p = Path(path)
    d = (yaml.safe_load(p.read_text(encoding="utf-8")) or {}) if p.exists() else {}
    return {"mots_admis": [str(m) for m in d.get("mots_admis") or []],
            "corrections": {str(k): str(v) for k, v in (d.get("corrections") or {}).items()},
            "notes": {str(k): str(v) for k, v in (d.get("notes") or {}).items() if v}}


def note(mot, path=GLOSSAIRE):
    """Note du glossaire sur le sens de `mot` (« Rabaka » → « parler en langues… »), ou ""."""
    n = normaliser(mot)
    return next((v for k, v in glossaire(path)["notes"].items() if normaliser(k) == n), "")


def notes_pour(texte, path=GLOSSAIRE):
    """Bloc à joindre à la demande d'un agent : les notes du glossaire des mots présents dans `texte` ; "" sinon."""
    notes = glossaire(path)["notes"]
    if not notes or not texte:
        return ""
    presents = {normaliser(m) for m in decouper(texte)}
    lignes = [f"- {k} : {v}" for k, v in notes.items() if normaliser(k) in presents]
    return ("Sens de mots propres à la chaîne (notes de l'éditeur, à respecter) :\n" + "\n".join(lignes)) if lignes else ""


def _mots_bible(path=BIBLE):
    p = Path(path)
    if not p.exists():
        return set()
    livres = json.loads(p.read_text(encoding="utf-8")).get("livres", {})
    mots = set(livres)
    for chapitres in livres.values():
        for versets in chapitres.values():
            for v in versets.values():
                mots.update(normaliser(m) for m in decouper(v))
    return mots


def _dictionnaire(chemin=DICTIONNAIRE):
    try:
        from spylls.hunspell import Dictionary
        return Dictionary.from_files(chemin).lookup
    except Exception as e:                                       # spylls absent, dictionnaire introuvable
        print(f"   [lexique] dictionnaire français indisponible ({type(e).__name__}) : mots non contrôlés")
        return None


def _plat(t):
    t = unicodedata.normalize("NFD", (t or "").lower())
    return re.sub(r"[^a-z0-9]", "", "".join(c for c in t if unicodedata.category(c) != "Mn"))


def ressemblance(a, b):
    """0 à 1 : « crabeau » / « crapaud » 0,71 ; « Rabaka » / « Rabbi » 0,55 (accents, casse et espaces ignorés)."""
    return difflib.SequenceMatcher(None, _plat(a), _plat(b)).ratio()


@lru_cache(maxsize=4)
def charger(extra=()):
    """Lexique complet (mis en cache) ; `extra` : mots admis en plus (orateur, événement...), en tuple."""
    g = glossaire()
    admis = set(g["mots_admis"]) | _mots_bible()
    for t in extra:
        admis.update(decouper(t))
    return Lexique(_dictionnaire(), admis, g["corrections"])
