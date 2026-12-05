"""Catalogue des options réglables par traitement, avec leur explication. Les valeurs par défaut sont lues dans le
code (decoupage.config.Config, montage.config.MontageConfig) et dans data/montage_chaine.yaml : une seule source.

Cible d'une option :
  ("decoupage", CHAMP)  → python -m decoupage ... --reglage CHAMP=valeur
  ("montage", CHAMP)    → python -m montage ... --reglage CHAMP=valeur
  ("chaine", "a.b")     → python -m montage ... --chaine a.b=valeur   (data/montage_chaine.yaml, pour ce traitement)
"""
import dataclasses
import json
from pathlib import Path

import yaml

O = lambda id, cible, groupe, libelle, aide, type="texte", niveau="courant", choix=None, **k: {
    "id": id, "cible": cible, "groupe": groupe, "libelle": libelle, "aide": aide, "type": type, "niveau": niveau,
    "choix": choix, **k}

GROUPES = {
    "transcription": "Transcription",
    "decoupage": "Découpage en chapitres",
    "themes": "Thèmes et titres",
    "video": "Fichiers vidéo du découpage",
    "textes": "Textes YouTube",
    "sous_titres": "Sous-titres",
    "montage": "Montage",
    "encodage": "Encodage des films",
    "publication": "Publication YouTube",
}

OPTIONS = [
    # --- transcription ------------------------------------------------------------------------------------------
    O("WHISPER_MODEL", ("decoupage", "WHISPER_MODEL"), "transcription", "Modèle Whisper",
      "Modèle de reconnaissance vocale. « auto » prend medium sur ce PC (sans GPU) : fiable, environ 1,4 fois la durée "
      "de la vidéo. « small » va 2 à 3 fois plus vite mais fait plus de fautes ; « large-v3-turbo » n'est utile qu'avec un GPU.",
      "choix", choix=["auto", "small", "medium", "large-v3-turbo"]),
    O("INITIAL_PROMPT", ("decoupage", "INITIAL_PROMPT"), "transcription", "Mots à bien orthographier",
      "Noms propres et termes que Whisper doit reconnaître (orateurs, lieux, sigles). Séparés par des virgules. "
      "Ne sert qu'aux nouvelles transcriptions.", "texte_long"),
    O("LANGUAGE", ("decoupage", "LANGUAGE"), "transcription", "Langue parlée",
      "Code de langue de la vidéo (fr, en...). Fixer la langue évite les erreurs de détection.", niveau="avance"),
    # --- découpage ----------------------------------------------------------------------------------------------
    O("TARGET_SECTION_SEC", ("decoupage", "TARGET_SECTION_SEC"), "decoupage", "Durée visée d'un chapitre (s)",
      "Le découpage cherche des chapitres de cette durée autour des changements de sujet. 480 s = 8 min.", "entier",
      min=120, max=1800, pas=30),
    O("MIN_SECTION_SEC", ("decoupage", "MIN_SECTION_SEC"), "decoupage", "Durée minimale (s)",
      "Aucun chapitre plus court (sauf le dernier). Plus haut = moins de chapitres.", "entier", min=60, max=1200, pas=30),
    O("MAX_SECTION_SEC", ("decoupage", "MAX_SECTION_SEC"), "decoupage", "Durée maximale (s)",
      "Un sujet plus long est coupé à la meilleure pause. 1200 s = 20 min.", "entier", min=300, max=3600, pas=60),
    O("TOPIC_STRICTNESS", ("decoupage", "TOPIC_STRICTNESS"), "decoupage", "Sensibilité aux changements de sujet",
      "0 = réglage équilibré. Positif : coupe plus souvent (moindre changement de sujet) ; négatif : seulement aux "
      "ruptures nettes.", "decimal", "avance", min=-1, max=1, pas=0.1),
    O("TOPIC_WINDOW_SEC", ("decoupage", "TOPIC_WINDOW_SEC"), "decoupage", "Fenêtre de comparaison (s)",
      "Durée de texte comparée avant et après chaque frontière possible. Plus grand = découpage plus stable, moins fin.",
      "entier", "avance", min=60, max=600, pas=30),
    # --- thèmes -------------------------------------------------------------------------------------------------
    O("LLM_MODEL", ("decoupage", "LLM_MODEL"), "themes", "Modèle local (Ollama)",
      "Modèle qui écrit le thème, le titre court et la description de chaque chapitre. Le même sert aux textes du "
      "montage (agents/modeles.yaml).", "modele_ollama"),
    O("GLOSSARY", ("decoupage", "GLOSSARY"), "themes", "Orthographe imposée",
      "Termes et noms que le modèle doit écrire exactement ainsi dans les titres et descriptions.", "texte_long"),
    O("MERGE_CONTINUING", ("decoupage", "MERGE_CONTINUING"), "themes", "Fusionner les suites",
      "Deux chapitres consécutifs sur le même sujet précis deviennent « partie 1/2, 2/2 ».", "bool", "avance"),
    O("THEME_SIM_CONTINUE", ("decoupage", "THEME_SIM_CONTINUE"), "themes", "Seuil de ressemblance d'une suite",
      "Au-delà de cette ressemblance (0 à 1) entre deux thèmes consécutifs, c'est une suite même si le modèle dit non. "
      "Plus bas = plus de fusions.", "decimal", "avance", min=0.5, max=1, pas=0.01),
    O("LLM_BACKEND", ("decoupage", "LLM_BACKEND"), "themes", "Moteur de rédaction",
      "« auto » : Ollama s'il tourne, sinon un résumé extractif (sans LLM). « none » force le résumé extractif.",
      "choix", "avance", choix=["auto", "openai", "none"]),
    # --- fichiers vidéo du découpage ------------------------------------------------------------------------------
    O("CUT_MODE", ("decoupage", "CUT_MODE"), "video", "Découpe des sections",
      "« reencode » : coupes précises à l'image, plus lent. « copy » : instantané, précis à quelques secondes près.",
      "choix", "avance", choix=["reencode", "copy"]),
    # --- textes -------------------------------------------------------------------------------------------------
    O("EVENEMENT", ("montage", "EVENEMENT"), "textes", "Événement",
      "Affiché au-dessus du titre et ajouté aux tags (ex. « CPJ 2026 »). Jamais dans le titre YouTube."),
    O("JOUR", ("montage", "JOUR"), "textes", "Jour", "Ex. « Day 2 ». Affiché avec l'événement."),
    O("ORATEUR", ("montage", "ORATEUR"), "textes", "Orateur",
      "Nom affiché dans le bandeau et les crédits. Vide = masqué."),
    O("REDACTION", ("montage", "REDACTION"), "textes", "Qui rédige",
      "« local_puis_claude » : le modèle local d'abord, Claude (abonnement) seulement pour les chapitres hors règles — "
      "le moins de tokens. « claude » : Claude d'abord (meilleurs textes). « local » : jamais Claude.",
      "choix", choix=["local_puis_claude", "claude", "local"]),
    O("REDACTION_MODELE", ("montage", "REDACTION_MODELE"), "textes", "Modèle Claude",
      "Modèle utilisé par `claude -p`. « haiku » use moins le quota de l'abonnement, « sonnet » écrit mieux.",
      "choix", "avance", choix=["sonnet", "haiku", "opus"]),
    O("sous_titres.correction", ("chaine", "sous_titres.correction"), "textes", "Correction de la transcription",
      "Fautes de reconnaissance vocale (« Félochip » pour « fellowship ») corrigées avant les textes, l'extrait et les "
      "sous-titres. « local » : glossaire puis agent Correcteur (environ 3 min par chapitre). « glossaire » : seulement "
      "les corrections de data/glossaire.yaml. « non » : rien.", "choix", choix=["local", "glossaire", "non"]),
    O("SECTIONS", ("montage", "SECTIONS"), "textes", "Chapitres à traiter",
      "Ex. « 1-4,7 ». Vide = tous les chapitres marqués « publier » dans textes.yaml.", "chapitres", "avance"),
    O("SIMILARITE_SERIE", ("montage", "SIMILARITE_SERIE"), "textes", "Rattachement aux séries",
      "Ressemblance minimale (0 à 1) entre deux titres pour ranger un chapitre dans une série existante.",
      "decimal", "avance", min=0.4, max=1, pas=0.02),
    # --- sous-titres ----------------------------------------------------------------------------------------------
    O("sous_titres.actifs", ("chaine", "sous_titres.actifs"), "sous_titres", "Sous-titres incrustés",
      "Sous-titres affichés dans le film. Le fichier .srt est envoyé à YouTube dans tous les cas.", "bool"),
    O("sous_titres.car_par_ligne", ("chaine", "sous_titres.car_par_ligne"), "sous_titres", "Caractères par ligne",
      "Longueur d'une ligne de sous-titre (42 = norme télévision).", "entier", "avance", min=20, max=60),
    O("sous_titres.lignes_max", ("chaine", "sous_titres.lignes_max"), "sous_titres", "Lignes à l'écran",
      "Nombre maximal de lignes affichées en même temps.", "entier", "avance", min=1, max=3),
    # --- montage --------------------------------------------------------------------------------------------------
    O("ouverture", ("chaine", "ouverture"), "montage", "Début de la vidéo",
      "« extrait » : la phrase forte de l'orateur ouvre la vidéo, puis l'intro de marque (4 s). « opening » : animation "
      "de 10 s avec l'accroche et le mot doré.", "choix", choix=["extrait", "opening"]),
    O("habillage.filigrane", ("chaine", "habillage.filigrane"), "montage", "Logo en filigrane",
      "Logo de la chaîne discret dans un coin pendant l'enseignement.", "bool", "avance"),
    O("RELECTURE", ("montage", "RELECTURE"), "montage", "Relecture des miniatures",
      "Le modèle local lit chaque miniature (environ 2 min par image) : mots douteux, sens, texte coupé. « corriger » : "
      "un texte refusé est réécrit par les agents (Claude en repli) et la miniature refaite. « signaler » : seulement "
      "noté dans le rapport. « non » : pas de relecture.", "choix", choix=["corriger", "signaler", "non"]),
    O("son.voix_lufs", ("chaine", "son.voix_lufs"), "montage", "Volume de la voix (LUFS)",
      "-14 = norme YouTube. Plus proche de 0 = plus fort.", "entier", "avance", min=-24, max=-9),
    # --- encodage -------------------------------------------------------------------------------------------------
    O("ENCODEUR", ("montage", "ENCODEUR"), "encodage", "Encodeur",
      "« vaapi » : la puce vidéo du processeur (Radeon 660M), 2 fois plus rapide. « x264 » : par le processeur, un peu "
      "plus fin à taille égale.", "choix", choix=["vaapi", "x264"]),
    O("CRF", ("montage", "CRF"), "encodage", "Qualité",
      "Plus petit = meilleure image et fichier plus lourd. 24 est invisible sur une source 360p agrandie ; 20 pour une "
      "source HD.", "entier", min=16, max=32),
    O("JOBS", ("montage", "JOBS"), "encodage", "Films en parallèle",
      "Chapitres assemblés en même temps. 2 est le bon réglage sur ce PC ; plus = plus de RAM.", "entier", min=1, max=3),
    O("PRESET", ("montage", "PRESET"), "encodage", "Vitesse x264",
      "Seulement pour x264 : « veryfast » pour un essai, « medium » par défaut, « slow » pour gagner un peu de taille.",
      "choix", "avance", choix=["veryfast", "faster", "fast", "medium", "slow"]),
    # --- publication ----------------------------------------------------------------------------------------------
    O("publication.mode", ("chaine", "publication.mode"), "publication", "Sortie des vidéos",
      "Toujours envoyées en privé. « delai » : publiées automatiquement après le délai ci-dessous (48 h par défaut), "
      "le temps de relire dans Studio. « calendrier » : publiées à l'heure de sortie, N par jour. « prive » : restent "
      "privées jusqu'à ce que tu les publies dans YouTube Studio. « dates » : publiées à la date et l'heure choisies "
      "pour chaque chapitre (page Publication).", "choix", choix=["delai", "calendrier", "dates", "prive"]),
    O("publication.dates", ("chaine", "publication.dates"), "publication", "Dates de sortie par chapitre",
      "{chapitre: \"AAAA-MM-JJTHH:MM\"}, choisies sur la ligne du chapitre dans la page Publication ; "
      "passent avant le mode de sortie.", "dates", "cache"),
    O("publication.playlists", ("chaine", "publication.playlists"), "publication", "Playlists par chapitre",
      "{chapitre: [identifiants de playlist]}, choisies dans la page Publication ; en plus de la playlist de la série.",
      "playlists", "cache"),
    O("publication.delai_heures", ("chaine", "publication.delai_heures"), "publication", "Délai avant publication (h)",
      "Mode « delai » : heures entre l'envoi et la publication. Plusieurs vidéos envoyées ensemble sont espacées "
      "selon « Vidéos par jour ».", "entier", min=1, max=720, pas=1),
    O("publication.heure", ("chaine", "publication.heure"), "publication", "Heure de sortie",
      "Mode « calendrier » : heure locale (fuseau de la chaîne) des sorties.", "heure"),
    O("publication.par_jour", ("chaine", "publication.par_jour"), "publication", "Vidéos par jour",
      "Nombre de sorties planifiées par jour.", "entier", min=1, max=5),
    O("publication.premier_jour", ("chaine", "publication.premier_jour"), "publication", "Premier jour",
      "Mode « calendrier » : pas de sortie avant ce jour (AAAA-MM-JJ). Vide = dès demain, après les dates déjà "
      "planifiées.", "date"),
    O("publication.playlist_visibilite", ("chaine", "publication.playlist_visibilite"), "publication",
      "Playlists des séries", "Visibilité des playlists créées pour les séries.", "choix", "avance",
      choix=["public", "unlisted", "private"]),
]


def _defauts_dataclass(cls):
    out = {}
    for f in dataclasses.fields(cls):
        if f.default is not dataclasses.MISSING:
            out[f.name] = f.default
        elif f.default_factory is not dataclasses.MISSING:
            out[f.name] = f.default_factory()
    return out


def _chemin(d, cle):
    for k in cle.split("."):
        d = d.get(k) if isinstance(d, dict) else None
    return d


def catalogue(chaine_yaml="data/montage_chaine.yaml"):
    """Options avec leur valeur par défaut actuelle, par groupe."""
    from decoupage.config import Config
    from montage.config import MontageConfig
    defauts = {"decoupage": _defauts_dataclass(Config), "montage": _defauts_dataclass(MontageConfig)}
    try:
        chaine = yaml.safe_load(Path(chaine_yaml).read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        chaine = {}
    out = []
    for o in OPTIONS:
        cible, cle = o["cible"]
        v = _chemin(chaine, cle) if cible == "chaine" else defauts[cible].get(cle)
        if isinstance(v, (set, list)):
            v = ",".join(str(x) for x in v)
        out.append({**o, "cible": cible, "cle": cle, "defaut": v})
    return {"groupes": GROUPES, "options": out}


def valeur_cli(v):
    if isinstance(v, (dict, list)):
        return json.dumps(v, ensure_ascii=False)
    if isinstance(v, bool):
        return "true" if v else "false"
    return str(v)


def arguments(valeurs, pipeline):
    """Options modifiées → arguments de la commande du pipeline ("decoupage" ou "montage")."""
    par_id = {o["id"]: o for o in OPTIONS}
    args = []
    for k, v in (valeurs or {}).items():
        o = par_id.get(k)
        if not o or v is None:
            continue
        cible, cle = o["cible"]
        if cible == pipeline:
            args += ["--reglage", f"{cle}={valeur_cli(v)}"]
        elif cible == "chaine" and pipeline == "montage":
            args += ["--chaine", f"{cle}={valeur_cli(v)}"]
    return args
