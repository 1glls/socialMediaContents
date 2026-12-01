---
name: rediger
description: Refaire les textes d'un ou plusieurs chapitres (titres, miniature, description, extrait, chapitres YouTube) quand rapport.md les signale ou qu'on veut une autre version. Usage /rediger <video> <NN>[,<NN>...]
---

# Refaire les textes d'un chapitre

Arguments : `<video>` (dossier de `outputs/`, ex. `cpj2026-day2`) et un ou plusieurs numéros de chapitre.

L'étape `textes` fait rédiger chaque chapitre par les agents locaux (ministral-3:14b), puis par Claude sans fenêtre pour
leurs échecs (`montage/redaction_claude.py`, ~14k tokens par chapitre, sans outil). Ne rédige donc pas toi-même :
relance cette voie, avec `--redaction claude` pour obtenir directement la version de Claude.

1. Dans `outputs/<video>/montage/textes.yaml`, vide les champs à refaire de ces chapitres (ou utilise
   `--force textes` pour tout refaire : titres, description, verset, début, extrait, chapitres YouTube).
2. Lance :

   ```bash
   python -m montage outputs/<video> --sections <NN> --etapes textes --force textes --redaction claude
   ```

3. Lis seulement la sortie de la commande et, pour un chapitre en échec, `NN/textes_proposes.yaml`. Ne lis ni
   `transcript.json`, ni `mots.json`, ni le dossier entier sauf si Claude sans fenêtre a échoué.

Si Claude sans fenêtre échoue (limite d'usage...), délègue à **un seul sous-agent** (type `general-purpose`, modèle
`sonnet`) pour tous les chapitres : lire **uniquement** `outputs/<video>/montage/NN/dossier_redaction.md`, écrire
`NN/textes_proposes.yaml` avec les clés `titre`, `youtube_titre`, `miniature_texte`, `accroche`, `mot_fort`,
`verset_ref` (une référence de la liste du dossier, ou ""), `youtube_description`, `debut` (numéro de phrase),
`extrait` ([premier, dernier]), `chapitres` (liste de {n, titre}), sans texte de verset. Puis relance l'étape
`textes` sans `--force` (fusion sans écraser un champ rempli).

Ensuite, refais le rendu des chapitres concernés : `--sections <NN> --depuis medias --force assemblage`.
