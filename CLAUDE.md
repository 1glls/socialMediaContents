# socialMediaContents : repères pour Claude Code

Longues prédications en français → chapitres → vidéos YouTube montées. PC local sans GPU dédié (Ryzen 5 6600H,
iGPU Radeon 660M, 26 Go de RAM, disque presque plein). Tout est gratuit : LLM en local (Ollama, ministral-3:14b, un seul modèle), Claude
(abonnement Claude Code, pas d'API payante) en repli des textes.

## Carte
- `decoupage/` : pipeline 1 (`python -m decoupage SRC [--sorties ...] [--reglage CLE=VALEUR]`) (Whisper medium → bge-m3 → frontières → agent Analyste pour les thèmes → `outputs/<video>/sections.json`, `transcript.json`).
- `montage/` : pipeline 2 (`python -m montage outputs/<video> --tout --jobs 2`). Étapes dans `montage/pipeline.py` :
  transcription, correction, validation, series, textes, medias, apercus, sous_titres, animation, assemblage, exports,
  relecture, controle ;
  publication YouTube à part (`--etapes synchroniser,publication`).
- `interface/` : interface graphique (`python -m interface`) : `serveur/` (FastAPI : catalogue, plans de traitement,
  file d'attente, SSE ; code 3 du montage → tâche « À valider », reprise à la validation) et `web/` (React/Tailwind, à
  reconstruire avec `npm run build` après modification de `src/` ; page Validation : `web/src/pages/Validation.tsx`).
  Avancement des pipelines : `decoupage/progression.py` → `outputs/<video>/progression.jsonl`.
- `montage/archive.py` : gros fichiers ↔ disque SAVE (`/run/media/guillias/SAVE/socialMediaContents`, NTFS, parfois démonté
  après redémarrage : `udisksctl mount -b /dev/disk/by-label/SAVE`). `montage/apprentissage.py` : vidéos publiées →
  `data/style/corpus.json` (exemples) et `data/style/regles.md` (règles de style, modifiables par l'utilisateur).
- Service : `systemctl --user restart socialmedia-studio` (interface sur le port 8765, aussi depuis le GSM).
- `agents/` : agents locaux à rôle fixe (Rédacteur, Monteur, Relecteur, Correcteur, Analyste), essayés en premier : `base.py` (cycle, validation, repli),
  `roles.py` (consignes, schémas, validations), `modeles.yaml` (modèle Ollama par rôle).
- `agents/limites.py` + `data/limites.yaml` : limites des textes (titres, miniature, thème, extrait, Correcteur…),
  demandées aux agents ET contrôlées par le code ; jamais de nombre en dur dans une consigne ou une validation
  (`roles.regles_redacteur()`, `systeme_monteur()`, `systeme_analyste()`… lisent les limites à chaque appel).
- `montage/redaction_claude.py` : repli des textes en échec par `claude -p` (abonnement, sans outils), validés par le code.
- `decoupage/consommation.py` : compteur unique des tokens (`data/tokens.jsonl`, lu par l'interface). Tout nouvel appel
  de modèle passe par `redaction_claude.appeler` (Claude), `agents.base.Agent` ou `decoupage.llm` (local), ou appelle `consommation.noter`.
- `agents/lexique.py` + `data/glossaire.yaml` : mots admis dans les textes affichés (dictionnaire Hunspell via `spylls`,
  Bible, glossaire) ; un mot inconnu (faute de transcription) est refusé au Rédacteur et signalé dans le rapport.
  Rubrique `notes` du glossaire (sens d'un mot, saisi à la validation) : `lexique.notes_pour(texte)` la joint aux
  demandes du Correcteur, de l'Analyste et du Rédacteur (et au dossier de Claude) quand le mot y apparaît.
  `montage/relecture.py` : le modèle local lit chaque miniature, texte refusé → réécrit (RELECTURE="corriger").
  Corrections à la main : fiche vidéo de l'interface (`interface/serveur/corrections.py`, `web/src/ui/Corrections.tsx`).
- `montage/correction.py` (étape `correction`, après `transcription`) : glossaire puis agent Correcteur sur les mots
  inconnus du lexique (remplacement accepté seulement s'il ressemble au mot entendu : ni traduction ni invention ; mot
  répété type « Rabaka Rabaka » jamais envoyé au modèle) → `NN/corrections.json` ; `pipeline.mots()` renvoie les mots
  corrigés (`mots_bruts()` = mots.json, jamais modifié).
  Pipeline 1 : thèmes par l'agent Analyste (`decoupage/themes.py`, `agents/roles.py`), repli extractif.
- `montage/validation.py` (étape `validation`) : arrêt avant `series`/`textes` jusqu'à la validation de l'utilisateur ;
  état dans `outputs/<video>/validation.json` (avec les brouillons : sauvegarde progressive de la page Validation) ;
  passage autour d'un mot réécrit par l'utilisateur → éléments `origine: "main"` (`correction.modifications`, diff mot à mot) ;
  décisions écrites dans `NN/corrections.json` et `sections.json`.
- `montage/bible.py` : texte exact des versets (Segond 1910, `data/bible/lsg1910.json`) ; un LLM n'écrit jamais un verset.
- `studio/` : gabarits HyperFrames (intro, ending) ; lire `studio/CLAUDE.md` avant d'y toucher.
- Réglages : `data/montage_chaine.yaml` (chaîne, chants, son, publication), `data/series.yaml`,
  `outputs/<video>/montage/textes.yaml` (textes par chapitre, jamais écrasés).
- Rapports : `outputs/<video>/montage/rapport.md`, `agents_journal.json` (montage) et `outputs/<video>/agents_journal.json` (Analyste).

## Règles de travail
- Ne jamais lire en entier : `transcript.json`, `NN/mots.json`, `*.mp4`, `*.wav`, `data/bible/lsg1910.json`.
  Pour rédiger un chapitre, lire seulement `outputs/<video>/montage/NN/dossier_redaction.md` (skill `/rediger`).
- Calculs longs (Whisper, rendus, assemblage) : en arrière-plan, sans surveiller en boucle.
- RAM : un seul gros modèle à la fois (Whisper, bge-m3, Ollama, Chrome) ; décharger Ollama avant les rendus.
- Notebooks `*.ipynb` : l'utilisateur les a souvent ouverts dans VS Code ; lui demander de les fermer avant de les modifier.
- Tests : `python -m pytest tests` (fonctions pures, sans vidéo ni LLM).
- Validation manuelle AVANT le rendu (`montage/validation.py`, étape `validation`) : le montage s'arrête (code 3, tâche
  « À valider ») tant que l'utilisateur n'a pas validé dans l'interface (page Validation, utilisable sur le téléphone)
  les thèmes de l'Analyste et chaque mot douteux de la transcription (contexte + écoute) ; il reprend ensuite tout
  seul. Toute nouvelle correction automatique doit passer par cette validation. Les textes YouTube, eux, sont relus
  dans YouTube Studio à la publication.
