"""Journal d'avancement des deux pipelines, lu par l'interface (python -m interface).

Une ligne JSON par événement dans `outputs/<vidéo>/progression.jsonl` (et dans $SMC_PROGRESSION si l'interface a
lancé le traitement). Bibliothèque standard seulement ; aucune erreur d'écriture ne doit gêner le calcul.

    from decoupage import progression as prog
    prog.dossier("outputs/cpj2026-day2")              # où écrire (dès que le dossier de la vidéo est connu)
    prog.debut("montage", ["textes", "assemblage"])   # un traitement commence : liste des étapes prévues
    prog.etape("textes", n=12)                        # une étape commence (n : nombre d'éléments, si connu)
    prog.avance(3, 12, "chapitre 3 · Rédacteur · essai 1")   # au plus une écriture par seconde
    prog.info(modele="ministral-3:14b", contexte=12288)      # détails affichés (modèle, tokens...)
    prog.fin_etape()                                  # l'étape est finie
    prog.fin() / prog.erreur("message")

Événements : {"t": horodatage, "type": debut|etape|avance|info|fin_etape|fin|erreur|attente, "pipeline", "etape", ...}.
« attente » : le traitement s'est arrêté proprement et attend l'utilisateur (validation manuelle avant le rendu).
"""
import json
import os
import time
from pathlib import Path

NOM = "progression.jsonl"
_etat = {"dossiers": [], "pipeline": "", "etape": "", "dernier": 0.0, "tampon": []}


def dossier(chemin):
    """Ajoute le dossier de la vidéo comme destination (plusieurs vidéos : une playlist). Les événements déjà émis
    depuis le dernier « debut » y sont recopiés, pour que le journal de la vidéo soit complet."""
    if chemin:
        p = Path(chemin) / NOM
        if p not in _etat["dossiers"]:
            _etat["dossiers"].append(p)
            try:
                p.parent.mkdir(parents=True, exist_ok=True)
                with open(p, "a", encoding="utf-8") as f:
                    f.writelines(_etat["tampon"])
            except OSError:
                pass


def _cibles():
    out = list(_etat["dossiers"])
    env = os.environ.get("SMC_PROGRESSION")
    if env:
        out.append(Path(env))
    return out


def _ecrire(evt):
    evt = {"t": round(time.time(), 1), "pipeline": _etat["pipeline"], "etape": _etat["etape"], **evt}
    ligne = json.dumps(evt, ensure_ascii=False) + "\n"
    if evt["type"] == "debut":
        _etat["tampon"] = []
    if len(_etat["tampon"]) < 500:
        _etat["tampon"].append(ligne)
    for p in _cibles():
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            with open(p, "a", encoding="utf-8") as f:
                f.write(ligne)
        except OSError:
            pass


def debut(pipeline, etapes=(), **infos):
    _etat.update(pipeline=pipeline, etape="")
    _ecrire({"type": "debut", "etapes": list(etapes), "pid": os.getpid(), **infos})


def etape(nom, n=None, **infos):
    _etat["etape"] = nom
    _etat["dernier"] = 0.0
    _ecrire({"type": "etape", "n": n, **infos})


def avance(i, n=None, detail="", force=False, **infos):
    """i sur n (unités libres : chapitres, secondes de vidéo...) ; limité à une écriture par seconde."""
    maintenant = time.time()
    if not force and maintenant - _etat["dernier"] < 1.0 and (n is None or i < n):
        return
    _etat["dernier"] = maintenant
    _ecrire({"type": "avance", "i": i, "n": n, "detail": detail, **infos})


def info(**infos):
    _ecrire({"type": "info", **infos})


def fin_etape(**infos):
    _ecrire({"type": "fin_etape", **infos})


def fin(**infos):
    _ecrire({"type": "fin", **infos})
    _etat["etape"] = ""


def erreur(message, **infos):
    _ecrire({"type": "erreur", "message": str(message)[:500], **infos})


def attente(message, **infos):
    """Arrêt volontaire : l'étape en cours attend une action de l'utilisateur (validation manuelle)."""
    _ecrire({"type": "attente", "message": str(message)[:500], **infos})
