# Plan : 2e pipeline « montage » (opening animé, habillage, ending)

> Plan validé le 12/11/2026. Il sert de référence pour construire le pipeline 2 ; l'avancement est suivi dans la [feuille de route du README](../README.md#feuille-de-route).

## Contexte

Le pipeline 1 ([decoupage/](../decoupage/)) découpe déjà une longue vidéo en chapitres de 5 à 20 min. Pour chaque vidéo, il produit dans `outputs/<video>/` :
- `sections.json` : thème, titre court, description ;
- `transcript.json` : texte avec l'heure de chaque mot ;
- `sections_video/NN_titre.mp4` : un fichier par chapitre.

Exemples disponibles : `cpj2026-day1` et `v-18dl8rj9s`. Les dossiers `…bob-50` viennent du projet syllabus et ne sont pas concernés.

L'objectif est de **monter automatiquement** chaque chapitre en vidéo prête à publier, centrée sur la foi en Jésus-Christ, Seigneur et Sauveur :

**opening animé de 8 s** (extrait d'un chant choisi selon le ton + animation forte) → **enseignement habillé** (sous-titres, bandeau titre/orateur, logo) → **ending de 10 s**.

Choix validés :
- opening 8 s, ending 10 s ;
- catalogue musical annoté une fois, puis choix automatique ;
- sous-titres + bandeau + logo ;
- source des images à décider plus tard (le système doit pouvoir en changer facilement).

### Ce que montre l'exemple Clipchamp

Fichier : `data/exemple/Les fondations d'une grande œuvre…ZTF 1.mp4`, 13 min, 1080p. Images de début et de fin analysées.

- **Ce qui marche** (le corps du film) :
  - photos d'archives au ton chaud et sépia, avec vignettage ;
  - zooms lents et fondus enchaînés ;
  - cartes du Cameroun en surimpression ;
  - ambiance documentaire forte.
- **Ce qui affaiblit l'intro** (les 12 premières secondes) :
  - modèle générique en dessin plat (montagnes, ville violette) **sans rapport avec la foi ni avec le sujet** ;
  - texte orange sur violet et bleu sur jaune : **peu lisible**, police petite ;
  - **les crédits arrivent en premier** (« Presented by CMFI Belgium », « Credit RTVC France ») et prennent la place de l'accroche ;
  - pas de verset, pas de promesse claire de ce qu'on va recevoir.
- **Leçons appliquées** :
  - accroche dans les 2 premières secondes ;
  - texte gros et très contrasté, apparition mot par mot ;
  - visuels liés au thème (lumière, croix, Parole, foule en louange, plans de l'orateur) ;
  - crédits déplacés dans l'ending ;
  - on garde la patine documentaire pour les sujets de témoignage ou d'histoire.

À noter : un fichier de même nom et de même taille se trouve aussi dans `data/endings/`. Il servira d'extrait de **voix** (citation de ZTF) si tu le gardes là.

### HyperFrames et « Rhinocean » (= Remotion)

Aucun de ces deux outils ne **génère** d'images. Ce sont des moteurs d'**animation et de rendu vidéo pilotés par du code**. C'est exactement ce qui manquait à l'intro Clipchamp : titres animés, rayons de lumière, particules, transitions « flash blanc », révélation du verset, et tout cela peut être adapté automatiquement à chaque thème.

- **HyperFrames** (HeyGen, **Apache 2.0, gratuit sans condition**) : **retenu**.
  - Une vidéo = une page HTML/CSS/JS (GSAP, Lottie, Three.js), rendue en MP4 par Chrome sans fenêtre et ffmpeg.
  - Les balises `<audio>` et `<video>` se placent sur une ligne de temps.
  - Environ 450 blocs prêts à l'emploi (transitions, titres, sous-titres, mouvements de caméra, 3D).
  - Pensé pour être écrit par un agent IA comme moi.
  - Prérequis : Node 22+ (tu as la v24), ffmpeg 8 et Chrome, tous présents.
  - Commandes : `npx hyperframes init`, `npx hyperframes preview`, `npx hyperframes render`, `npx hyperframes add flash-through-white`.
- **Remotion** (React) : solution de **repli**.
  - Plus mûr, mais sa licence n'est gratuite que pour les particuliers et les vraies associations sans but lucratif, avec conditions (une preuve peut être demandée).
  - En React, donc plus lourd à écrire que du HTML simple.

Le **corps** de l'enseignement (10 min et plus) reste rendu par ffmpeg. Le faire passer par Chrome image par image serait beaucoup trop lent sur CPU. HyperFrames ne sert qu'à l'opening et à l'ending.

### Un ou deux pipelines ? → **Un 2e pipeline séparé, sans doublon**

Les deux pipelines communiquent **uniquement par les fichiers** de `outputs/<video>/`. Le pipeline 2 **importe** les outils communs du pipeline 1 (`run`, `slugify`, `load_json`, `save_json` de [decoupage/utils.py](../decoupage/utils.py), les moteurs LLM de [decoupage/llm.py](../decoupage/llm.py), `video_bounds` de [decoupage/video.py](../decoupage/video.py)) au lieu de les recopier.

Pourquoi séparer :
- **technologies différentes** : Node, Chrome et HyperFrames d'un côté, Whisper et bge-m3 de l'autre ;
- **rythmes différents** : le découpage tourne une fois et prend des heures ; le montage se relance souvent pour ajuster le style ;
- **mémoire** : on ne charge jamais Whisper, bge-m3 et Chrome en même temps (risque de manque de RAM, déjà rencontré) ;
- **lisibilité** : le notebook 1 reste court.

### Noms des deux pipelines (demandé : adapter les noms)

| | Pipeline 1 : découpage | Pipeline 2 : montage |
| --- | --- | --- |
| Paquet Python | `pipeline/` → **`decoupage/`** (renommé avec `git mv`, historique conservé) | **`montage/`** (nouveau) |
| Notebook | `decoupage_thematique.ipynb` (nom inchangé, seuls les imports changent) | **`montage_video.ipynb`** (nouveau) |
| Ligne de commande | (inchangée) | `python -m montage outputs/<video>` |
| Résultats | `outputs/<video>/` | `outputs/<video>/montage/` |

Ce que le renommage `pipeline` → `decoupage` oblige à mettre à jour :
- les imports `from pipeline…` → `from decoupage…` dans :
  - [Scripts/ytbeDwnlder.py](../Scripts/ytbeDwnlder.py) (ligne 21) ;
  - [tests/test_pure_functions.py](../tests/test_pure_functions.py) et le commentaire de [tests/conftest.py](../tests/conftest.py) ;
  - le notebook (imports, tableau des modules, cellule de vérification Colab) ;
- les mentions de `pipeline/` dans le README.

Le réglage `DRIVE_SUBDIR="meeting_pipeline"` (dossier sur Google Drive) reste tel quel, pour ne pas perdre les résultats déjà présents sur Colab.

**Notebook** : tu l'as ouvert dans VS Code, et il contient des changements pas encore enregistrés dans git. Avant de modifier ses imports, je te demanderai de l'enregistrer puis de le fermer. Je relirai le fichier après modification pour vérifier que VS Code ne l'a pas écrasé.

---

## Boîte à outils gratuite

| Besoin | Retenu | Alternatives gratuites |
| --- | --- | --- |
| Opening et ending animés | **HyperFrames** (blocs GSAP, Lottie, Three.js) | Remotion ; Pillow + ffmpeg (zoompan, xfade) en secours sans Node |
| Corps, assemblage, volume sonore | **ffmpeg** (libass, loudnorm, xfade : présents) | MoviePy |
| Bandeau, logo, miniature | **Pillow** (PNG transparents) | Inkscape en ligne de commande, GIMP, Krita |
| Polices | **Google Fonts, licence OFL** : Montserrat ExtraBold, Bebas Neue, Cinzel (versets) | DejaVu, Comfortaa (installées) |
| Sous-titres | `transcript.json` → fichier `.ass` | WhisperX |
| Ambiance, accroche, verset | **Ollama qwen2.5-7b** (déjà en place) | modèle Ollama plus gros |
| Repérer les bons passages des chants | ffmpeg ebur128 + écoute des aperçus | librosa, Audacity |
| Choix des meilleures images d'une vidéo | **OpenCV** (netteté, visages) | PySceneDetect |
| Images de l'intro (à décider plus tard) | voir « Sources de visuels » ci-dessous | Pexels, Pixabay (API gratuites) ; IA locale stable-diffusion.cpp avec Vulkan pour l'AMD (1 à 3 min par image) |
| Retouche à la main | **Kdenlive** | Shotcut, OpenShot (Clipchamp n'existe pas sous Linux) |
| Publication | YouTube Data API v3 (environ 6 envois par jour) | Meta Business Suite (Instagram), TikTok Studio, Buffer gratuit |

---

## Architecture du pipeline 2

```text
montage/                       # pipeline 2 (Python) : lit outputs/<video>/, écrit outputs/<video>/montage/
  config.py                    #   MontageConfig (même style que decoupage/config.py)
  musique.py                   #   catalogue YAML, choix et rotation des extraits, préparation audio (-14 LUFS)
  plan.py                      #   LLM → plan_montage.json (ambiance, accroche, verset, mots-clés, style) : modifiable à la main
  visuels.py                   #   sources de visuels interchangeables
  sous_titres.py               #   transcript.json → .ass (horizontal ; mot à mot pour le 9:16 plus tard)
  graphismes.py                #   Pillow : bandeau, logo, miniature
  animation.py                 #   remplit un gabarit HyperFrames avec les données de la section, lance le rendu
  assemblage.py                #   ffmpeg : opening + corps habillé + ending, fondus son, manifest (cache)
  __main__.py                  #   python -m montage outputs/cpj2026-day1 --sections 1,3
studio/                        # projet HyperFrames (Node) : gabarits HTML
  package.json
  gabarits/opening_lumiere/    #   adoration, louange : rayons de lumière, particules, verset révélé
  gabarits/opening_impact/     #   combat spirituel, mission : coupes rapides, flash blanc, typographie énergique
  gabarits/opening_documentaire/ # témoignage, histoire : archives sépia, zoom lent (version améliorée de l'exemple)
  gabarits/ending/             #   appel à l'action, crédits, logo, verset
Scripts/catalogue_musique.py   # propose les meilleurs passages de chaque chant (aperçus mp3 + brouillon YAML)
data/catalogue_musique.yaml    # rempli une fois par toi (passages + ambiances)
data/visuels/                  # logo.png, tes images (facultatif)
montage_video.ipynb            # notebook du pipeline 2 : configuration + un appel par étape
decoupage/                     # pipeline 1 (ex-pipeline/), inchangé à part le nom
```

**Structure d'un opening de 8 s** (gabarit HyperFrames) :

| Temps | Ce qui se passe |
| --- | --- |
| 0 à 0,4 s | Impact : flash ou rayon de lumière, la musique démarre au refrain |
| 0,4 à 4 s | Accroche du LLM, mot par mot, sur 3 plans dynamiques (zoom, parallaxe) |
| 4 à 6,5 s | Verset ou titre du chapitre, en police élégante |
| 6,5 à 8 s | Logo, puis transition (flash blanc ou lumière) vers l'orateur |

La musique s'efface en 1,5 s pendant que la voix arrive.

**Sources de visuels** (`VISUAL_SOURCE`, interchangeables, à choisir plus tard) :
- `graphique` : animation pure (lumière, particules, croix en 3D), aucune image nécessaire ;
- `video` : meilleurs plans de la section, choisis par OpenCV ;
- `clip_chant` : images du clip du chant (ZMA2023 et CMFI sont en 1080p, pleines de mouvement) ;
- `dossier` : tes images dans `data/visuels/<ambiance>/` ;
- plus tard : `pexels`, `ia`.

**Données utilisées par chaque gabarit** : `plan_montage.json` (accroche, verset, titre, style, extrait musical, liste des visuels). Pour chaque section, `animation.py` copie le gabarit dans `outputs/<video>/montage/NN/opening/`, y injecte ces données (`data.js`), puis lance `npx hyperframes render` pour produire `opening.mp4`.

**Corps** (ffmpeg) :
- mise à l'échelle 1920×1080 (lanczos) ;
- sous-titres `.ass` ;
- bandeau Pillow (de 2 s à 9 s, avec fondus) et logo en filigrane ;
- voix à -14 LUFS.

**Sorties dans `outputs/<video>/montage/`** :
- `NN_titre.mp4` (x264, CRF 20, 30 i/s, AAC 192k, `+faststart` pour une lecture immédiate en ligne) ;
- `NN_miniature.jpg` ;
- `NN_youtube.txt` (titre, description, hashtags) ;
- `manifest.json`, pour ne refaire que ce qui a changé.

Un objet `Format` (16:9 ou 9:16) prépare la phase 2 : pour Shorts, Reels et TikTok, opening de 1 à 2 s avec l'accroche *par-dessus* la parole.

---

## Ordre de réalisation

0. **Enregistrer le plan et renommer** :
   - README mis à jour :
     - vue d'ensemble « Pipeline 1 : découpage » et « Pipeline 2 : montage » ;
     - nouvelle section « Pipeline 2 : montage » (but, opening, habillage, ending, boîte à outils gratuite, HyperFrames, sources de visuels, droits musicaux) ;
     - structure du dépôt avec `decoupage/`, `montage/`, `studio/` ;
     - feuille de route : nouvelle étape « Montage automatique », en cours ;
   - copie de ce plan dans `docs/plan_montage.md`, pour garder le détail dans le dépôt ;
   - `git mv pipeline decoupage` et mise à jour des imports (voir « Noms ») ;
   - `python -m pytest tests` doit rester au vert.
1. **Test de faisabilité d'HyperFrames** :
   - `npx hyperframes init studio` ;
   - un opening de 8 s, gabarit `lumiere`, rendu en 1920×1080 ;
   - mesure du temps de rendu et de la RAM sur ton PC.

   **Je te montre le résultat avant d'aller plus loin.** Si le rendu est trop lent ou pas assez bon, on passe à Remotion ou au secours Pillow + ffmpeg.
2. `musique.py` et `Scripts/catalogue_musique.py`, puis tu remplis le catalogue (environ 20 min d'écoute).
3. `plan.py` (ambiance, accroche, verset), testé sur `outputs/v-18dl8rj9s`.
4. Les 3 gabarits d'opening et l'ending ; `visuels.py` avec les sources `graphique`, `video` et `clip_chant`.
5. `sous_titres.py`, `graphismes.py`, `assemblage.py`, `__main__.py`, `montage_video.ipynb`.
6. README complété avec l'utilisation réelle (commandes, réglages, prérequis Node et Chrome, fichiers produits) ; `.gitignore` : `studio/node_modules/` et les rendus `outputs/*/montage/**/*.mp4`.
7. Plus tard : sources `pexels` et `ia`, format 9:16 et extraits courts, envoi sur YouTube.

Option pratique : installer le plugin HyperFrames pour Claude Code (`claude plugin marketplace add heygen-com/hyperframes`, puis `claude plugin install hyperframes@hyperframes`). Il me donne la documentation et les blocs officiels pendant l'écriture des gabarits. C'est à toi de le lancer.

## Vérification

- `python -m pytest tests` avec un nouveau `tests/test_montage.py` :
  - choix et rotation des extraits ;
  - découpage des sous-titres et format ASS ;
  - recalage des mots sur le début de la section ;
  - injection des données dans un gabarit ;
  - durées.
- Rendu réel d'**une** section (`v-18dl8rj9s` n° 1, environ 9 min), puis :
  - `ffprobe` : durée = 8 + section + 10 s (à environ 0,1 s près), 1920×1080, son présent ;
  - `ebur128` : environ -14 LUFS, sans saut entre la musique et la voix ;
  - planche d'images de l'opening (1 image par 0,5 s) et images du corps et de l'ending, que je contrôle ;
  - toi : comparaison avec l'exemple Clipchamp.
- RAM : une section à la fois ; Ollama arrêté pendant le rendu Chrome et ffmpeg.

## Points d'attention

- **Droits** : les chants CMCI et ZMA peuvent être réclamés par Content ID sur YouTube. Demande l'accord de CMCI Music. Il faut aussi l'accord des orateurs.
- Sources CPJ 2026 en 640×360 : un original en HD améliorerait nettement le corps de la vidéo.
- Le notebook `decoupage_thematique.ipynb` ne change que pour ses imports (`pipeline` → `decoupage`) : le pipeline 2 a son propre notebook.
