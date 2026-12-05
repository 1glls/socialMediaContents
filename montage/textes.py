"""Textes de chaque chapitre : brouillon automatique, puis `outputs/<video>/montage/textes.yaml` modifié à la main.

Règle : le fichier n'est jamais écrasé. Une relance ne remplit que les champs vides (ou les chapitres absents) ;
pour faire réécrire un champ, vide-le dans le fichier puis relance l'étape (ou --force textes).

Pour chaque chapitre, le code écrit NN/dossier_redaction.md (consignes, références citées, phrases numérotées), puis :
1. deux agents locaux (paquet `agents/`, ministral-3:14b dans agents/modeles.yaml), appelés rôle par rôle pour ne charger
   qu'un modèle à la fois : Rédacteur (titre, accroche, titre YouTube, texte de miniature, description, choix d'UNE
   référence citée), Monteur (début réel, extrait fort, chapitres YouTube) ;
2. repli pour leurs échecs (REDACTION="local_puis_claude", défaut) : Claude Code sans fenêtre, avec l'abonnement
   (montage/redaction_claude.py) → NN/textes_proposes.yaml, validé par le code puis fusionné ici.
   REDACTION="claude" inverse l'ordre ; "local" se passe de Claude.
Le texte du verset vient toujours de la Louis Segond 1910 locale (montage/bible.py), jamais d'un LLM.
Chaque réponse est validée par le code ; les échecs sont notés dans montage/agents_journal.json, donc dans rapport.md.
"""
import json
import re
from pathlib import Path
from types import SimpleNamespace

import yaml

from agents import lexique as L, roles, sauver_journal
from decoupage import progression as prog
from decoupage.llm import LLMClient
from decoupage.utils import load_json

from . import apprentissage, bible, redaction_claude
from . import series as S
from .sous_titres import filtrer_mots, joindre, phrases

CHAMPS_LLM = ("titre", "accroche", "mot_fort", "verset", "verset_ref", "youtube_titre", "miniature_texte",
              "youtube_description")
CHAMPS_STRUCTURE = ("coupe_debut", "extrait", "chapitres_youtube")
PETITS_MOTS = {"le", "la", "les", "de", "des", "du", "d", "l", "et", "à", "a", "au", "aux", "en", "dans", "pour", "par", "sur",
               "un", "une", "ta", "ton", "tes", "ma", "mon", "mes", "sa", "son", "ses", "ce", "cette", "qui", "que", "est",
               "il", "elle", "tu", "te", "peut", "pendant", "avec", "sans", "comme", "quand", "tout", "toute"}

def limites_rapport():
    """{champ: (unité, maximum)} contrôlés dans rapport.md, d'après data/limites.yaml (agents/limites.py)."""
    from agents import limites
    lim = limites.charger()
    return {"accroche": ("mots", lim["redacteur.accroche_mots_max"]), "verset": ("mots", lim["affichage.verset_mots_max"]),
            "titre": ("car", lim["redacteur.titre_car_max"]), "youtube_titre": ("car", lim["redacteur.youtube_titre_car"][1]),
            "miniature_texte": ("mots", lim["redacteur.miniature_mots"][1]),
            "bandeau": ("car", lim["affichage.bandeau_car_max"]), "surtitre": ("car", lim["affichage.surtitre_car_max"])}

ENTETE = """# Textes du montage de {video} : UN BLOC PAR CHAPITRE, à relire et corriger avant le rendu.
# Le notebook ne réécrit jamais une valeur existante : pour qu'il en propose une nouvelle, vide le champ ("") et relance.
# Les horaires s'écrivent MM:SS (ou MM:SS.s), comptés depuis le début du chapitre dans sections.json.
#
#  publier            true / false : monter ou non ce chapitre
#  titre              titre du chapitre (intro de marque, bandeau, miniature si miniature_texte est vide)   60 car. max
#  coupe_debut        où commence vraiment l'enseignement (louanges, salutations retirées) ; "" = début du chapitre ;
#                     négatif ("-00:05") : reprend la fin du chapitre précédent (phrase coupée entre deux chapitres)
#  coupe_fin          où finir (la dernière phrase terminée avant ce moment) ; "" = fin du chapitre, phrase en cours terminée
#  extrait            "MM:SS - MM:SS" : phrase forte de l'orateur qui ouvre la vidéo (6 à 15 s) ; "" = pas d'extrait
#  extrait_texte      texte affiché en grand pendant l'extrait : corrige-le (fautes de la transcription automatique)
#  accroche, mot_fort  phrase de 6 mots et mot doré : opening animé de 10 s (ouverture: opening), Shorts ;
#                     NON affichés avec ouverture: extrait (l'extrait de l'orateur sert d'accroche)
#  verset, verset_ref  verset de l'opening long ; il va aussi dans la description YouTube :
#                     À VÉRIFIER dans une Bible Louis Segond, le LLM peut se tromper
#  surtitre           petite ligne dorée au-dessus du titre ; "" = automatique (série · partie, ou événement)
#  bandeau            titre court du bandeau au début de l'enseignement ; "" = titre
#  chant_opening / chant_ending   clé d'un chant de data/montage_chaine.yaml ; "" = chant par défaut
#  plan_orateur       MM:SS du plan de l'orateur ralenti dans l'ending ; null = choix automatique
#  youtube_titre      45 à 90 caractères : une promesse ou une question, pas de nom d'événement
#  youtube_lien       lien de la vidéo une fois publiée (https://youtu.be/...) : repris dans « À suivre » de la partie précédente
#  miniature_texte    2 ou 3 mots en gros sur la miniature, qui COMPLÈTENT le titre (ne le répètent pas)
#  miniature_image    MM:SS de l'image de fond de la miniature ; "" = visage le plus net de l'extrait ou du plan de l'orateur
#  chapitres_youtube  une ligne « MM:SS Titre » par sous-partie (3 à 6) ; converties à l'heure de la vidéo finale
#  youtube_description  la 1re phrase s'affiche dans les résultats de recherche : elle doit donner envie
#  a_reprendre        (posé par le code) l'agent local a échoué : brouillon simple, à remplacer (Claude Code : /rediger)
#
# La série et le numéro de partie viennent de data/series.yaml (commentaire « série » de chaque bloc).
"""


def q(texte):
    return json.dumps(texte if texte is not None else "", ensure_ascii=False)


def mmss(t):
    """93.4 → "01:33.4" ; -5 → "-00:05" ; None → ""."""
    if t is None or t == "":
        return ""
    t = float(t)
    if t < 0:
        return "-" + mmss(-t)
    return f"{int(t // 60):02d}:{t % 60:04.1f}".replace(".0", "") if t % 1 else f"{int(t // 60):02d}:{int(t % 60):02d}"


def secondes(v):
    """ "01:33.4" | "1:33" | 93.4 | "" → 93.4 | None."""
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    v = str(v).strip()
    signe = -1.0 if v.startswith("-") else 1.0
    t = 0.0
    for m in v.lstrip("-").split(":"):
        t = t * 60 + float(m)
    return signe * t


def intervalle(v):
    """ "10:12 - 10:21" → (612.0, 621.0) ; "" → None."""
    if not v:
        return None
    a, _, b = str(v).partition("-")
    a, b = secondes(a.strip()), secondes(b.strip())
    return (a, b) if a is not None and b is not None and b > a else None


def lignes_chapitres(v):
    """ "02:15 Les saisons\n05:40 Le jeûne" → [(135.0, "Les saisons"), (340.0, "Le jeûne")]."""
    out = []
    for l in (v or "").splitlines():
        m = re.match(r"\s*(\d+:\d+(?:[.,]\d+)?)\s+(.+)", l)
        if m:
            out.append((secondes(m.group(1).replace(",", ".")), m.group(2).strip()))
    return sorted(out)


def charger(path):
    p = Path(path)
    if not p.exists():
        return {"video": {}, "chapitres": {}}
    d = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    d.setdefault("video", {})
    d["chapitres"] = {int(k): (v or {}) for k, v in (d.get("chapitres") or {}).items()}
    return d


def theme_sans_partie(theme):
    return re.sub(r"\s*\(partie \d+/\d+\)\s*$", "", theme or "").strip()


# Livres bibliques et variantes entendues dans les transcriptions (anglais, fautes de reconnaissance vocale).
LIVRES = {
    "Genèse": "gen[eè]se|genesis", "Exode": "exode|exodus", "Lévitique": "l[ée]vitique", "Nombres": "nombres",
    "Deutéronome": "deut[ée]ronome", "Josué": "josu[ée]|joshua", "Juges": "juges", "Ruth": "ruth", "Samuel": "samuel",
    "Rois": "rois", "Chroniques": "chroniques", "Esdras": "esdras", "Néhémie": "n[ée]h[ée]mie", "Esther": "esther",
    "Job": "job", "Psaume": "psaumes?|psalms?|somme", "Proverbes": "proverbes?|proverbs",
    "Ecclésiaste": "eccl[ée]si?as(?:t?e|se)?(?:\\s+de)?", "Ésaïe": "[ée]sa[iï]e|isa[iï]e|isaiah", "Jérémie": "j[ée]r[ée]mie",
    "Lamentations": "lamentations", "Ézéchiel": "[ée]z[ée]chiel", "Daniel": "daniel", "Osée": "os[ée]e", "Joël": "jo[eë]l",
    "Amos": "amos", "Jonas": "jonas", "Michée": "mich[ée]e", "Habacuc": "habacuc", "Aggée": "agg[ée]e",
    "Zacharie": "zacharie|zachary|zakkaria|zacharia", "Malachie": "malachie", "Matthieu": "matthieu|matthew",
    "Marc": "marc|mark", "Luc": "luc|luke", "Jean": "jean|john", "Actes": "actes?|actez|acts",
    "Romains": "romains|romans", "Corinthiens": "corinthiens", "Galates": "galates", "Éphésiens": "[ée]ph[ée]siens",
    "Philippiens": "philippiens", "Colossiens": "colossiens", "Thessaloniciens": "thessaloniciens",
    "Timothée": "timoth[ée]e", "Tite": "tite", "Hébreux": "h[ée]breux", "Jacques": "jacques", "Pierre": "pierre",
    "Jude": "jude", "Apocalypse": "apocalypse",
}
ROMAINS = {r: i for i, r in enumerate("I II III IV V VI VII VIII IX X XI XII XIII XIV XV XVI XVII XVIII XIX XX".split(), 1)}
RE_REF = re.compile(
    r"\b(?:(1|2|3|premi[eè]re?|deuxi[eè]me|second(?:e)?)\s+)?(" + "|".join(LIVRES.values()) + r")\b[\s,]*"
    r"(?:au\s+|le\s+)?chapitres?\s+(\d{1,3}|[IVX]{1,5})\b[^.?!]{0,25}?\bversets?\s+(\d{1,3})", re.I)
ORDINAUX = {"premier": "1", "premiere": "1", "première": "1", "deuxieme": "2", "deuxième": "2", "second": "2", "seconde": "2"}


def nom_livre(mot):
    for livre, motif in LIVRES.items():
        if re.fullmatch(motif, mot, re.I):
            return livre
    return mot.capitalize()


def references_citees(texte, maxi=8):
    """Références bibliques prononcées (« Luke chapitre 4 du verset 18 » → « Luc 4:18 »), les plus citées d'abord."""
    vues = {}
    for m in RE_REF.finditer(texte):
        num, livre, chap, vers = m.groups()
        chap = str(ROMAINS.get(chap.upper(), chap)) if not chap.isdigit() else chap
        num = ORDINAUX.get((num or "").lower(), num or "")
        ref = f"{num + ' ' if num else ''}{nom_livre(livre)} {chap}:{vers}"
        vues[ref] = vues.get(ref, 0) + 1
    return [r for r, _ in sorted(vues.items(), key=lambda x: -x[1])][:maxi]


def texte_section(units, start, end, max_chars=9000):
    txt = " ".join(u["text"].strip() for u in units if u["end"] > start and u["start"] < end)
    if len(txt) <= max_chars:
        return txt
    tiers = max_chars // 3                       # début, milieu et fin de l'enseignement
    m = len(txt) // 2
    return txt[:tiers] + " […] " + txt[m - tiers // 2:m + tiers // 2] + " […] " + txt[-tiers:]


def llm_client(cfg):
    """Client d'un serveur autre qu'Ollama (LLM_BACKEND="anthropic") ; None pour Ollama (API native des agents)."""
    if cfg.LLM_BACKEND not in ("anthropic",):
        return None
    lcfg = SimpleNamespace(LLM_BACKEND=cfg.LLM_BACKEND, LLM_BASE_URL=cfg.LLM_BASE_URL, LLM_MODEL=cfg.LLM_MODEL,
                           LLM_API_KEY=cfg.LLM_API_KEY, ANTHROPIC_MODEL=cfg.ANTHROPIC_MODEL, ANTHROPIC_URL=cfg.ANTHROPIC_URL,
                           LLM_HF_MODEL="", LLM_4BIT=False)
    client = LLMClient(lcfg, SimpleNamespace(has_cuda=False, torch=None))
    client.init()
    return client if client.mode != "none" else None


def agents_actifs(cfg):
    """(rédacteur, monteur) ou (None, None) si LLM_BACKEND = "none" (brouillon simple, sans LLM)."""
    if cfg.LLM_BACKEND == "none":
        return None, None
    client = llm_client(cfg)
    redac = roles.redacteur(client)
    redac.systeme = roles.systeme_redacteur(apprentissage.texte_regles())   # règles apprises de tes corrections
    return redac, roles.monteur(client)


def exemples_pour(sec):
    """Exemples publiés les plus proches du chapitre (data/style/corpus.json), en texte de consigne."""
    return apprentissage.bloc_exemples(apprentissage.exemples(f"{sec.get('theme', '')} {sec.get('description', '')}", k=3))


def brouillon_sans_llm(sec):
    t = theme_sans_partie(sec["theme"])
    return {"titre": t[:60], "accroche": "", "mot_fort": "", "verset": "", "verset_ref": "",
            "youtube_titre": t[:65], "miniature_texte": "", "youtube_description": sec.get("description", "")}


def refs_section(units, sec):
    return references_citees(" ".join(u["text"] for u in units if u["end"] > sec["start"] and u["start"] < sec["end"]))


def lexique_de(cfg):
    """Lexique des mots admis (agents/lexique.py), avec l'orateur et l'événement de la vidéo."""
    return L.charger((getattr(cfg, "ORATEUR", "") or "", getattr(cfg, "EVENEMENT", "") or ""))


def rediger(cfg, agent, sec, units, serie_tete):
    """(propositions, titre court de série ou None, réussi) pour un chapitre."""
    if agent is None:
        return brouillon_sans_llm(sec), None, False
    refs = refs_section(units, sec)
    agent.schema = roles.schema_redacteur(refs, avec_serie=bool(serie_tete))
    texte = texte_section(units, sec["start"], sec["end"])
    demande = roles.demande_redacteur(theme_sans_partie(sec["theme"]), sec.get("description", ""), texte, refs,
                                      serie_tete, exemples_pour(sec), L.notes_pour(texte))
    d = agent.executer(demande, {"refs": refs, "evenement": getattr(cfg, "EVENEMENT", ""), "serie": bool(serie_tete),
                                 "lexique": lexique_de(cfg)}, cle=f"chapitre {sec['id']}")
    if not d:
        return brouillon_sans_llm(sec), None, False
    propo = nettoyer({k: str(d.get(k, "") or "").strip() for k in CHAMPS_LLM if k != "verset"}, refs)
    propo["verset"] = bible.texte(propo["verset_ref"]) if propo.get("verset_ref") else ""
    if not propo["verset"]:
        propo["verset_ref"] = ""
    court = str(d.get("titre_court_serie", "")).strip()
    return propo, (casse_phrase(court) if court else None), True


def casse_phrase(t):
    """« Les Saisons Spirituelles Dans Ta Vie » → « Les saisons spirituelles dans ta vie » (noms propres gardés)."""
    mots = t.split()
    majuscules = [m for m in mots[1:] if m[:1].isupper()]
    if len(mots) < 3 or len(majuscules) < 0.6 * (len(mots) - 1):
        return t                                             # déjà en casse de phrase
    propres = {"Dieu", "Jésus", "Jésus-Christ", "Christ", "Seigneur", "Saint-Esprit", "Esprit", "Bible", "Éternel",
               "Isaac", "Israël", "CMCI", "CMFI", "ZTF"}
    out = [mots[0]]
    for m in mots[1:]:
        nu = m.strip(".,;:!?«»\"'")
        out.append(m if nu in propres or nu.isupper() and len(nu) > 1 else m[:1].lower() + m[1:])
    return " ".join(out)


def nettoyer(propo, refs):
    """Corrige ce que le LLM respecte mal : casse, « ! » dans le titre YouTube, verset dont la référence n'est pas citée."""
    for k in ("titre", "youtube_titre", "miniature_texte", "accroche"):
        propo[k] = casse_phrase(propo.get(k, ""))
    propo["youtube_titre"] = re.sub(r"\s*!+", "", propo.get("youtube_titre", "")).strip()
    propo["accroche"] = re.sub(r"\s*!+$", "", propo.get("accroche", "")).strip()
    ref = propo.get("verset_ref", "")
    if refs and ref and not any(ref.split(":")[0] == r.split(":")[0] for r in refs):
        propo["verset"], propo["verset_ref"] = "", ""          # verset sans rapport avec les passages lus : à choisir
    return propo


def phrases_francaises(mots, debut, fin, langues=("fr",)):
    """[(début relatif, fin relative, texte)] des phrases du chapitre, dans les langues voulues."""
    m = [w for w in filtrer_mots(mots, list(langues)) if debut - 0.05 <= w["start"] and w["end"] <= fin + 0.05]
    return [(m[a]["start"] - debut, m[b]["end"] - debut, joindre([w["mot"] for w in m[a:b + 1]])) for a, b in phrases(m)]


def structurer(agent, ph, cle=""):
    """Début réel, extrait d'ouverture et chapitres YouTube proposés par le Monteur, en secondes depuis le début du chapitre."""
    if not ph or agent is None:
        return {}
    d = agent.executer(roles.demande_monteur(ph, mmss), ph, cle=cle) or {}
    return convertir_structure(d, ph)


def convertir_structure(d, ph):
    """Réponse du Monteur (numéros de phrases) → secondes, avec extrait ramené entre 6 et 16 s."""
    if not d:
        return {}
    n = len(ph)

    def idx(v, defaut=0):
        try:
            return min(max(int(v) - 1, 0), n - 1)
        except (TypeError, ValueError):
            return defaut
    i_debut = idx(d.get("debut", 1))
    out = {"coupe_debut": round(ph[i_debut][0], 1) if i_debut else None}
    ex = d.get("extrait") or []
    if isinstance(ex, list) and len(ex) >= 1:
        i, j = idx(ex[0]), idx(ex[-1])
        i, j = min(i, j), max(i, j)
        from agents import limites
        ea, eb = limites.charger()["monteur.extrait_s"]
        while j + 1 < n and ph[j][1] - ph[i][0] < ea:           # trop court : on ajoute la phrase suivante
            j += 1
        while j > i and ph[j][1] - ph[i][0] > eb:               # trop long : on retire la dernière
            j -= 1
        out["extrait"] = (round(ph[i][0] - 0.15, 1), round(ph[j][1] + 0.35, 1))
        out["extrait_texte"] = " ".join(p[2] for p in ph[i:j + 1])
    chap = []
    for c in d.get("chapitres") or []:
        if isinstance(c, dict) and c.get("titre"):
            t = ph[idx(c.get("n"), i_debut)][0]
            if not chap or t - chap[-1][0] >= 30:
                chap.append((t, str(c["titre"]).strip()))
    out["chapitres"] = chap
    return out


RE_JOUR = re.compile(r"(?<![a-z])(day|jour)[\s_-]*(\d+)", re.I)


def jour_depuis_nom(*noms):
    """« JOUR 3 | CROISADE... » → "Jour 3", « cpj2026-day1 » → "Day 1" ; "" si aucun nom n'indique le jour."""
    for nom in noms:
        if m := RE_JOUR.search(str(nom or "")):
            return f"{m.group(1).capitalize()} {int(m.group(2))}"
    return ""


CHAMPS_VIDEO = ("evenement", "jour", "orateur")


def remplacer_video(texte, champs):
    """Change evenement / jour / orateur dans le bloc `video:` d'un textes.yaml, sans toucher au reste (commentaires,
    chapitres). Un texte vide donne un fichier qui ne contient que le bloc video (complété au premier montage)."""
    champs = {k: str(v).strip() for k, v in champs.items() if k in CHAMPS_VIDEO and v is not None}
    lignes = texte.splitlines() if texte.strip() else ["video:"]
    if "video:" not in lignes:
        lignes = ["video:"] + lignes
    debut = lignes.index("video:") + 1
    fin = debut
    while fin < len(lignes) and (lignes[fin].startswith("  ") or not lignes[fin].strip()):
        fin += 1
    for k, v in champs.items():
        ligne = f"  {k}: {q(v)}" + ("        # bandeau et crédits ; \"\" = masqué" if k == "orateur" else "")
        idx = next((i for i in range(debut, fin) if re.match(rf"  {k}:", lignes[i])), None)
        if idx is None:
            lignes.insert(fin, ligne)
            fin += 1
        else:
            lignes[idx] = ligne
    return "\n".join(lignes) + "\n"


# Champs d'un chapitre modifiables depuis l'interface ; ceux qui se voient dans le film (intro, bandeau, extrait,
# opening) obligent à refaire le film, ceux de la miniature à la refaire, les autres seulement le texte YouTube.
CHAMPS_EDITABLES = ("titre", "youtube_titre", "miniature_texte", "extrait_texte", "accroche", "mot_fort", "bandeau",
                    "surtitre", "chapitres_youtube", "youtube_description")
CHAMPS_BLOCS = ("chapitres_youtube", "youtube_description")
CHAMPS_FILM = ("titre", "extrait_texte", "accroche", "mot_fort", "bandeau", "surtitre")
CHAMPS_MINIATURE = ("miniature_texte", "titre", "surtitre")


def remplacer_champs(texte, sid, champs):
    """Change des champs du chapitre `sid` dans le texte d'un textes.yaml, sans toucher au reste (commentaires, autres
    chapitres). Champs sur une ligne entre guillemets ; chapitres_youtube et youtube_description en bloc « | »."""
    champs = {k: str(v if v is not None else "").strip() for k, v in champs.items() if k in CHAMPS_EDITABLES}
    lignes = texte.splitlines()
    try:
        debut = lignes.index("chapitres:") + 1
        debut = next(i for i in range(debut, len(lignes)) if re.match(rf"  {int(sid)}:\s*$", lignes[i])) + 1
    except (ValueError, StopIteration):
        raise KeyError(f"chapitre {sid} absent de textes.yaml")
    fin = debut
    while fin < len(lignes) and (lignes[fin].startswith("    ") or not lignes[fin].strip()):
        fin += 1
    while fin > debut and not lignes[fin - 1].strip():          # la ligne vide qui sépare les chapitres reste dehors
        fin -= 1
    for k, v in champs.items():
        if k in CHAMPS_BLOCS:
            neuf = [f"    {k}: |"] + [f"      {l}" if l.strip() else "" for l in (v.splitlines() or [""])]
        else:
            neuf = [f"    {k}: {q(v)}"]
        idx = next((i for i in range(debut, fin) if re.match(rf"    {k}:", lignes[i])), None)
        if idx is None:
            lignes[fin:fin] = neuf
            fin += len(neuf)
            continue
        bout = idx + 1
        if k in CHAMPS_BLOCS or lignes[idx].rstrip().endswith("|"):
            while bout < fin and (lignes[bout].startswith("      ") or not lignes[bout].strip()):
                bout += 1
        lignes[idx:bout] = neuf
        fin += len(neuf) - (bout - idx)
    return "\n".join(lignes) + "\n"


def sauver(path, cfg, doc, sections, reg):
    v = doc["video"]
    if "jour" not in v:
        v["jour"] = cfg.JOUR or jour_depuis_nom(Path(str(cfg.SOURCE)).stem, cfg.video_id)
    lignes = [ENTETE.format(video=cfg.video_id), "video:",
              f"  evenement: {q(v.get('evenement', cfg.EVENEMENT))}",
              f"  jour: {q(v.get('jour', cfg.JOUR))}",
              f"  orateur: {q(v.get('orateur', cfg.ORATEUR))}        # bandeau et crédits ; \"\" = masqué",
              "", "chapitres:"]
    par_id = {s["id"]: s for s in sections}
    for sid in sorted(doc["chapitres"]):
        c, sec = doc["chapitres"][sid], par_id.get(sid, {})
        cle, k, n = S.position(reg, cfg.video_id, sid)
        nxt = S.suivant(reg, cle, k)
        duree = (sec.get("end", 0) - sec.get("start", 0)) / 60
        lignes.append(f"  {sid}:")
        lignes.append(f"    # {theme_sans_partie(sec.get('theme', ''))} · {duree:.0f} min")
        if cle and n > 1:
            suite = f"partie {k + 1} ({nxt['video']}, chapitre {nxt['section']})" if nxt else "pas encore connue"
            lignes.append(f"    # série « {reg['series'][cle]['titre_court']} » · partie {k}/{n} connues · à suivre : {suite}")
        for champ in ("publier", "titre", "coupe_debut", "coupe_fin", "extrait", "extrait_texte", "youtube_titre", "youtube_lien", "miniature_texte",
                      "miniature_image", "accroche", "mot_fort", "verset", "verset_ref", "surtitre", "bandeau",
                      "chant_opening", "chant_ending", "plan_orateur"):
            val = c.get(champ)
            if champ == "publier":
                lignes.append(f"    publier: {'true' if val is not False else 'false'}")
            elif champ == "plan_orateur":
                lignes.append(f"    plan_orateur: {'null' if val in (None, '') else q(mmss(secondes(val)))}")
            elif champ in ("coupe_debut", "coupe_fin", "miniature_image"):
                lignes.append(f"    {champ}: {q(mmss(secondes(val)))}")
            else:
                lignes.append(f"    {champ}: {q(val)}")
        if c.get("a_reprendre"):
            lignes.append(f"    a_reprendre: {q(c['a_reprendre'])}")
        for champ in ("chapitres_youtube", "youtube_description"):
            txt = (c.get(champ) or "").strip()
            lignes.append(f"    {champ}: |")
            lignes += [f"      {l}" for l in (txt.splitlines() or [""])]
        lignes.append("")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text("\n".join(lignes), encoding="utf-8")


def preparer_textes(cfg, sections, reg, mots_par_id=None, langues=("fr",)):
    """Crée ou complète textes.yaml (brouillon LLM pour les champs vides) ; renvoie le document.

    `mots_par_id` : {id: mots horodatés absolus} des chapitres déjà transcrits (pour la structure).
    """
    mots_par_id = mots_par_id or {}
    path = cfg.montage_dir / "textes.yaml"
    doc = charger(path)
    choisis = [s for s in sections if not cfg.SECTIONS or s["id"] in cfg.SECTIONS]
    if "textes" in cfg.FORCE:                 # réécriture demandée : seulement pour les chapitres choisis
        for s in choisis:
            c = doc["chapitres"].get(s["id"], {})
            for k in CHAMPS_LLM + CHAMPS_STRUCTURE + ("extrait_texte", "a_reprendre"):
                c[k] = ""
            (cfg.montage_dir / f"{s['id']:02d}" / "textes_proposes.yaml").unlink(missing_ok=True)
    units = load_json(cfg.video_dir / "transcript.json")["units"]
    for s in sections:
        c = doc["chapitres"].setdefault(s["id"], {})
        c.setdefault("publier", True)
        for k in ("surtitre", "bandeau", "chant_opening", "chant_ending"):
            c.setdefault(k, "")
        c.setdefault("plan_orateur", None)
    fusionnes = fusionner_propositions(cfg, doc, choisis, mots_par_id, langues)
    if fusionnes:
        print(f"Propositions de secours fusionnées (textes_proposes.yaml) : chapitres {fusionnes}")
    a_rediger = [s for s in choisis if any(not doc["chapitres"][s["id"]].get(k) for k in ("titre", "youtube_titre", "miniature_texte"))]
    rediges = [s["id"] for s in a_rediger]
    a_structurer = [s for s in choisis if s["id"] in mots_par_id and not doc["chapitres"][s["id"]].get("extrait")]
    for s in choisis:                              # dossiers de secours (Claude Code), toujours à jour
        if s["id"] in mots_par_id:
            ecrire_dossier(cfg, s, units, mots_par_id[s["id"]], reg, langues)
    mode = getattr(cfg, "REDACTION", "local")
    if mode == "claude":                           # Claude d'abord, agents locaux pour ce qu'il n'a pas fait
        faits = passe_claude(cfg, doc, [s["id"] for s in a_rediger + a_structurer], choisis, units, mots_par_id, reg,
                             langues, sections)
        a_rediger = [s for s in a_rediger if s["id"] not in faits]
        a_structurer = [s for s in a_structurer if s["id"] not in faits]
    redac, mont = agents_actifs(cfg) if (a_rediger or a_structurer) else (None, None)
    echecs = []
    total, fait = len(a_rediger) + len(a_structurer), 0
    prog.avance(0, total, "", force=True)
    if a_rediger:                                  # 1er passage : le Rédacteur sur tous les chapitres
        for s in a_rediger:
            prog.avance(fait, total, f"chapitre {s['id']} · Rédacteur (titres, description)", force=True)
            fait += 1
            c = doc["chapitres"][s["id"]]
            cle, k, n = S.position(reg, cfg.video_id, s["id"])
            serie = reg["series"][cle] if cle else None
            tete = serie["titre"] if serie and n > 1 and serie["titre_court"] == S.titre_court_defaut(serie["titre"]) else ""
            print(f"Rédaction du chapitre {s['id']} : {theme_sans_partie(s['theme'])[:70]} ...", flush=True)
            try:
                propo, court, ok = rediger(cfg, redac, s, units, tete)
            except Exception as e:                  # un chapitre en échec n'arrête pas les suivants
                propo, court, ok = brouillon_sans_llm(s), None, False
                print(f"   erreur : {str(e)[:200]}")
            if not ok and redac is not None:
                echecs.append((s["id"], "rédaction"))
                marquer(c, "redaction")
            elif ok:
                retirer(c, "redaction")
            for champ, val in propo.items():
                if not c.get(champ):
                    c[champ] = val
            if court and tete:
                serie["titre_court"] = court
                S.sauver(cfg.SERIES_YAML, reg)
                print(f"   série « {serie['titre']} » → titre court « {court} »")
            sauver(path, cfg, doc, sections, reg)
        if redac is not None:
            redac.decharger()
    if a_structurer:                               # 2e passage : le Monteur
        for s in a_structurer:
            prog.avance(fait, total, f"chapitre {s['id']} · Monteur (extrait, chapitres YouTube)", force=True)
            fait += 1
            c = doc["chapitres"][s["id"]]
            print(f"Structure du chapitre {s['id']} (début, extrait, chapitres YouTube) ...", flush=True)
            try:
                st = structurer(mont, phrases_francaises(mots_par_id[s["id"]], s["_debut"], s["_fin"], langues),
                                cle=f"chapitre {s['id']}")
            except Exception as e:
                st = {}
                print(f"   erreur : {str(e)[:200]}")
            if not st.get("extrait") and mont is not None:
                echecs.append((s["id"], "structure"))
                marquer(c, "structure")
            elif st.get("extrait"):
                retirer(c, "structure")
            if not c.get("coupe_debut") and st.get("coupe_debut"):
                c["coupe_debut"] = st["coupe_debut"]
            if st.get("extrait"):
                c["extrait"] = f"{mmss(st['extrait'][0])} - {mmss(st['extrait'][1])}"
                c["extrait_texte"] = st["extrait_texte"]
            if not c.get("chapitres_youtube") and st.get("chapitres"):
                c["chapitres_youtube"] = "\n".join(f"{mmss(t)} {titre}" for t, titre in st["chapitres"])
            sauver(path, cfg, doc, sections, reg)
        if mont is not None:
            mont.decharger()
    for ag in (redac, mont):
        if ag is not None and ag.journal:
            sauver_journal(cfg.montage_dir / "agents_journal.json", ag.journal)
    if mode == "local_puis_claude" and echecs:     # agents locaux d'abord, Claude pour leurs échecs
        faits = passe_claude(cfg, doc, [sid for sid, _ in echecs], choisis, units, mots_par_id, reg, langues, sections)
        echecs = [(sid, quoi) for sid, quoi in echecs if sid not in faits]
    sauver(path, cfg, doc, sections, reg)
    print("Textes :", path, f"· à reprendre (Claude Code : /rediger NN) : {echecs}" if echecs else "")
    if rediges:                                    # ce que les IA ont proposé, pour apprendre de tes corrections
        apprentissage.noter_propositions(cfg.montage_dir, doc, rediges, auteur=mode)
    return doc


# --------------------------------------------------------------------------- secours : dossier pour Claude Code
def ecrire_dossier(cfg, sec, units, mots, reg, langues=("fr",)):
    """NN/dossier_redaction.md : tout ce qu'il faut pour rédiger le chapitre sans lire d'autre fichier (~5k tokens)."""
    refs = refs_section(units, sec)
    cle, k, n = S.position(reg, cfg.video_id, sec["id"])
    serie = reg["series"][cle] if cle else None
    ph = phrases_francaises(mots, sec["_debut"], sec["_fin"], langues)
    texte = "\n".join([
        f"# Dossier de rédaction · {cfg.video_id} · chapitre {sec['id']}", "",
        "Réponse attendue : le fichier `textes_proposes.yaml` à côté de ce dossier, avec les clés",
        "titre, youtube_titre, miniature_texte, accroche, mot_fort, verset_ref (une référence de la liste ou \"\"),",
        "youtube_description, debut (numéro de phrase), extrait ([premier, dernier]), chapitres ([{n, titre}]).",
        "Puis : `python -m montage outputs/<video> --etapes textes` les fusionne (sans écraser un champ déjà rempli).", "",
        "## Consignes du Rédacteur", roles.systeme_redacteur(apprentissage.texte_regles()), "",
        "## Consignes du Monteur", roles.systeme_monteur(), "",
        "## Chapitre",
        roles.demande_redacteur(theme_sans_partie(sec["theme"]), sec.get("description", ""), "(voir les phrases ci-dessous)",
                                refs, serie["titre"] if serie and n > 1 else "", exemples_pour(sec),
                                L.notes_pour(" ".join(p[2] for p in ph))),
        f"Série : {serie['titre_court']} · partie {k}/{n}" if serie else "Série : aucune",
        f"Événement : {getattr(cfg, 'EVENEMENT', '')}", "",
        "## Phrases numérotées (heure depuis le début du chapitre)", roles.demande_monteur(ph, mmss), ""])
    out = cfg.montage_dir / f"{sec['id']:02d}" / "dossier_redaction.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(texte, encoding="utf-8")
    return out


def passe_claude(cfg, doc, ids, choisis, units, mots_par_id, reg, langues, sections):
    """Fait rédiger par Claude les chapitres `ids` (ceux qui ont des mots), fusionne ; renvoie les ids traités."""
    par_id = {s["id"]: s for s in choisis}
    ids = sorted({i for i in ids if i in mots_par_id and i in par_id})
    if not ids:
        return []
    journal = []
    faits = redaction_claude.rediger(
        cfg.montage_dir, ids, modele=cfg.REDACTION_MODELE, exe=redaction_claude.trouver_claude(cfg.CLAUDE_CLI),
        valider=lambda sid, d: erreurs_proposition(cfg, par_id[sid], units, mots_par_id[sid], reg, langues, d),
        journal=journal)
    sauver_journal(cfg.montage_dir / "agents_journal.json", journal)
    if faits:
        fusionner_propositions(cfg, doc, [par_id[i] for i in faits], mots_par_id, langues)
        sauver(cfg.montage_dir / "textes.yaml", cfg, doc, sections, reg)
    return faits


def erreurs_proposition(cfg, sec, units, mots, reg, langues=("fr",), d=None):
    """Erreurs d'une proposition (format de textes_proposes.yaml), avec les mêmes règles que les agents locaux."""
    textes = {k: str(d.get(k) or "") for k in ("titre", "youtube_titre", "miniature_texte", "accroche", "mot_fort",
                                               "verset_ref", "youtube_description")}
    ctx = {"refs": refs_section(units, sec), "evenement": getattr(cfg, "EVENEMENT", ""), "serie": False,
           "lexique": lexique_de(cfg)}
    return roles.valider_redacteur(textes, ctx) + \
        roles.valider_monteur(d, phrases_francaises(mots, sec["_debut"], sec["_fin"], langues))


def marquer(c, quoi):
    """Note dans le chapitre ce que l'agent n'a pas su faire (« redaction », « structure »)."""
    c["a_reprendre"] = ",".join(sorted(set(filter(None, (c.get("a_reprendre") or "").split(","))) | {quoi}))


def retirer(c, quoi):
    """L'agent a réussi : la marque « à reprendre » correspondante disparaît."""
    c["a_reprendre"] = ",".join(sorted(set(filter(None, (c.get("a_reprendre") or "").split(","))) - {quoi}))


def fusionner_propositions(cfg, doc, sections, mots_par_id, langues=("fr",)):
    """Range les NN/textes_proposes.yaml (secours Claude Code) dans textes.yaml, sans écraser un champ rempli."""
    par_id = {s["id"]: s for s in sections}
    faits = []
    for sid, sec in par_id.items():
        p = cfg.montage_dir / f"{sid:02d}" / "textes_proposes.yaml"
        if not p.exists():
            continue
        d = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        c = doc["chapitres"].setdefault(sid, {})
        propo = nettoyer({k: str(d.get(k, "") or "").strip() for k in CHAMPS_LLM if k != "verset"}, [])
        propo["verset"] = bible.texte(propo["verset_ref"]) if propo.get("verset_ref") else ""
        if sid in mots_par_id and (d.get("extrait") or d.get("chapitres")):
            st = convertir_structure(d, phrases_francaises(mots_par_id[sid], sec["_debut"], sec["_fin"], langues))
            if st.get("coupe_debut"):
                propo["coupe_debut"] = st["coupe_debut"]
            if st.get("extrait"):
                propo["extrait"] = f"{mmss(st['extrait'][0])} - {mmss(st['extrait'][1])}"
                propo["extrait_texte"] = st["extrait_texte"]
            if st.get("chapitres"):
                propo["chapitres_youtube"] = "\n".join(f"{mmss(t)} {titre}" for t, titre in st["chapitres"])
        reprendre = set(filter(None, (c.get("a_reprendre") or "").split(",")))
        remplacables = (set(CHAMPS_LLM) if "redaction" in reprendre else set()) | \
                       (set(CHAMPS_STRUCTURE) | {"extrait_texte"} if "structure" in reprendre else set())
        for champ, val in propo.items():
            if val and (not c.get(champ) or champ in remplacables):
                c[champ] = val
        if propo.get("titre"):
            reprendre.discard("redaction")
        if propo.get("extrait"):
            reprendre.discard("structure")
        c["a_reprendre"] = ",".join(sorted(reprendre))
        faits.append(sid)
    return faits


# Textes affichés dont les mots sont contrôlés dans le rapport (en plus de ceux que l'agent ne peut pas écrire)
CHAMPS_MOTS = ("titre", "youtube_titre", "miniature_texte", "accroche", "bandeau", "surtitre", "extrait_texte")


def verifier(doc, sections_choisies=(), lexique=None):
    """Liste les textes trop longs, manquants ou aux mots douteux des chapitres à monter.
    `lexique` : agents.lexique.Lexique ; None = celui de la vidéo (orateur et événement admis)."""
    alertes = []
    v = doc.get("video", {})
    lex = lexique or L.charger((v.get("orateur", "") or "", v.get("evenement", "") or ""))
    for sid, c in sorted(doc["chapitres"].items()):
        if c.get("publier") is False or (sections_choisies and sid not in sections_choisies):
            continue
        for champ, (unite, maxi) in limites_rapport().items():
            val = c.get(champ) or ""
            n = len(val.split()) if unite == "mots" else len(val)
            if n > maxi:
                alertes.append(f"chapitre {sid} · {champ} : {n} {unite} (max {maxi}) → « {val} »")
        for champ in ("titre", "youtube_titre"):
            if not c.get(champ):
                alertes.append(f"chapitre {sid} · {champ} vide")
        yt = c.get("youtube_titre") or ""
        if "!" in yt:
            alertes.append(f"chapitre {sid} · youtube_titre : évite le point d'exclamation → « {yt} »")
        if c.get("verset"):
            ok, vrai = bible.verifier_verset(c["verset"], c.get("verset_ref", ""))
            if not ok:
                alertes.append(f"chapitre {sid} · verset différent de la Segond 1910 pour « {c.get('verset_ref', '')} » : "
                               + (f"« {vrai} »" if vrai else "référence introuvable"))
        if c.get("extrait") and not intervalle(c["extrait"]):
            alertes.append(f"chapitre {sid} · extrait illisible « {c['extrait']} » (format MM:SS - MM:SS)")
        mf = (c.get("mot_fort") or "").lower()
        if mf and mf not in (c.get("accroche") or "").lower():
            alertes.append(f"chapitre {sid} · mot_fort « {c['mot_fort']} » absent de l'accroche")
        for champ in CHAMPS_MOTS:
            inconnus = lex.inconnus(str(c.get(champ) or ""))
            if inconnus:
                alertes.append(f"chapitre {sid} · {champ} : mot(s) douteux " + ", ".join(f"« {m} »" for m in inconnus)
                               + f" → « {c.get(champ)} » (data/glossaire.yaml s'il est juste)")
    print("\n".join(alertes) if alertes else "Textes : rien à signaler.")
    return alertes
