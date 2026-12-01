"""Réglages du pipeline 2 (montage) : les mêmes noms que dans la cellule « Configuration » du notebook.

Les réglages communs à toutes les vidéos (chaîne, chants, son, habillage, sous-titres) sont dans
`data/montage_chaine.yaml` ; les textes de chaque chapitre dans `outputs/<video>/montage/textes.yaml`.
"""
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class MontageConfig:
    # --- Vidéo à monter ---------------------------------------------------------
    VIDEO_DIR: str = "outputs/cpj2026-day1"     # dossier produit par le pipeline 1 (sections.json, transcript.json, audio.wav)
    SOURCE: str = ""                            # vidéo d'origine ; "" = data/<sections.json:source>
    SECTIONS: list = field(default_factory=list)   # chapitres à monter, ex. [1, 2] ; [] = tous ceux marqués publier: true

    # --- Contexte écrit dans le brouillon des textes ------------------------------
    EVENEMENT: str = "CPJ 2026"                 # surtitre de l'opening
    JOUR: str = ""                              # "" = tiré du nom de la vidéo (« JOUR 3 » → Jour 3, « day1 » → Day 1)
    ORATEUR: str = ""                           # nom affiché dans le bandeau et les crédits ("" = masqué)

    # --- Fichiers communs --------------------------------------------------------------
    CHAINE_YAML: str = "data/montage_chaine.yaml"
    SERIES_YAML: str = "data/series.yaml"
    STUDIO_DIR: str = "studio"

    # --- Séries (thèmes qui reviennent d'une vidéo à l'autre) -----------------------------
    SIMILARITE_SERIE: float = 0.72              # 0-1 : ressemblance minimale des titres pour rattacher un thème à une série existante

    # --- Rédaction ---------------------------------------------------------------------
    REDACTION: str = "local_puis_claude"        # agents locaux (agents/modeles.yaml), Claude sans fenêtre pour leurs échecs
                                                # "claude" : Claude d'abord, agents locaux en repli ; "local" : sans Claude
    REDACTION_MODELE: str = "sonnet"            # modèle Claude utilisé par `claude -p` (abonnement)
    CLAUDE_CLI: str = ""                        # chemin de l'exécutable claude ; "" = PATH, puis l'extension VS Code
    RELECTURE: str = "corriger"                 # miniatures relues par le modèle local (vision) : "corriger" (texte refusé
                                                # → réécrit, miniature refaite) | "signaler" (rapport.md) | "non"
    LLM_BACKEND: str = "openai"                 # "openai" (Ollama) | "anthropic" | "none" (brouillon sans LLM)
    LLM_BASE_URL: str = "http://localhost:11434/v1"
    LLM_MODEL: str = "ministral-3:14b"
    LLM_API_KEY: str = ""
    ANTHROPIC_MODEL: str = "claude-sonnet-5-5"
    ANTHROPIC_URL: str = "https://api.anthropic.com/v1/messages"

    # --- Rendu ---------------------------------------------------------------------------
    HYPERFRAMES: str = "hyperframes@0.9.39"
    CRF: int = 24                               # qualité du film (plus petit = meilleur, plus lourd) : qp pour vaapi, CRF pour x264
    PRESET: str = "medium"                      # vitesse x264 : veryfast (brouillon) ... slow
    TUNE: str = ""                              # réglage fin x264 : "film" pour une prise de vue réelle ; "" = aucun
    ENCODEUR: str = "vaapi"                     # "vaapi" (encodeur matériel de l'iGPU AMD, 2× plus rapide) | "x264" (CPU)
    JOBS: int = 1                               # chapitres assemblés en même temps (2 = bon compromis sur 6 cœurs / 12 threads)
    FORCE: set = field(default_factory=set)     # étapes à refaire : {"textes", "medias", "sous_titres", "animation", "assemblage"}

    def __post_init__(self):
        self.FORCE = set(self.FORCE)
        self.SECTIONS = [int(s) for s in self.SECTIONS]

    # chemins dérivés
    @property
    def video_dir(self):
        return Path(self.VIDEO_DIR)

    @property
    def montage_dir(self):
        return self.video_dir / "montage"

    @property
    def video_id(self):
        return self.video_dir.name
