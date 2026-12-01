"""Sorties possibles, leurs dépendances, et les commandes à lancer pour une sélection.

Une sortie active a une commande ; un module « à venir » est décrit mais désactivé. Pour brancher un module plus
tard : lui donner `pipeline` et `etapes` (ou une fonction de commande) et retirer `a_venir`.
"""
import sys
from pathlib import Path

from decoupage.utils import is_url, slugify

from . import options as O

SORTIES = [
    {"id": "transcription", "pipeline": "decoupage", "libelle": "Transcription",
     "description": "Texte intégral horodaté au mot (Whisper), en JSON, Markdown structuré, SRT et texte brut.",
     "fichiers": ["transcript.json", "transcription_structuree.md", "transcription.srt", "transcription.txt"],
     "depend": [], "groupes": ["transcription"], "icone": "file-text"},
    {"id": "themes", "pipeline": "decoupage", "libelle": "Chapitres et thèmes",
     "description": "Découpage par sujet avec horaires : thème, titre court et description de chaque chapitre, "
                    "plan thématique, chapitres YouTube de la vidéo complète.",
     "fichiers": ["sections.json", "plan_thematique.txt", "chapitres_youtube.txt", "chapitres.ffmetadata"],
     "depend": ["transcription"], "groupes": ["decoupage", "themes"], "icone": "list-tree"},
    {"id": "video_chapitres", "pipeline": "decoupage", "libelle": "Vidéo complète avec chapitres",
     "description": "Copie de la vidéo d'origine avec les chapitres intégrés (lecteurs vidéo, YouTube).",
     "fichiers": ["<id>_chapitres.mp4"], "depend": ["themes"], "groupes": [], "icone": "film"},
    {"id": "sections_video", "pipeline": "decoupage", "libelle": "Un fichier vidéo par chapitre",
     "description": "Chaque chapitre découpé en vidéo brute, sans habillage (utile pour un autre logiciel de montage).",
     "fichiers": ["sections_video/"], "depend": ["themes"], "groupes": ["video"], "icone": "scissors"},
    {"id": "textes", "pipeline": "montage", "libelle": "Textes YouTube",
     "description": "Par chapitre : titre, titre YouTube, texte de miniature, description, verset, extrait d'ouverture, "
                    "chapitres YouTube (agents locaux, Claude en repli).",
     "fichiers": ["montage/textes.yaml"], "depend": ["themes"], "groupes": ["textes"], "icone": "pen-line",
     "etapes": ["series", "transcription", "textes"]},
    {"id": "sous_titres", "pipeline": "montage", "libelle": "Sous-titres",
     "description": "Sous-titres calés sur des phrases complètes, .srt pour YouTube et .ass pour l'incrustation.",
     "fichiers": ["montage/NN_sous_titres_youtube.srt"], "depend": ["textes"], "groupes": ["sous_titres"],
     "icone": "captions", "etapes": ["series", "transcription", "textes", "sous_titres"]},
    {"id": "films", "pipeline": "montage", "libelle": "Films montés et miniatures",
     "description": "Vidéo finale de chaque chapitre (extrait, intro de marque, enseignement habillé, ending), miniature "
                    "1280×720 relue par le modèle local (texte douteux réécrit), texte YouTube et rapport de contrôle.",
     "fichiers": ["montage/NN_titre.mp4", "montage/NN_miniature.jpg", "montage/rapport.md"],
     "depend": ["textes", "sous_titres"], "groupes": ["montage", "encodage", "sous_titres"], "icone": "clapperboard",
     "etapes": "tout"},
    {"id": "publication", "pipeline": "montage", "libelle": "Publication YouTube",
     "description": "Envoi en privé (avec ou sans date de sortie), miniature, sous-titres, playlist de la série. "
                    "Environ 4 vidéos par jour avec le quota gratuit.",
     "fichiers": ["montage/manifest.json"], "depend": ["films"], "groupes": ["publication"], "icone": "upload",
     "etapes": ["synchroniser", "publication"]},
]

MODULES = [
    {"id": "shorts", "libelle": "Shorts, Reels et TikTok", "icone": "smartphone", "a_venir": True,
     "description": "Passages forts de 30 à 90 s détectés dans chaque chapitre, relus ici, rendus en vertical 9:16 avec "
                    "sous-titres animés mot à mot et accroche par-dessus la parole.",
     "options_prevues": ["durée 30 à 90 s", "nombre par chapitre", "style des sous-titres", "recadrage sur l'orateur"],
     "place": "après les films montés"},
    {"id": "analyste", "libelle": "Agent Analyste", "icone": "brain", "a_venir": True,
     "description": "Remplace la rédaction des thèmes du découpage par un agent à rôle fixe, validé par le code, comme "
                    "le Rédacteur et le Monteur.", "options_prevues": ["modèle", "règles de titre"],
     "place": "chapitres et thèmes"},
    {"id": "correcteur", "libelle": "Agent Correcteur", "icone": "spell-check", "a_venir": True,
     "description": "Corrige les fautes de reconnaissance vocale de l'extrait et des sous-titres : glossaire d'abord, "
                    "petit modèle ensuite, en écartant les phrases mal reconnues.",
     "options_prevues": ["glossaire", "seuil de confiance Whisper"], "place": "textes et sous-titres"},
    {"id": "controle_visuel", "libelle": "Contrôle visuel", "icone": "scan-eye", "a_venir": True,
     "description": "Les miniatures sont déjà relues (étape « Relecture des miniatures »). Reste à relire de même les "
                    "planches de l'intro et de l'ending, et les visages flous ou mal cadrés.",
     "options_prevues": ["planches", "cadrage"], "place": "contrôle"},
    {"id": "compilations", "libelle": "Compilations", "icone": "layers", "a_venir": True,
     "description": "Assemble les parties d'une série en une seule vidéo longue, avec chapitres et intro commune.",
     "options_prevues": ["série", "ordre", "intro"], "place": "après les films"},
    {"id": "reseaux", "libelle": "Instagram et TikTok", "icone": "share-2", "a_venir": True,
     "description": "Publication des formats courts sur les autres réseaux, avec légende et hashtags adaptés.",
     "options_prevues": ["comptes", "planning"], "place": "après les Shorts"},
    {"id": "statistiques", "libelle": "Statistiques", "icone": "chart-line", "a_venir": True,
     "description": "Vues, rétention et abonnés par vidéo et par série (YouTube Analytics), dans le tableau de bord.",
     "options_prevues": ["période"], "place": "tableau de bord"},
]

PAR_ID = {s["id"]: s for s in SORTIES}
DECOUPAGE = [s["id"] for s in SORTIES if s["pipeline"] == "decoupage"]


def fermeture(choisies):
    """Sorties choisies + celles dont elles dépendent, dans l'ordre du catalogue."""
    voulu, pile = set(), list(choisies)
    while pile:
        s = pile.pop()
        if s in PAR_ID and s not in voulu:
            voulu.add(s)
            pile += PAR_ID[s]["depend"]
    return [s["id"] for s in SORTIES if s["id"] in voulu]


def dossier_projet(source, racine="outputs"):
    """Dossier de outputs/ d'une source locale (même règle que decoupage/source.py) ; None pour une URL."""
    if is_url(source):
        return None
    p = Path(source)
    if p.is_dir():
        return None                                     # un dossier de vidéos : un projet par vidéo
    return str(Path(racine) / slugify(p.stem))


def plan(demande, video=None):
    """Commandes d'un traitement.

    demande : {"source": chemin | URL | "outputs/<id>" (vidéo déjà traitée), "sorties": [...], "options": {...},
               "playlist_items": "1,3,5", "forcer": [...]}
    video   : fiche du catalogue si la source est une vidéo déjà traitée (pour réutiliser ce qui existe).
    """
    sorties = fermeture(demande.get("sorties") or [])
    forcer = set(demande.get("forcer") or [])
    for s in sorties:                                   # refaire une étape oblige à refaire celles qui en dépendent
        if any(d in forcer for d in PAR_ID[s]["depend"]) and s != "publication":
            forcer.add(s)
    valeurs = demande.get("options") or {}
    source = demande.get("source", "")
    py = sys.executable
    etapes_plan, commandes = [], []

    existe = (video or {}).get("sorties", {})
    deja = {"transcription": existe.get("transcription"), "themes": existe.get("themes"),
            "video_chapitres": existe.get("video_chapitres"), "sections_video": existe.get("sections_video"),
            "textes": existe.get("textes"), "sous_titres": existe.get("sous_titres"), "films": existe.get("films")}
    for s in sorties:
        etapes_plan.append({"sortie": s, "libelle": PAR_ID[s]["libelle"],
                            "reutilise": bool(deja.get(s)) and s not in forcer and s != "publication"})

    dec = [s for s in sorties if s in DECOUPAGE]
    a_faire_dec = [s for s in dec if not (deja.get(s) and s not in forcer)]
    projet = (video or {}).get("id") and f"outputs/{video['id']}" or dossier_projet(source)
    if a_faire_dec or (dec and not video):
        src = (f"data/{video['source']}" if video and video.get("source") else source)
        argv = [py, "-m", "decoupage", src, "--sorties", ",".join(dec)]
        if demande.get("playlist_items"):
            argv += ["--playlist", "--playlist-items", demande["playlist_items"]]
        force_dec = [{"transcription": "transcribe", "themes": "themes", "video_chapitres": "video",
                      "sections_video": "video"}[s] for s in dec if s in forcer]
        if force_dec:
            argv += ["--force", ",".join(sorted(set(force_dec)))]
        argv += O.arguments(valeurs, "decoupage")
        commandes.append({"argv": argv, "libelle": "Découpage (pipeline 1)", "pipeline": "decoupage"})

    mon = [s for s in sorties if PAR_ID[s]["pipeline"] == "montage" and s != "publication"]
    if mon and all(deja.get(s) and s not in forcer for s in mon) and video:
        mon = []                                        # textes, sous-titres et films déjà prêts : rien à remonter
    if mon:
        if "films" in mon:
            etapes = ["--tout"]
        else:
            liste = []
            for s in mon:
                liste += [e for e in PAR_ID[s]["etapes"] if e not in liste]
            etapes = ["--etapes", ",".join(liste)]
        force_mon = [e for s, e in (("textes", "textes"), ("sous_titres", "sous_titres"), ("films", "medias,animation,assemblage"))
                     if s in forcer and s in mon]
        argv = [py, "-m", "montage", projet or "{projet}", *etapes, *O.arguments(valeurs, "montage")]
        if force_mon:
            argv += ["--force", ",".join(force_mon)]
        commandes.append({"argv": argv, "libelle": "Montage (pipeline 2)", "pipeline": "montage",
                          "pour_chaque_projet": projet is None})
    if "publication" in sorties:
        commandes.append({"argv": [py, "-m", "montage", projet or "{projet}", "--etapes", "synchroniser,publication",
                                   *O.arguments(valeurs, "montage")],
                          "libelle": "Envoi sur YouTube", "pipeline": "publication", "pour_chaque_projet": projet is None})
    return {"sorties": sorties, "etapes": etapes_plan, "commandes": commandes, "projet": projet}


def estimer(plan_, duree_s, chapitres=None):
    """Temps (s), disque (Go) et RAM maximale (Go) attendus, d'après les mesures faites sur ce PC."""
    n = chapitres or max(1, round(duree_s / 520))
    s = {e["sortie"]: e for e in plan_["etapes"]}
    a_faire = lambda k: k in s and not s[k]["reutilise"]
    temps = disque = 0.0
    ram = 2.0
    if a_faire("transcription"):
        temps += 1.4 * duree_s + 60
        disque += duree_s * 32e3 / 1e9 + 0.01
        ram = max(ram, 4)
    if a_faire("themes"):
        temps += 120 + 300 * n
        ram = max(ram, 14)
    if a_faire("video_chapitres"):
        temps += 60
        disque += duree_s * 0.05e-3
    if a_faire("sections_video"):
        temps += duree_s * 0.3
        disque += duree_s * 0.08e-3
    if a_faire("textes"):
        temps += 360 * n
        ram = max(ram, 12)
    if a_faire("sous_titres"):
        temps += 10 * n
    if a_faire("films"):
        temps += 560 * n + 150 * n                      # rendu, puis relecture des miniatures (modèle local)
        disque += 0.3 * n
        ram = max(ram, 12)
    if "publication" in s:
        temps += 600 * n
    return {"temps_s": round(temps), "disque_go": round(disque, 1), "ram_go": ram, "chapitres_estimes": n}
