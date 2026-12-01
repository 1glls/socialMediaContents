# socialMediaContents

Outils pour transformer de longues vidéos d'enseignement (prédications, conventions, réunions en français) en contenus pour les réseaux sociaux : **YouTube d'abord**, puis Instagram et TikTok.

Le projet a deux pipelines, qui communiquent uniquement par les fichiers de `outputs/<vidéo>/` :

| | Pipeline 1 : **découpage** | Pipeline 2 : **montage** |
| --- | --- | --- |
| Rôle | Vidéo longue → chapitres thématiques (titre, thème, description, fichier vidéo) | Chapitre → vidéo prête à publier : opening animé, sous-titres, bandeau, logo, ending |
| Code | [`decoupage/`](decoupage/) | [`montage/`](montage/) + gabarits d'animation [`studio/`](studio/) |
| Notebook | [`decoupage_thematique.ipynb`](decoupage_thematique.ipynb) | [`montage_video.ipynb`](montage_video.ipynb) |
| Outils | faster-whisper, bge-m3, Ollama, ffmpeg | HyperFrames (HTML → vidéo), ffmpeg, Pillow, OpenCV, Ollama |
| État | **terminé** (phase 1) | **utilisable** (voir [Pipeline 2](#pipeline-2--montage)) |

Une **interface graphique** locale ([`interface/`](interface/), section [Interface](#interface)) les pilote toutes les deux : lancer un traitement, suivre son avancement en direct, voir ce qui a été traité et publié.

Ils sont séparés parce que leurs outils et leurs rythmes diffèrent. Le découpage tourne une fois par vidéo et prend des heures. Le montage se relance souvent pour ajuster le style. Le pipeline 2 réutilise les fonctions du pipeline 1 (outils, moteurs LLM) au lieu de les recopier.

---

## Pipeline 1 : découpage

[www.youtube.com/watch?v=eC26CBR310E&amp;list=PLtWYbjRdhgw4ob1BG4mqOBaz-TFf5osn-&amp;index=2](https://www.youtube.com/watch?v=eC26CBR310E&list=PLtWYbjRdhgw4ob1BG4mqOBaz-TFf5osn-&index=2)Le notebook [`decoupage_thematique.ipynb`](decoupage_thematique.ipynb) enchaîne quatre étapes. Il ne contient que la configuration et un appel par étape : le code est rangé par composant dans le dossier [`decoupage/`](decoupage/) (voir [Structure du dépôt](#structure-du-dépôt)).

1. **Transcription** horodatée (au mot près) avec [faster-whisper][faster-whisper], ou import d'un sous-titre `.vtt` / `.srt` existant (Teams, Zoom).
2. **Détection des changements de sujet** : le texte est découpé en blocs de 30 s, puis vectorisé (`BAAI/bge-m3`). On compare ensuite les 3 minutes avant et après chaque point de coupure possible. Les creux de similarité deviennent des frontières, recalées sur la pause ou la fin de phrase la plus proche.
3. **Rédaction par un LLM local** (Qwen2.5 7B via Ollama) : pour chaque section, le modèle rédige un thème en une phrase, un titre court de chapitre et une description. Il indique aussi si la section prolonge la précédente. Dans ce cas, les deux sont fusionnées ou numérotées « 1/2, 2/2 ». Un garde-fou par similarité des thèmes (seuil 0,88) rattrape les suites que le LLM n'a pas signalées.
4. **Découpage vidéo** avec ffmpeg : un fichier par section, une copie de la vidéo complète avec chapitres intégrés et la liste des chapitres à coller dans la description YouTube.

Chaque étape écrit son résultat sur le disque et **est sautée si ce résultat existe déjà**. Pour en relancer une, utilise `FORCE = {"transcribe"}`, `{"themes"}` ou `{"video"}`.

## Installation (PC local, sans GPU)

Configuration de référence : Linux, CPU seul, Anaconda (Python 3.13).

```bash
# 1. ffmpeg
sudo apt install ffmpeg

# 2. Dépendances Python (le notebook installe aussi ce qui manque si INSTALL_DEPS = True)
pip install faster-whisper sentence-transformers soundfile numpy requests tqdm yt-dlp spylls
sudo apt install hunspell-fr   # dictionnaire français (souvent déjà présent : /usr/share/hunspell/fr_FR.dic)

# 3. LLM local : Ollama (version récente) + un seul modèle pour les deux pipelines, ~9 Go
ollama pull ministral-3:14b

# Le même modèle sert aux agents des textes du montage (Claude sans fenêtre en repli)
```

Le contexte (12 288 tokens) est demandé à chaque appel (`LLM_NUM_CTX` dans `decoupage/config.py`, `num_ctx` dans `agents/modeles.yaml`) : avec les 4k par défaut d'Ollama, les sections longues (environ 20 000 caractères) seraient tronquées.

Le notebook fonctionne aussi sur **Google Colab (GPU T4)** : Whisper `large-v3-turbo` et Qwen2.5-7B en 4 bits via `transformers`. Sur Colab, la deuxième cellule récupère le code par `git clone` : le dossier `decoupage/` doit donc être **poussé sur GitHub**. Les backends `openai` (tout serveur compatible) et `anthropic` sont possibles, mais **le texte est alors envoyé à un tiers**.

## Utilisation (pipeline 1)

1. Ouvre `decoupage_thematique.ipynb` et modifie **uniquement la cellule « Configuration »** :
   - `INPUT` : un fichier (par ex. `data/ma_video.mp4`), une **URL YouTube** (vidéo ou playlist) ou un **dossier de vidéos** ;
   - `INITIAL_PROMPT` / `GLOSSARY` : noms propres et jargon à bien orthographier (Jésus-Christ, CMCI, CMFI, ZTF…) ;
   - `TARGET_SECTION_SEC`, `MIN_SECTION_SEC`, `MAX_SECTION_SEC` : longueur des sections (8 min visées par défaut, entre 5 et 20 min).
2. Exécute toutes les cellules.
3. Les résultats arrivent dans `outputs/<nom-de-la-video>/`.

Sans notebook, la même chose en ligne de commande (par exemple la nuit) :

```bash
python -m decoupage data/CPJ2026-day2.mp4                  # tout ; une URL YouTube marche aussi
python -m decoupage data/CPJ2026-day2.mp4 --force themes   # refaire les thèmes en gardant la transcription
python -m decoupage data/CPJ2026-day2.mp4 --sans-video     # sans la copie de la vidéo avec chapitres (disque)
```

Compte plusieurs heures de calcul sur CPU pour une vidéo de 2 à 3 h avec Whisper `medium`. `WHISPER_MODEL = "small"` va environ 2 à 3 fois plus vite, mais est moins fiable.

### Vidéos YouTube et playlists

Une URL dans `INPUT` est téléchargée avec `yt-dlp` dans le dossier **`data/`** (réglage `DOWNLOAD_DIR`), en 1080p au maximum (sinon le format inférieur le plus proche), avec des fichiers nommés d'après leur titre :

| Cas | Fichier téléchargé | Résultats |
| --- | --- | --- |
| Vidéo seule | `data/<titre>.mp4` | `outputs/<titre>/` |
| Playlist | `data/<titre de la playlist>/<NN> - <titre>.mp4` | `outputs/<playlist>/<NN-titre>/` (un dossier complet par vidéo) |

- Une URL `watch?v=…&list=…` ne télécharge que la vidéo. Pour toute la playlist, mets `PLAYLIST = True`. Une URL `/playlist?list=…` est toujours traitée comme une playlist.
- `PLAYLIST_ITEMS = "1-3"` limite aux premiers éléments.
- `INPUT = "data/<titre de la playlist>"` (un dossier) retraite une playlist déjà téléchargée sans la retélécharger.
- Une vidéo en échec (privée, supprimée, erreur de calcul) n'arrête pas les suivantes : elle est signalée dans le résumé final.
- `TRANSCRIPT_FILE` (sous-titre `.vtt`) ne s'applique qu'à une seule vidéo.

Pour **seulement télécharger**, sans transcrire :

```bash
python Scripts/ytbeDwnlder.py "<url>"                     # vidéo ou playlist → data/
python Scripts/ytbeDwnlder.py "<url>" --items 1-5         # certains éléments d'une playlist
python Scripts/ytbeDwnlder.py "<watch?v=…&list=…>" --playlist
python Scripts/ytbeDwnlder.py "<url>" --audio -o ~/Musique # mp3 seul, autre dossier
```

## Fichiers produits (pipeline 1)

| Fichier                           | Contenu                                                                         |
| --------------------------------- | ------------------------------------------------------------------------------- |
| `transcript.json`               | Transcription horodatée (segments et mots)                                     |
| `sections.json`                 | Sections : bornes, thème, titre court, description, paramètres utilisés      |
| `plan_thematique.txt`           | Plan lisible : `I. Thème : … / Section : [début - fin] / Description : …` |
| `transcription_structuree.md`   | Plan, puis texte complet de chaque section avec repères de temps               |
| `chapitres_youtube.txt`         | Chapitres à coller dans la description YouTube                                 |
| `chapitres.ffmetadata`          | Chapitres au format ffmpeg                                                      |
| `<nom>_chapitres.mp4`           | Vidéo complète avec chapitres intégrés (sans ré-encodage)                  |
| `sections_video/NN_<titre>.mp4` | Un fichier vidéo par section, seulement si `CUT_SECTIONS=True` (le montage n'en a pas besoin : il coupe dans la source) |
| `audio.wav`                     | Audio mono 16 kHz extrait (cache)                                               |

## Pipeline 2 : montage

Chaque chapitre produit par le pipeline 1 devient une vidéo prête à publier :

```text
extrait fort de l'orateur (6-15 s)  →  intro de marque (4 s)  →  enseignement habillé  →  ending (20 s)
```

| Partie | Contenu |
| --- | --- |
| **Extrait** | la phrase la plus forte de l'orateur (choisie par le LLM, relue dans `textes.yaml`), sous-titrée en grand : le spectateur entend le sujet dès la première seconde |
| **Intro de marque** (gabarit `studio/gabarits/opening_court/`) | rayons dorés, éclat, logo, « série · partie », titre, montée au blanc ; 4 s du chant « Dans les profondeurs ». L'ancien opening animé de 10 s (`opening_lumiere_doree`) reste disponible : `ouverture: "opening"` |
| **Enseignement** (ffmpeg) | coupé directement dans la vidéo source, **début et fin calés sur des phrases complètes** (louanges et salutations retirées), mis en 1920×1080 ; repart du blanc ; sous-titres précis (heure de chaque mot) ; bandeau titre / orateur / série pendant 7 s ; logo en filigrane ; voix à -14 LUFS |
| **Ending** (gabarit `studio/gabarits/ending/`, 20 s) | plan de l'orateur ralenti qui devient flou ; « Partage cet enseignement » ; « Abonne-toi » (clic animé) ; puis « À suivre · Partie N » + titre de la partie suivante sur la moitié gauche, la moitié droite restant libre pour l'**écran de fin YouTube** ; crédits ; chant « Merci Jésus » |

### Utilisation

Ouvre [`montage_video.ipynb`](montage_video.ipynb), règle la cellule **Configuration** (`VIDEO_DIR`, `SECTIONS`, `EVENEMENT`, `ORATEUR`), puis exécute les étapes une par une :

| Étape | Ce qu'elle fait | À relire ou modifier |
| --- | --- | --- |
| 3. Séries | regroupe les parties d'un même thème, y compris d'un day à l'autre | `data/series.yaml` |
| 3 bis. Transcription | Whisper au mot près (± 45 s autour du chapitre) | — |
| 4. Textes | agents locaux Ollama (`ministral-3:14b`) : le **Rédacteur** écrit titre, titre YouTube, texte de miniature, description et choisit une référence biblique citée par l'orateur (texte exact pris dans la Segond 1910 locale) ; le **Monteur** choisit le début réel, l'extrait d'ouverture et les chapitres YouTube. Repli pour leurs échecs : **Claude** sans fenêtre (`claude -p`, abonnement Claude Code) sur le dossier du chapitre | — |
| 5. Relecture | relit le fichier corrigé et signale les textes trop longs | **`outputs/<vidéo>/montage/textes.yaml`** (versets à vérifier !) |
| 6. Médias | extraits de chants, logo, plan de l'orateur pour l'ending | `NN/plan_orateur.jpg` → `plan_orateur:` dans `textes.yaml` si besoin |
| 7. Aperçus | planches d'images de l'opening et de l'ending, sans rendu | `NN/apercu_opening.jpg`, `NN/apercu_ending.jpg` |
| 8. Sous-titres | sous-titres de l'enseignement calé, français seul pour une prédication interprétée | `NN/sous_titres.srt` |
| 9. Opening et ending | rendu HyperFrames (≈ 1 à 2 min chacun) | — |
| 10. Assemblage | film final en un seul passage ffmpeg | — |
| 11. Exports | miniature, texte YouTube, manifest | — |
| 12. Contrôle | durée, 1080p, volume de l'enseignement (-14 LUFS), images noires ou figées aux raccords, textes trop longs, versets comparés à la Segond 1910, chapitres où un agent a échoué | **`rapport.md`** |

Chaque étape est **sautée si son résultat est à jour**. Les fichiers que tu modifies ne sont jamais écrasés. Pour refaire une étape : `FORCE={"textes"}`, `{"medias"}`, `{"sous_titres"}`, `{"animation"}` ou `{"assemblage"}`.

### Tout automatique, puis relecture à la publication

```bash
python -m montage outputs/cpj2026-day2 --tout --jobs 2 --jour "Day 2" --orateur "Théodore Andoseh"
                                                                # la nuit : de series à controle, sans arrêt
python -m montage outputs/cpj2026-day2 --etapes synchroniser,publication   # envoi YouTube en privé
```

- **`--evenement`, `--jour`, `--orateur`** : recopiés dans le bloc `video:` de `textes.yaml` quand il est créé (surtitre, bandeau, crédits, tags) ; ensuite, c'est `textes.yaml` qui fait foi.
- **`--tout`** enchaîne toutes les étapes sans pause de relecture et envoie une notification de bureau à la fin (ou en cas d'échec). Le rapport `outputs/<vidéo>/montage/rapport.md` liste ce qu'il faut regarder en priorité. Pendant le montage, la transcription et les thèmes, le PC ne se met pas en veille, même écran rabattu (verrou `systemd-inhibit`, levé à la fin).
- **Repli Claude** ([`montage/redaction_claude.py`](montage/redaction_claude.py), `REDACTION="local_puis_claude"`, par défaut) : pour les chapitres où les agents locaux échouent, `claude -p` (modèle `sonnet`, ni outils, ni CLAUDE.md, ni MCP) reçoit les dossiers par lots de 5 chapitres et répond en YAML ; le code valide avec les règles des agents, renvoie une fois les erreurs, écrit `NN/textes_proposes.yaml` puis les fusionne dans `textes.yaml`. Coût mesuré : ~14k tokens et ~1 min par chapitre, compris dans l'abonnement. `--redaction claude` pour passer Claude en premier, `--redaction local` pour s'en passer.
- **Agents locaux** ([`agents/`](agents/)) : chaque rôle a des consignes fixes, une réponse JSON imposée et une validation par le code (3 essais en renvoyant l'erreur au modèle, puis modèle de repli ; un modèle absent d'Ollama est sauté). Modèles dans [`agents/modeles.yaml`](agents/modeles.yaml) : `ministral-3:14b`, le même que le pipeline 1 (qwen2.5 7B, qwen3:14b et gemma4:12b essayés : voir le commentaire du fichier). Banc d'essai : `python Scripts/banc_agents.py outputs/<vidéo> --sections 3,7,13 --modeles a,b` (comparaison avec des textes déjà publiés). Un chapitre en échec garde un brouillon simple, marqué `a_reprendre` dans `textes.yaml` ; reprise dans Claude Code : `/rediger <vidéo> <NN>`.
- **Mots douteux et relecture des miniatures** ([`agents/lexique.py`](agents/lexique.py), [`montage/relecture.py`](montage/relecture.py)) : chaque mot des titres, de la miniature et de l'accroche doit exister dans le dictionnaire français (Hunspell, lu par `spylls`), la Bible Segond 1910 ou le glossaire de la chaîne [`data/glossaire.yaml`](data/glossaire.yaml) (noms propres, sigles, fautes connues de la reconnaissance vocale comme « Félochip » → « fellowship ») ; sinon l'agent doit reformuler. Après les exports, l'étape `relecture` montre chaque miniature au modèle local (ministral-3:14b lit les images, ≈ 2 min par miniature) : texte coupé, mot douteux, sens peu clair. Avec `RELECTURE="corriger"` (défaut), un texte refusé est réécrit par le Rédacteur (Claude en repli), la miniature refaite et relue ; `"signaler"` le note seulement dans `rapport.md`. Les textes propres à la vidéo source (bandeau de la retransmission) ne sont pas jugés. Résultats dans `montage/relecture.json`.
- **Corrections à la main** (fiche vidéo de l'interface, bouton « Corriger » de chaque chapitre, [`interface/serveur/corrections.py`](interface/serveur/corrections.py)) : problèmes détectés (rapport, relecture), textes du chapitre modifiables avec les mots douteux surlignés (« c'est juste » ajoute un nom propre au glossaire), lignes de sous-titres douteuses modifiables. L'enregistrement écrit `textes.yaml` et `NN/sous_titres.srt` sans toucher au reste, puis un bouton refait seulement la miniature, le film ou le texte YouTube de ce chapitre (le rapport des autres chapitres est gardé). Un texte de miniature corrigé à la main n'est jamais réécrit par la relecture.
- **Encodage** : par défaut l'encodeur H.264 matériel de l'iGPU AMD (`vaapi`, qp 24 : ≈ 2 fois plus rapide que x264 `medium`, sans différence visible sur une source 360p agrandie ; x264 si `/dev/dri/renderD128` manque) ; `--jobs 2` assemble deux chapitres à la fois ; `--encodeur x264 --crf 20 --preset medium --tune film` pour l'encodage logiciel.
- **Son** : la voix passe par un filtre passe-haut, un compresseur doux, un gain calé par deux mesures EBU R128 et un limiteur (-2 dBFS) : -14 LUFS à ±0,5 près, même avec les cris et les chocs de micro d'une prédication en direct.
- **Publication** ([`montage/publication.py`](montage/publication.py), YouTube Data API v3) : envoi en **privé**, avec date de sortie si `publication.planifier: true`, sans date sinon (la vidéo reste privée jusqu'à ce que tu la publies ou la planifies dans Studio) (`publication:` dans `data/montage_chaine.yaml`), miniature, sous-titres, playlist de la série (créée si besoin), lien `youtube_lien` noté dans `textes.yaml`, ligne « À suivre » de la partie précédente complétée **sans toucher au reste de sa description en ligne**. Environ 4 vidéos par jour (quota gratuit) : relance quotidienne par `cron`, reprise automatique. Tu relis et valides dans YouTube Studio avant la date de sortie ; `synchroniser` reprend ensuite tes titres corrigés dans `textes.yaml`. Prérequis une fois : projet Google Cloud avec l'API YouTube Data v3, identifiant OAuth « application de bureau » dans `~/.config/socialMediaContents/client_secret.json`, `pip install google-api-python-client google-auth-oauthlib`.

### Les fichiers à modifier

| Fichier | Contenu |
| --- | --- |
| `data/montage_chaine.yaml` | commun à toutes les vidéos : nom du compte, réseaux, logo, couleur, gabarits, **catalogue des chants** (fichier + seconde de départ), volumes, bandeau, filigrane, sous-titres (taille, hauteur, langues) |
| `data/series.yaml` | thèmes récurrents : une série = une liste ordonnée d'épisodes (`video`, `section`) ; l'ordre donne le numéro de partie et l'épisode « À suivre » |
| `outputs/<vidéo>/montage/textes.yaml` | un bloc par chapitre : `publier`, `titre`, `coupe_debut`, `coupe_fin`, `extrait`, `extrait_texte`, `youtube_titre`, `miniature_texte`, `chapitres_youtube`, `verset`, `verset_ref`, `surtitre`, `bandeau`, `chant_opening`, `chant_ending`, `plan_orateur`, `youtube_description` (horaires en `MM:SS`) |
| `outputs/<vidéo>/montage/NN/sous_titres.srt` | sous-titres du chapitre, corrigeables |

### Thèmes qui reviennent

Un thème peut revenir plus loin dans la même vidéo (champ `part_of` du pipeline 1) ou dans une vidéo ultérieure (day suivant). Le registre `data/series.yaml` en fait une **série** à numérotation continue : au day 2, une reprise des « Saisons spirituelles » devient la partie 7 si le day 1 en comptait 6. Le rattachement entre vidéos se fait par ressemblance des titres (`SIMILARITE_SERIE`, 0,72 par défaut) ; corrige le registre à la main si besoin. Une vidéo déjà inscrite n'est plus recalculée.

L'ending annonce la **partie suivante du thème**, même si elle est plus loin dans la journée ou dans une autre vidéo ; s'il n'y en a pas, il affiche « Merci de nous avoir suivis · Que Dieu te bénisse ».

### Résultats

Dans `outputs/<vidéo>/montage/` :
- `NN_<titre>.mp4` : la vidéo montée, 1920×1080, 30 i/s ;
- `NN_miniature.jpg` : la miniature YouTube 1280×720 (gros plan de l'orateur, 2-3 mots, badge « Partie N ») ;
- `NN_youtube.txt` : titre, description, série, **chapitres horodatés**, verset, crédits, hashtags ;
- `NN_sous_titres_youtube.srt` : sous-titres du film complet, à téléverser dans YouTube Studio ;
- `textes.yaml`, `manifest.json` et un dossier `NN/` par chapitre (médias, sous-titres, projets HyperFrames, aperçus).

### Outils (tous gratuits)

| Besoin | Outil |
| --- | --- |
| Opening et ending animés | [HyperFrames][hyperframes] (Apache 2.0) : une page HTML/CSS/GSAP rendue en MP4 par Chrome et ffmpeg ; prérequis **Node 22+** et **Google Chrome** |
| Corps, assemblage, volume | ffmpeg (libass, acompressor, alimiter, ebur128, xfade, minterpolate) ; x264 ou VAAPI (iGPU AMD) |
| Bandeau, filigrane, miniature | Pillow ; police Montserrat (fontTools en tire les graisses fixes) |
| Textes | agents locaux Ollama (`ministral-3:14b`, `agents/modeles.yaml`) ; repli : Claude Code sans fenêtre (`claude -p`, abonnement) |
| Versets | Louis Segond 1910 (domaine public) en local, `data/bible/lsg1910.json` (téléchargée au premier usage) |
| Publication | YouTube Data API v3 (gratuite, ≈ 4 envois par jour) |
| Sous-titres | faster-whisper `small`, horodatage au mot |
| Plan de l'orateur | numpy : cadrage le plus fréquent de la vidéo, plan sans coupure |

Le plan d'origine, avec l'analyse de l'exemple Clipchamp, est dans [`docs/plan_montage.md`](docs/plan_montage.md).

## Interface

```bash
python -m interface            # ce PC et le Wi-Fi (téléphone), avec un code d'accès
python -m interface --local    # ce PC seulement
```

Ouvre ensuite http://localhost:8765. Depuis le téléphone, sur le même Wi-Fi : l'adresse et le code affichés au lancement (le code est gardé dans `~/.config/socialMediaContents/interface.json`).

| Écran | Rôle |
| --- | --- |
| Tableau de bord | vidéos traitées, heures, chapitres, films, publications, tokens Claude ; état de chaque vidéo ; mémoire, disque, modèle chargé |
| Nouveau | assistant en 4 étapes : source (fichier de `data/`, envoi depuis le téléphone, lien YouTube — vidéos d'une playlist à cocher —, vidéo déjà traitée), sorties voulues (transcription seule, chapitres et thèmes, vidéo avec chapitres, un fichier par chapitre, textes YouTube, sous-titres, films, publication), options expliquées, résumé (temps, disque, mémoire estimés) |
| Suivi | barre globale, étapes, sous-étape en cours (« chapitre 6/12 · Monteur · essai 2 »), modèles en mémoire, repli Claude, mémoire et swap, journal filtrable, arrêt |
| Fiche vidéo | chapitres avec miniature, lecture du film, textes, alertes du contrôle, liens YouTube, fichiers |
| Publication | mode d'envoi, quota, films en attente, envoi en un clic |
| Modules | ce qui existe et les chantiers à venir (Shorts 9:16, Analyste, Correcteur, contrôle visuel, compilations, Instagram/TikTok, statistiques) |
| Réglages | modèles installés, agents, chaîne, séries |

- **Un calcul lourd à la fois** : les traitements attendent leur tour, y compris derrière un calcul lancé en ligne de commande. Ils tournent dans leur propre groupe de processus : fermer l'interface ne les arrête pas.
- **Avancement** : les deux pipelines écrivent `outputs/<vidéo>/progression.jsonl` (module [`decoupage/progression.py`](decoupage/progression.py)), qu'ils soient lancés depuis l'interface ou en ligne de commande.
- **Options** : celles de l'interface passent aux pipelines par `--reglage CLE=VALEUR` (`decoupage/config.py`, `montage/config.py`) et `--chaine a.b=VALEUR` (`data/montage_chaine.yaml`), pour ce traitement seulement.
- **Démarrage automatique** : service utilisateur `~/.config/systemd/user/socialmedia-studio.service` (lancé au démarrage du PC, même avant connexion : `loginctl enable-linger`). `systemctl --user restart socialmedia-studio` après une modification du serveur ; les traitements en cours continuent (`KillMode=process`).
- **Depuis le GSM, partout** : Tailscale (gratuit) sur le PC (`curl -fsSL https://tailscale.com/install.sh | sh`, `sudo tailscale up`) et sur le GSM, même compte. `sudo tailscale serve --bg 8765` donne une adresse https : l'interface s'installe alors sur l'écran d'accueil et affiche « PC hors ligne » quand le PC est éteint. La pastille « PC en ligne » de la barre du haut indique si le PC répond.
- **Archives (disque SAVE)** : `python -m montage.archive outputs/<vidéo> [--source]` déplace films, rendus, audio (et la vidéo source) vers `SAVE/socialMediaContents/<vidéo>/` (README sur place) ; `--restaurer` les ramène ; `--monter` remonte SAVE s'il a été démonté au redémarrage. Les fichiers légers restent sur le PC ; `outputs/<vidéo>/archive.json` liste ce qui est parti. Boutons « Archiver / Restaurer » dans la fiche vidéo. Réglages : bloc `archive` de `data/montage_chaine.yaml`.
- **Apprentissage de tes corrections** : `python -m montage.apprentissage [--regles]` relit les vidéos publiées sur la chaîne et les apparie aux propositions des IA (`montage/propositions_ia.json`, instantané pris à la rédaction) → `data/style/corpus.json`. Les vidéos publiées les plus proches servent d'exemples au Rédacteur local et à Claude ; `--regles` fait résumer tes corrections par Claude dans `data/style/regles.md` (modifiable, ajouté aux consignes). Carte « Apprentissage » de l'écran Réglages.
- **Titres de série** : « Saisons spirituelles part 3 : … » est ajouté par le code devant le titre YouTube des chapitres de série (`chaine.prefixe_serie` de `data/montage_chaine.yaml`, "" pour désactiver) ; le site de l'assemblée (`chaine.site`) termine chaque description.
- **Construire l'interface** après une modification de `interface/web/src` : `cd interface/web && npm install && npm run build` (Node 18+). Le serveur Python (FastAPI) sert `interface/web/dist`. Installation : `pip install fastapi "uvicorn[standard]" python-multipart`.

---

## Structure du dépôt

```text
.
├── decoupage_thematique.ipynb   # pipeline 1 : configuration + un appel par étape
├── montage_video.ipynb          # pipeline 2 : configuration + un appel par étape
├── interface/                   # interface graphique : serveur FastAPI (serveur/) + React/Tailwind (web/)
├── decoupage/                   # pipeline 1 : le code, un module par composant
│   ├── config.py                #   réglages (classe Config)
│   ├── utils.py                 #   fonctions générales (temps, noms de fichiers, ffmpeg...)
│   ├── environment.py           #   paquets, ffmpeg, GPU/CPU, dossiers de travail
│   ├── download.py              #   téléchargement yt-dlp (vidéo et playlist)
│   ├── source.py                #   fichier / dossier / URL → liste de vidéos à traiter
│   ├── project.py               #   une vidéo = un Project ; traitement par lot tolérant aux échecs
│   ├── transcription.py         #   faster-whisper, import .vtt/.srt
│   ├── boundaries.py            #   blocs, similarité, creux, frontières, calage sur les pauses
│   ├── llm.py                   #   moteurs de rédaction (transformers, Ollama/OpenAI, Anthropic)
│   ├── themes.py                #   thèmes, titres, descriptions, fusion des suites, plan
│   ├── exports.py               #   texte structuré, résumé des résultats
│   └── video.py                 #   chapitres, découpe par section, vidéo avec chapitres
├── montage/                     # pipeline 2 : le code, un module par composant
│   ├── config.py                #   réglages (classe MontageConfig)
│   ├── series.py                #   registre des thèmes récurrents (data/series.yaml)
│   ├── textes.py                #   brouillon LLM, textes.yaml, références bibliques citées
│   ├── medias.py                #   chants, logo, plan de l'orateur ralenti
│   ├── sous_titres.py           #   Whisper au mot, .srt, .ass, filtre de langue, polices fixes
│   ├── graphismes.py            #   bandeau, filigrane, miniature (Pillow)
│   ├── animation.py             #   gabarits HyperFrames : variables, aperçus, rendu
│   ├── assemblage.py            #   film final en un passage ffmpeg (VAAPI ou x264, voix à -14 LUFS)
│   ├── redaction_claude.py      #   repli des textes par `claude -p` (abonnement), validés par le code
│   ├── bible.py                 #   texte exact des versets (Segond 1910 locale), vérification
│   ├── relecture.py             #   relecture des miniatures par le modèle local (vision), texte refusé réécrit
│   ├── controle.py              #   contrôle technique des films, rapport.md
│   ├── publication.py           #   envoi YouTube en privé planifié, synchronisation avec Studio
│   └── pipeline.py              #   les étapes appelées par le notebook et par python -m montage
├── agents/                      # agents locaux (Ollama) à rôle fixe : base.py, roles.py, modeles.yaml, lexique.py
├── studio/                      # projet HyperFrames : gabarits opening_lumiere_doree, opening_lumiere, ending
├── Scripts/ytbeDwnlder.py       # télécharger une vidéo ou une playlist en ligne de commande
├── Scripts/banc_agents.py       # banc d'essai des modèles locaux sur des chapitres déjà publiés
├── CLAUDE.md                    # repères pour Claude Code (+ skill .claude/skills/rediger)
├── tests/                       # tests des fonctions pures (pytest)
├── docs/fondements_mathematiques.md   # les mathématiques derrière chaque brique, et comment ajuster
├── docs/plan_montage.md         # plan détaillé du pipeline 2
├── Modelfile                    # ancien modèle Ollama qwen2.5-7b-12k (plus utilisé)
├── data/                        # vidéos téléchargées ou sources (non versionnées)
│   ├── openings/  endings/      #   chants d'ouverture et de clôture (seul le son est utilisé)
│   ├── exemple/                 #   ancien montage Clipchamp, comme référence
│   ├── montage_chaine.yaml      #   réglages communs du montage (chaîne, chants, son, sous-titres)
│   └── series.yaml              #   registre des thèmes récurrents entre vidéos
└── outputs/                     # résultats des traitements, un dossier par vidéo (non versionné)
    └── jour-3-croisade-de-priere-et-de-jeune-2026/   # exemple versionné : Croisade de prière 2026, jour 3 (10 chapitres)
```

Pour lancer les tests : `python -m pytest tests`. Pour comprendre les formules derrière les réglages (fenêtre de comparaison, seuil de similarité, température du LLM, CRF vidéo…), voir [`docs/fondements_mathematiques.md`](docs/fondements_mathematiques.md).

Le dossier `outputs/` (transcriptions, chapitres, textes, films, rapports) n'est **pas versionné** : ce sont des résultats que les pipelines recréent. Seul l'exemple `jour-3-croisade-de-priere-et-de-jeune-2026` l'est, sans films ni audio : transcription, chapitres, `montage/textes.yaml`, `rapport.md`, textes YouTube, sous-titres et miniatures. Les vidéos et l'audio (`*.mp4`, `*.wav`, etc.) et les données brutes de `data/` sont aussi exclus par le [`.gitignore`](.gitignore), sauf les réglages (`data/montage_chaine.yaml`, `data/series.yaml`, `data/glossaire.yaml`, `data/style/`).

## Feuille de route

- [X] **Phase 1 : chapitres fiables.** Un titre propre à chaque chapitre, des titres courts (≤ 50 caractères), une détection stricte des suites avec garde-fou par similarité, Whisper `medium` et l'horodatage au mot.
- [X] **Montage automatique (pipeline 2).** Opening « lumière dorée » et ending (HyperFrames), textes par LLM relus dans `textes.yaml`, séries entre vidéos, sous-titres au mot, bandeau, filigrane, assemblage ffmpeg, miniature et texte YouTube. À venir : d'autres gabarits d'opening (`impact`, `documentaire`), un catalogue de chants plus large avec rotation, la vérification automatique des versets.
- [ ] **Phase 2 : extraits pour les réseaux.** Détection de passages forts de 30 à 90 s, page de relecture humaine, rendu vertical 9:16 avec sous-titres animés mot à mot.
- [ ] **Phase 3 : industrialisation.** ~~Sortir le code du notebook en modules Python~~ (fait : dossier `decoupage/`, playlists prises en charge). En cours : chaîne complète sans arrêt (`--tout`), agents locaux à rôle fixe, contrôle technique et rapport, publication YouTube en privé planifié. Fait : textes par agents locaux (ministral-3:14b, un seul modèle pour les deux pipelines), Claude sans fenêtre en repli ; mots douteux refusés (dictionnaire + glossaire) et miniatures relues par le modèle local. Reste : agent Analyste (pipeline 1) et Correcteur (fautes de transcription).
- [ ] **Phase 4 : diffusion élargie.** Compilations, statistiques, Instagram et TikTok.

## Limites connues

- Les frontières sont détectées automatiquement : **relis le plan** avant de publier.
- Un LLM de 7B peut mal reformuler une idée ou rater une fusion. Pour de meilleurs résultats, utilise un modèle plus gros.
- La qualité dépend de la source : bruit, accents, mélange de langues. Les vidéos en 360p limitent la qualité des futurs extraits verticaux.

## Cadre légal

Enregistrer et republier un enseignement ou une réunion demande l'accord des personnes concernées. Respecte aussi les conditions des plateformes et le droit d'auteur, notamment pour la musique de fond. Les chants utilisés en opening et en ending (CMCI Music, ZMA…) peuvent être détectés par Content ID sur YouTube : demande l'accord de leurs ayants droit.

[faster-whisper]: https://github.com/SYSTRAN/faster-whisper
[hyperframes]: https://github.com/heygen-com/hyperframes
[remotion]: https://www.remotion.dev
