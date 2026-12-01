"""Ligne de commande du pipeline 1 (mêmes étapes que le notebook decoupage_thematique.ipynb), sans surveillance.

    python -m decoupage data/CPJ2026-day2.mp4                       # transcription, thèmes, exports, chapitres vidéo
    python -m decoupage data/CPJ2026-day2.mp4 --force themes        # refaire les thèmes, garder la transcription
    python -m decoupage data/CPJ2026-day2.mp4 --sorties transcription          # seulement la transcription
    python -m decoupage "https://www.youtube.com/playlist?list=..." --playlist --playlist-items 1,3-5
    python -m decoupage data/video.mp4 --reglage WHISPER_MODEL=small --reglage TARGET_SECTION_SEC=600

Sorties (--sorties, séparées par des virgules ; défaut : celles de decoupage/config.py) :
  transcription    transcript.json, transcription.srt, transcription.txt
  themes           sections.json, plan_thematique.txt, chapitres_youtube.txt, chapitres.ffmetadata, transcription_structuree.md
  video_chapitres  <id>_chapitres.mp4 (copie de la vidéo avec les chapitres intégrés)
  sections_video   sections_video/ (un fichier par chapitre)

Résultats dans outputs/<nom de la vidéo>/. Chaque étape réutilise ce qui est déjà fait sauf celles de --force.
L'avancement est écrit dans outputs/<vidéo>/progression.jsonl (lu par l'interface : python -m interface).
Le PC ne se met pas en veille pendant la transcription et les thèmes.
"""
import argparse
import json
import os

from . import progression as prog
from .config import Config
from .utils import reglages_cli

SORTIES = ("transcription", "themes", "video_chapitres", "sections_video")


def main():
    ap = argparse.ArgumentParser(prog="python -m decoupage", description="Découpage thématique d'une vidéo (pipeline 1).")
    ap.add_argument("input", help="fichier vidéo, dossier de vidéos ou URL YouTube (vidéo ou playlist)")
    ap.add_argument("--sorties", default="", help=f"résultats voulus, parmi {','.join(SORTIES)}")
    ap.add_argument("--force", default="", help="étapes à refaire malgré le cache, parmi audio,transcribe,themes,video")
    ap.add_argument("--playlist", action="store_true", help="URL watch?v=..&list=.. : traiter toute la playlist")
    ap.add_argument("--playlist-items", default="", help="vidéos de la playlist à traiter, ex. 1,3-5")
    ap.add_argument("--modele", default=None, help="modèle Ollama des thèmes (défaut : LLM_MODEL de decoupage/config.py)")
    ap.add_argument("--sans-video", action="store_true", help="ne pas écrire la copie de la vidéo avec chapitres intégrés")
    ap.add_argument("--reglage", action="append", default=[], metavar="CLE=VALEUR",
                    help="réglage de decoupage/config.py pour ce traitement (répétable)")
    a = ap.parse_args()

    choix = {"LLM_MODEL": a.modele, **reglages_cli(Config, a.reglage)}
    sorties = [s for s in a.sorties.split(",") if s]
    inconnues = [s for s in sorties if s not in SORTIES]
    if inconnues:
        ap.error(f"sorties inconnues : {inconnues}")
    if sorties:
        themes = any(s in sorties for s in ("themes", "video_chapitres", "sections_video"))
        choix.update(RUN_THEMES=themes, RUN_VIDEO=themes, EMBED_CHAPTERS="video_chapitres" in sorties,
                     CUT_SECTIONS="sections_video" in sorties, EXPORT_FULL_TEXT=themes)
    if a.sans_video:
        choix["EMBED_CHAPTERS"] = False
    if a.playlist_items:
        choix.update(PLAYLIST=True, PLAYLIST_ITEMS=a.playlist_items)
    cfg = Config(INPUT=a.input, PLAYLIST=a.playlist or bool(a.playlist_items),
                 FORCE=set(filter(None, a.force.split(","))), INSTALL_DEPS=False,
                 **{k: v for k, v in choix.items() if v is not None})

    from .environment import setup_environment
    from .exports import export_full_text, show_results
    from .source import resolve_sources
    from .themes import build_sections
    from .transcription import transcribe
    from .video import cut_video

    etapes = ["transcription"] + (["vecteurs", "themes", "exports"] if cfg.RUN_THEMES else []) + (
        ["video"] if cfg.RUN_VIDEO and cfg.RUN_THEMES else [])
    prog.debut("decoupage", ["audio"] + etapes, source=a.input)
    try:
        env = setup_environment(cfg)
        prog.etape("audio")
        projects = resolve_sources(cfg, env)
        for p in projects:
            prog.dossier(p.dir)
        prog.fin_etape(videos=len(projects))
        if os.environ.get("SMC_PROJETS"):                     # l'interface enchaîne le montage sur ces dossiers
            with open(os.environ["SMC_PROJETS"], "w", encoding="utf-8") as f:
                json.dump([str(p.dir) for p in projects], f)
        transcribe(cfg, env, projects)
        if cfg.RUN_THEMES:
            build_sections(cfg, env, projects)
            export_full_text(cfg, projects)
            if cfg.RUN_VIDEO:
                cut_video(cfg, env, projects)
        show_results(cfg, env, projects)
    except BaseException as e:
        prog.erreur(f"{type(e).__name__} : {e}")
        raise
    prog.fin()


if __name__ == "__main__":
    main()
