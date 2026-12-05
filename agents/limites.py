"""Limites des textes, réglables : data/limites.yaml (écran Réglages de l'interface, ou à la main).

Une seule valeur par limite : elle est DEMANDÉE à l'agent dans ses consignes et CONTRÔLÉE par le code (une réponse
hors limite lui est renvoyée, jusqu'à 3 essais), puis vérifiée dans rapport.md et à la validation. Seule exception :
l'extrait d'ouverture, que le code recale lui-même dans ses bornes (le Monteur choisit des phrases, pas des secondes).

Valeur absente ou illisible : défaut ci-dessous. Les changements valent pour les prochains traitements.
"""
from pathlib import Path

import yaml

FICHIER = Path("data/limites.yaml")

# (clé, groupe, libellé, aide, type, défaut, minimum, maximum) ; type "entier", "intervalle" (deux entiers) ou "decimal"
SCHEMA = [
    ("analyste.titre_court_car_max", "Chapitres du découpage (Analyste)", "Titre court : caractères au plus",
     "Titre de chapitre (chapitres YouTube de la vidéo complète, page Validation). Plus long : coupé « … ».",
     "entier", 45, 20, 100),
    ("analyste.theme_mots", "Chapitres du découpage (Analyste)", "Thème : nombre de mots",
     "Une phrase qui dit l'idée centrale du chapitre.", "intervalle", [10, 20], 3, 40),
    ("analyste.description_phrases", "Chapitres du découpage (Analyste)", "Description : nombre de phrases",
     "Résumé du chapitre (idées, exemples, références citées).", "intervalle", [3, 6], 1, 12),

    ("redacteur.titre_car_max", "Textes YouTube (Rédacteur)", "Titre : caractères au plus",
     "Titre affiché dans l'intro et le bandeau du film.", "entier", 60, 20, 120),
    ("redacteur.youtube_titre_car", "Textes YouTube (Rédacteur)", "Titre YouTube : caractères",
     "YouTube coupe l'affichage vers 70 caractères et refuse au-delà de 100.", "intervalle", [40, 90], 10, 100),
    ("redacteur.miniature_mots", "Textes YouTube (Rédacteur)", "Texte de miniature : nombre de mots",
     "Écrit en très gros sur la miniature : court = lisible sur un téléphone.", "intervalle", [2, 3], 1, 8),
    ("redacteur.accroche_mots_max", "Textes YouTube (Rédacteur)", "Accroche : mots au plus",
     "Phrase de l'opening animé (ouverture « opening »).", "entier", 6, 2, 20),
    ("redacteur.description_phrase1_car_max", "Textes YouTube (Rédacteur)", "Description : 1re phrase, caractères au plus",
     "Ce que YouTube montre sous le titre avant « Plus ».", "entier", 160, 60, 400),

    ("monteur.extrait_s", "Structure du chapitre (Monteur)", "Extrait d'ouverture : secondes",
     "Phrase forte de l'orateur qui ouvre la vidéo ; le code ajuste l'extrait dans ces bornes.",
     "intervalle", [6, 16], 3, 60),
    ("monteur.sous_parties", "Structure du chapitre (Monteur)", "Chapitres YouTube d'un film : nombre",
     "Sous-parties listées dans la description (repères de temps).", "intervalle", [3, 6], 1, 15),
    ("monteur.sous_partie_mots", "Structure du chapitre (Monteur)", "Chapitre YouTube : nombre de mots du titre",
     "", "intervalle", [3, 7], 1, 15),

    ("correcteur.ressemblance_min", "Correction de la transcription (Correcteur)", "Ressemblance minimale",
     "0 à 1 : un remplacement doit ressembler au mot entendu (« crabeau » → « crapaud » 0,71 ; « Rabaka » → "
     "« Rabbi » 0,55). Plus haut = moins d'inventions, mais plus de mots laissés tels quels.", "decimal", 0.6, 0.3, 0.95),
    ("correcteur.remplacement_mots_max", "Correction de la transcription (Correcteur)", "Remplacement : mots au plus",
     "Le Correcteur ne réécrit jamais une phrase, seulement le mot douteux.", "entier", 4, 1, 8),

    ("affichage.bandeau_car_max", "Affichage dans le film (rapport)", "Bandeau : caractères au plus",
     "Titre court du bandeau pendant l'enseignement (signalé dans le rapport au-delà).", "entier", 60, 20, 120),
    ("affichage.surtitre_car_max", "Affichage dans le film (rapport)", "Surtitre : caractères au plus",
     "Petite ligne dorée (événement, série).", "entier", 48, 10, 100),
    ("affichage.verset_mots_max", "Affichage dans le film (rapport)", "Verset : mots au plus",
     "Verset cité (texte exact de la Segond 1910).", "entier", 60, 10, 200),
]
PAR_CLE = {s[0]: s for s in SCHEMA}


def defauts():
    return {s[0]: s[5] for s in SCHEMA}


def _lire(path):
    try:
        d = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return {}
    out = {}
    for groupe, vals in d.items():
        if isinstance(vals, dict):
            out.update({f"{groupe}.{k}": v for k, v in vals.items()})
    return out


def verifier(cle, v):
    """Valeur propre pour `cle`, ou ValueError avec un message lisible."""
    _, _, libelle, _, typ, _, mini, maxi = PAR_CLE[cle]
    if typ == "intervalle":
        if not isinstance(v, (list, tuple)) or len(v) != 2:
            raise ValueError(f"{libelle} : deux nombres (minimum, maximum)")
        a, b = (int(x) for x in v)
        if not mini <= a <= b <= maxi:
            raise ValueError(f"{libelle} : de {mini} à {maxi}, minimum ≤ maximum")
        return [a, b]
    x = float(v) if typ == "decimal" else int(v)
    if not mini <= x <= maxi:
        raise ValueError(f"{libelle} : de {mini} à {maxi}")
    return round(x, 2) if typ == "decimal" else x


def charger(path=None):
    """{"analyste.titre_court_car_max": 45, ...} : data/limites.yaml, complété par les défauts (valeur fausse = défaut)."""
    out = defauts()
    for cle, v in _lire(path or FICHIER).items():
        if cle in PAR_CLE:
            try:
                out[cle] = verifier(cle, v)
            except (ValueError, TypeError):
                pass
    return out


def ecrire(valeurs, path=None):
    """Vérifie puis écrit toutes les limites (commentées) ; renvoie les valeurs écrites."""
    actuel = charger(path)
    for cle, v in (valeurs or {}).items():
        if cle not in PAR_CLE:
            raise ValueError(f"limite inconnue : {cle}")
        actuel[cle] = verifier(cle, v)
    lignes = ["# Limites des textes : demandées aux agents ET contrôlées par le code (agents/limites.py).",
              "# Modifiables ici ou dans l'interface (Réglages → Limites des textes) ; valent pour les prochains traitements.",
              "# Intervalle = [minimum, maximum]."]
    groupe = None
    for cle, nom, libelle, aide, typ, defaut, mini, maxi in SCHEMA:
        g, k = cle.split(".", 1)
        if g != groupe:
            groupe = g
            lignes += ["", f"{g}:                # {nom}"]
        v = actuel[cle]
        val = f"[{v[0]}, {v[1]}]" if typ == "intervalle" else str(v)
        lignes.append(f"  {k}: {val}".ljust(36) + f"# {libelle} (défaut {defaut})")
    Path(path or FICHIER).write_text("\n".join(lignes) + "\n", encoding="utf-8")
    return actuel


def description(path=None):
    """Pour l'interface : [{cle, groupe, libelle, aide, type, defaut, min, max, valeur}]."""
    v = charger(path)
    return [{"cle": c, "groupe": g, "libelle": l, "aide": a, "type": t, "defaut": d, "min": mi, "max": ma, "valeur": v[c]}
            for c, g, l, a, t, d, mi, ma in SCHEMA]


def intervalle(a, b, unite):
    """« 2 ou 3 mots », « 3 à 6 phrases », « 4 mots »."""
    if a == b:
        return f"{a} {unite}"
    return f"{a} ou {b} {unite}" if b == a + 1 else f"{a} à {b} {unite}"
