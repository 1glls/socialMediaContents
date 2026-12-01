# socialMediaContents : repères pour Claude Code

Longues prédications en français → chapitres → vidéos YouTube montées. PC local sans GPU dédié (Ryzen 5 6600H,
iGPU Radeon 660M, 26 Go de RAM, disque presque plein). Tout est gratuit : LLM en local (Ollama, ministral-3:14b, un seul modèle), Claude
(abonnement Claude Code, pas d'API payante) en repli des textes.

## Carte
- `decoupage/` : pipeline 1 (`python -m decoupage SRC [--sorties ...] [--reglage CLE=VALEUR]`) (Whisper medium → bge-m3 → frontières → LLM thèmes → `outputs/<video>/sections.json`, `transcript.json`).
- `montage/` : pipeline 2 (`python -m montage outputs/<video> --tout --jobs 2`). Étapes dans `montage/pipeline.py` :
  series, transcription, textes, medias, apercus, sous_titres, animation, assemblage, exports, relecture, controle ;
  publication YouTube à part (`--etapes synchroniser,publication`).
- `interface/` : interface graphique (`python -m interface`) : `serveur/` (FastAPI : catalogue, plans de traitement,
  file d'attente, SSE) et `web/` (React/Tailwind, à reconstruire avec `npm run build` après modification de `src/`).
  Avancement des pipelines : `decoupage/progression.py` → `outputs/<video>/progression.jsonl`.
- `montage/archive.py` : gros fichiers ↔ disque SAVE (`/run/media/guillias/SAVE/socialMediaContents`, NTFS, parfois démonté
  après redémarrage : `udisksctl mount -b /dev/disk/by-label/SAVE`). `montage/apprentissage.py` : vidéos publiées →
  `data/style/corpus.json` (exemples) et `data/style/regles.md` (règles de style, modifiables par l'utilisateur).
- Service : `systemctl --user restart socialmedia-studio` (interface sur le port 8765, aussi depuis le GSM).
- `agents/` : agents locaux à rôle fixe (Rédacteur, Monteur...), essayés en premier : `base.py` (cycle, validation, repli),
  `roles.py` (consignes, schémas, validations), `modeles.yaml` (modèle Ollama par rôle).
- `montage/redaction_claude.py` : repli des textes en échec par `claude -p` (abonnement, sans outils), validés par le code.
- `agents/lexique.py` + `data/glossaire.yaml` : mots admis dans les textes affichés (dictionnaire Hunspell via `spylls`,
  Bible, glossaire) ; un mot inconnu (faute de transcription) est refusé au Rédacteur et signalé dans le rapport.
  `montage/relecture.py` : le modèle local lit chaque miniature, texte refusé → réécrit (RELECTURE="corriger").
  Corrections à la main : fiche vidéo de l'interface (`interface/serveur/corrections.py`, `web/src/ui/Corrections.tsx`).
- `montage/bible.py` : texte exact des versets (Segond 1910, `data/bible/lsg1910.json`) ; un LLM n'écrit jamais un verset.
- `studio/` : gabarits HyperFrames (intro, ending) ; lire `studio/CLAUDE.md` avant d'y toucher.
- Réglages : `data/montage_chaine.yaml` (chaîne, chants, son, publication), `data/series.yaml`,
  `outputs/<video>/montage/textes.yaml` (textes par chapitre, jamais écrasés).
- Rapports : `outputs/<video>/montage/rapport.md`, `agents_journal.json`.

## Règles de travail
- Ne jamais lire en entier : `transcript.json`, `NN/mots.json`, `*.mp4`, `*.wav`, `data/bible/lsg1910.json`.
  Pour rédiger un chapitre, lire seulement `outputs/<video>/montage/NN/dossier_redaction.md` (skill `/rediger`).
- Calculs longs (Whisper, rendus, assemblage) : en arrière-plan, sans surveiller en boucle.
- RAM : un seul gros modèle à la fois (Whisper, bge-m3, Ollama, Chrome) ; décharger Ollama avant les rendus.
- Notebooks `*.ipynb` : l'utilisateur les a souvent ouverts dans VS Code ; lui demander de les fermer avant de les modifier.
- Tests : `python -m pytest tests` (fonctions pures, sans vidéo ni LLM).
- L'utilisateur relit dans YouTube Studio au moment de la publication : pas d'arrêt pour relecture avant le rendu.
