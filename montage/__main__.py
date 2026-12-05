"""Ligne de commande du pipeline 2 (même chose que les cellules du notebook montage_video.ipynb).

    python -m montage outputs/cpj2026-day1                          # toutes les étapes du rendu, chapitres « publier: true »
    python -m montage outputs/cpj2026-day1 --sections 3-10,12       # seulement ces chapitres
    python -m montage outputs/cpj2026-day1 --depuis assemblage      # reprendre à une étape
    python -m montage outputs/cpj2026-day1 --etapes series,transcription,textes   # préparer les textes d'une nouvelle vidéo
    python -m montage outputs/cpj2026-day1 --preset veryfast        # essai rapide (qualité moindre)
    python -m montage outputs/cpj2026-day2 --etapes synchroniser,publication   # envoi YouTube en privé planifié (cron)
    python -m montage outputs/cpj2026-day2 --tout --jobs 2 --jour "Day 2" --orateur "Théodore Andoseh"
                                                                    # TOUT, sans arrêt (la nuit) : textes par ministral-3:14b
                                                                    # (Claude en repli), rendu VAAPI, relecture des
                                                                    # miniatures, contrôle,
                                                                    # rapport.md ; notification à la fin

Chaque étape saute ce qui est déjà à jour : une relance après une coupure reprend là où elle s'était arrêtée.
"""
import argparse
import shutil
import sys
import subprocess
import time

import yaml

from decoupage import progression as prog
from decoupage.utils import empecher_veille, reglages_cli

from .config import MontageConfig
from . import pipeline as P
from . import validation

ETAPES = ["transcription", "correction", "validation", "series", "textes", "medias", "apercus", "sous_titres",
          "animation", "assemblage", "exports", "relecture", "controle"]   # validation : arrêt jusqu'à ta validation
PUBLICATION = ["synchroniser", "publication"]        # jamais lancées par --tout : --etapes publication (ou cron)
RENDU = ETAPES[ETAPES.index("medias"):]


def numeros(texte):
    """ "3-10,12" → [3, 4, ..., 10, 12] ; "" → []."""
    out = []
    for morceau in filter(None, (texte or "").split(",")):
        a, _, b = morceau.partition("-")
        out += list(range(int(a), int(b or a) + 1))
    return out


def notifier(titre, message, urgent=False):
    """Notification de bureau (notify-send), sans erreur si elle n'est pas disponible."""
    if shutil.which("notify-send"):
        subprocess.run(["notify-send", *(["-u", "critical"] if urgent else []), titre, message], check=False)


def main():
    ap = argparse.ArgumentParser(prog="python -m montage", description="Montage des chapitres en vidéos prêtes à publier.")
    ap.add_argument("video_dir", help="dossier du pipeline 1, ex. outputs/cpj2026-day1")
    ap.add_argument("--sections", default="", help="chapitres, ex. 3-10,12 (défaut : tous ceux marqués publier: true)")
    ap.add_argument("--etapes", default="", help=f"étapes à lancer, parmi {','.join(ETAPES)} (défaut : rendu = {','.join(RENDU)})")
    ap.add_argument("--tout", action="store_true", help="toutes les étapes, de series à controle, sans arrêt")
    ap.add_argument("--depuis", default="", help="lancer les étapes du rendu à partir de celle-ci")
    ap.add_argument("--preset", default=None, help="vitesse x264 : veryfast (essai) ... slow")
    ap.add_argument("--crf", type=int, default=None, help="qualité (x264 : CRF ; vaapi : qp), défaut celui de MontageConfig")
    ap.add_argument("--tune", default=None, help="réglage fin x264, ex. film")
    ap.add_argument("--encodeur", default=None, choices=["x264", "vaapi"], help="vaapi (iGPU AMD, défaut) ou x264 (CPU)")
    ap.add_argument("--redaction", default=None, choices=["local_puis_claude", "claude", "local"],
                    help="textes : agents locaux puis Claude pour leurs échecs (défaut), Claude d'abord, ou local seul")
    ap.add_argument("--evenement", default=None, help="événement (surtitre, tags), ex. \"CPJ 2026\" ; repris dans textes.yaml à sa création")
    ap.add_argument("--jour", default=None, help="jour de l'événement, ex. \"Day 2\" ; repris dans textes.yaml à sa création")
    ap.add_argument("--orateur", default=None, help="nom affiché dans le bandeau et les crédits ; repris dans textes.yaml à sa création")
    ap.add_argument("--jobs", type=int, default=1, help="chapitres assemblés en même temps")
    ap.add_argument("--force", default="", help="étapes à refaire même si à jour, ex. animation,assemblage")
    ap.add_argument("--reglage", action="append", default=[], metavar="CLE=VALEUR",
                    help="réglage de montage/config.py pour ce traitement (répétable), ex. CRF=22")
    ap.add_argument("--chaine", action="append", default=[], metavar="a.b=VALEUR",
                    help="réglage de data/montage_chaine.yaml pour ce traitement (répétable), ex. publication.mode=prive")
    a = ap.parse_args()

    tous = ETAPES if a.tout else RENDU
    etapes = a.etapes.split(",") if a.etapes else (tous[tous.index(a.depuis):] if a.depuis else tous)
    inconnues = [e for e in etapes if e not in ETAPES + PUBLICATION]
    if inconnues:
        ap.error(f"étapes inconnues : {inconnues}")
    choix = {"PRESET": a.preset, "TUNE": a.tune, "ENCODEUR": a.encodeur, "CRF": a.crf, "REDACTION": a.redaction,
             "EVENEMENT": a.evenement, "JOUR": a.jour, "ORATEUR": a.orateur}
    choix = {**reglages_cli(MontageConfig, a.reglage), **{k: v for k, v in choix.items() if v is not None}}
    choix.setdefault("SECTIONS", numeros(a.sections))
    choix.setdefault("JOBS", a.jobs)
    cfg = MontageConfig(VIDEO_DIR=a.video_dir, FORCE=set(filter(None, a.force.split(","))), **choix)
    prog.dossier(cfg.video_dir)
    prog.debut("publication" if set(etapes) <= set(PUBLICATION) else "montage", etapes, video=cfg.video_id)
    try:
        ctx = P.charger(cfg)
    except BaseException as err:
        prog.erreur(f"{type(err).__name__} : {err}")
        raise
    for paire in a.chaine:                                    # réglages de la chaîne pour ce traitement seulement
        cle, _, texte = paire.partition("=")
        bloc, *reste = cle.strip().split(".")
        val = yaml.safe_load(texte) if texte.strip() else ""
        if reste:
            ctx.chaine.setdefault(bloc, {})[reste[0]] = val
        else:
            ctx.chaine[bloc] = val
    debut = time.time()
    e = ""
    try:
        with empecher_veille(f"montage {cfg.video_id}"):      # écran rabattu : pas de mise en veille pendant le montage
            for e in etapes:
                t0 = time.time()
                print(f"\n===== {e} =====", flush=True)
                prog.etape(e, n=len(P.chapitres(ctx)) if e not in ("series", "synchroniser") else None)
                getattr(P, f"etape_{e}")(ctx)
                prog.fin_etape()
                print(f"----- {e} : {(time.time() - t0) / 60:.1f} min", flush=True)
    except validation.AttenteValidation as err:
        prog.attente(str(err))
        print(f"\nEn attente de validation : {err}", flush=True)
        notifier(f"Montage {cfg.video_id} : à valider", str(err))
        sys.exit(validation.CODE_ATTENTE)
    except BaseException as err:
        prog.erreur(f"étape {e} : {type(err).__name__} : {str(err)[:300]}")
        notifier(f"Montage {cfg.video_id} : échec", f"étape {e} : {str(err)[:200]}", urgent=True)
        raise
    prog.fin()
    duree = f"{(time.time() - debut) / 60:.0f} min"
    print(f"\nTerminé en {duree}.")
    rapport = cfg.montage_dir / "rapport.md"
    notifier(f"Montage {cfg.video_id} terminé ({duree})", f"Rapport : {rapport}" if rapport.exists() else "")


if __name__ == "__main__":
    main()
