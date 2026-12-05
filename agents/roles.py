"""Les rôles des agents locaux : consignes, schéma de réponse, validation. Le code Python les enchaîne.

    Rédacteur  : titre, titre YouTube, texte de miniature, accroche, description, choix d'UNE référence citée
    Monteur    : début réel de l'enseignement, extrait fort d'ouverture, chapitres YouTube (par numéros de phrases)
    Relecteur  : lit la miniature rendue (modèle qui voit les images) : textes visibles, mots douteux, sens, lisibilité
    Rédacteur (miniature) : réécrit seulement le texte d'une miniature refusée par la relecture
    Correcteur : fautes de reconnaissance vocale, mot par mot (montage/correction.py), avant les textes et sous-titres
    Analyste   : pipeline 1, thème, titre court et description d'une section, suite ou non de la précédente

Les fonctions `demande_*` construisent le message (le « dossier » du chapitre), les fonctions `valider_*` listent
les erreurs que le modèle doit corriger. Ce que le code sait corriger lui-même (casse, « ! ») n'est pas une erreur.
"""
import re

from . import limites as LIM
from .base import Agent
from .lexique import ressemblance


def _lim():
    """Limites actuelles (data/limites.yaml, défauts sinon) : relues à chaque appel, un changement vaut tout de suite."""
    return LIM.charger()


def _remplir(texte, **v):
    """Remplace @cle@ par sa valeur (pas de str.format : les consignes contiennent des accolades JSON)."""
    for k, x in v.items():
        texte = texte.replace(f"@{k}@", str(x))
    return texte

# --------------------------------------------------------------------------- Rédacteur
_REGLES_REDACTEUR = """Tu es un créateur de contenu YouTube expérimenté, spécialisé dans l'enseignement chrétien (CMCI / CMFI),
centré sur la foi en Jésus-Christ, Seigneur et Sauveur. Tu prépares la publication d'un chapitre d'une prédication.
Règles :
- texte brut : aucun Markdown (ni **, ni *, ni #), aucun emoji, pas de guillemets autour d'un titre ;
- tout en français correct ; chaque champ et chaque phrase commence par une majuscule ; majuscule aussi aux noms
  propres et aux noms divins (Dieu, Jésus, Christ, Seigneur, Éternel, Saint-Esprit), nulle part ailleurs ;
- tutoiement dans TOUS les champs (tu, ton, ta, découvre, apprends) ; jamais vous, votre, vos, découvrez, apprenez ;
- la transcription automatique contient des fautes : ne recopie jamais un mot douteux, reformule ;
- n'invente aucun fait : chaque titre et chaque phrase reprend une idée réellement dite dans le passage ;
- titres : pars d'une image, d'un témoignage, d'un chiffre ou d'une phrase marquante DITE par l'orateur, plutôt que
  d'une formule générale (« comment… », « l'importance de… ») ; un chiffre seulement s'il est dit dans l'extrait ;
- "titre" : précis et concret (pas seulement le nom du grand thème), @titre@ caractères au plus ;
- n'écris jamais le nom de la série ni « part N » : le code les ajoute devant le titre YouTube ;
- "youtube_titre" : @yt@ (clair plutôt que court), une promesse concrète ou une question qui touche la vie du spectateur, mot-clé
  principal au début ; ni nom d'événement, ni point d'exclamation, ni majuscule à chaque mot ;
- "miniature_texte" : @mini@ très forts, sans virgule, qui COMPLÈTENT le titre YouTube sans le répéter ;
- "accroche" : @accroche@ mots au plus, tutoiement, tirée d'une idée réelle du passage ; "mot_fort" : son mot le plus fort, recopié tel quel ;
- "verset_ref" : une référence de la liste fournie, la plus liée au propos ; "" seulement si la liste est vide ou
  si aucune n'a de lien avec le propos ;
- "youtube_description" : 2 ou 3 phrases ; la première (@phrase1@ caractères au plus) dit ce que le spectateur va recevoir ;
  ne commence pas par « Découvre comment » : ouvre sur une question, un fait ou une image concrète du passage ;
  sans hashtags, sans nom d'événement."""

EXEMPLES_FIXES = """Exemples de textes publiés (style à suivre, sujets différents du tien) :
- titre « 2014 : une saison de miracles » ; youtube_titre « Plus de 30 résurrections : se souvenir des miracles de Dieu » ;
  miniature_texte « 30 résurrections » ; accroche « Dieu ressuscite encore les morts ».
- titre « Saisons de résurrection, saisons de travail » ; youtube_titre « Brisé puis relevé : 25 ans sans tomber
  malade » ; miniature_texte « Relevé par Dieu » ; accroche « Dieu relève ceux qui sont brisés ».
- titre « La chèvre qui voulait devenir un lion » ; youtube_titre « La chèvre qui voulait devenir lion : es-tu
  vraiment chrétien ? » ; miniature_texte « Chèvre ou lion ? » ; youtube_description « Une chèvre, fatiguée que
  personne ne la craigne, apprend à porter une crinière, à rugir et à manger comme un lion. Que se passe-t-il quand
  elle rejoint enfin les lions ? Une fable pleine d'humour pour comprendre ce qui fait vraiment un chrétien. »"""

def regles_redacteur(lim=None):
    """Consignes du Rédacteur, avec les limites actuelles (agents/limites.py)."""
    lim = lim or _lim()
    yt, mini = lim["redacteur.youtube_titre_car"], lim["redacteur.miniature_mots"]
    return _remplir(_REGLES_REDACTEUR, titre=lim["redacteur.titre_car_max"], yt=LIM.intervalle(*yt, "caractères"),
                    mini=LIM.intervalle(*mini, "mots"), accroche=lim["redacteur.accroche_mots_max"],
                    phrase1=lim["redacteur.description_phrase1_car_max"])


def systeme_redacteur(regles_apprises=""):
    """Consignes du Rédacteur + règles de style apprises des corrections de l'éditeur (data/style/regles.md).
    Les exemples ne sont plus ici : chaque demande reçoit les vidéos publiées les plus proches du chapitre."""
    if not regles_apprises:
        return regles_redacteur()
    return (regles_redacteur() + "\n\nRègles de style de la chaîne, apprises des corrections de l'éditeur (priment sur "
            "les règles générales en cas de doute, sauf les longueurs) :\n" + regles_apprises)


def schema_redacteur(refs, avec_serie=False):
    props = {"titre": {"type": "string"}, "youtube_titre": {"type": "string"}, "miniature_texte": {"type": "string"},
             "accroche": {"type": "string"}, "mot_fort": {"type": "string"},
             "verset_ref": {"type": "string", "enum": list(refs) + [""]},
             "youtube_description": {"type": "string"}}
    if avec_serie:
        props["titre_court_serie"] = {"type": "string"}
    return {"type": "object", "properties": props, "required": list(props)}


def demande_redacteur(theme, description, texte, refs, serie_tete="", exemples="", notes=""):
    """`exemples` : bloc d'exemples publiés (montage.apprentissage.bloc_exemples) ; vide = exemples fixes.
    `notes` : sens de mots propres à la chaîne (agents.lexique.notes_pour)."""
    lignes = [exemples or EXEMPLES_FIXES, "", f"Chapitre : « {theme} ».", f"Résumé : {description}", "",
              "Extrait de la transcription automatique :", f'"""{texte}"""', "",
              "Références bibliques citées par l'orateur : " + (", ".join(refs) if refs else "aucune (verset_ref = \"\")") + "."]
    if serie_tete:
        lignes.append(f'Ajoute "titre_court_serie" : nom court (2 à 4 mots) du grand thème « {serie_tete} », '
                      "pour l'annoncer comme une série.")
    if notes:
        lignes += ["", notes]
    return "\n".join(lignes)


def _mots(t):
    return len((t or "").split())


def _norm(t):
    return re.sub(r"[^\w]+", " ", (t or "").lower()).strip()


RE_VOUS = re.compile(r"\b(vous|votre|vos|découvrez|apprenez|priez|gagnez|venez|écoutez|regardez|suivez)\b", re.I)


def valider_redacteur(d, ctx):
    """ctx : {"refs": [...], "evenement": "CPJ 2026", "serie": bool}."""
    e = []
    titre, yt, mini = d.get("titre", "").strip(), d.get("youtube_titre", "").strip(), d.get("miniature_texte", "").strip()
    for champ in ("titre", "youtube_titre", "miniature_texte", "accroche", "youtube_description"):
        m = RE_VOUS.search(d.get(champ, "") or "")
        if m:
            e.append(f"{champ} : « {m.group(0)} » → tutoie le spectateur (tu, ton, ta, découvre...)")
    for champ in ("titre", "youtube_titre"):
        if re.search(r"[#|]", d.get(champ, "") or ""):
            e.append(f"{champ} : ni hashtag ni « | »")
    lim = _lim()
    tmax, (ymin, ymax) = lim["redacteur.titre_car_max"], lim["redacteur.youtube_titre_car"]
    if not 3 <= len(titre) <= tmax:
        e.append(f"titre : {len(titre)} caractères ({tmax} au plus)")
    if not ymin <= len(yt) <= ymax:
        e.append(f"youtube_titre : {len(yt)} caractères (entre {ymin} et {ymax})")
    ev = (ctx or {}).get("evenement", "")
    for mot in [m for m in re.split(r"\W+", ev) if len(m) >= 3 and not m.isdigit()]:
        if mot.lower() in yt.lower().split():
            e.append(f"youtube_titre : retire le nom d'événement « {mot} »")
    e += erreurs_miniature(mini, yt)
    acc = d.get("accroche", "").strip()
    amax = lim["redacteur.accroche_mots_max"]
    if not 1 <= _mots(acc) <= amax:
        e.append(f"accroche : {_mots(acc)} mots ({amax} au plus)")
    # mot_fort absent de l'accroche : accepté (l'opening n'est alors pas doré) ; signalé dans rapport.md (textes.verifier)
    refs = (ctx or {}).get("refs", [])
    if d.get("verset_ref", "") not in list(refs) + [""]:
        e.append(f"verset_ref « {d.get('verset_ref')} » n'est pas dans la liste : {', '.join(refs) or 'liste vide'}")
    desc = d.get("youtube_description", "").strip()
    premiere = re.split(r"(?<=[.?!])\s", desc, maxsplit=1)[0] if desc else ""
    if not desc:
        e.append("youtube_description vide")
    elif len(premiere) > lim["redacteur.description_phrase1_car_max"]:
        e.append(f"youtube_description : 1re phrase de {len(premiere)} caractères "
                 f"({lim['redacteur.description_phrase1_car_max']} au plus)")
    if (ctx or {}).get("serie") and not 1 <= _mots(d.get("titre_court_serie", "")) <= 5:
        e.append("titre_court_serie : 2 à 4 mots")
    return e + erreurs_mots(d, (ctx or {}).get("lexique"))


# Textes affichés à l'image ou en titre : aucun mot inconnu du lexique (agents/lexique.py) n'y est accepté.
CHAMPS_AFFICHES = ("titre", "youtube_titre", "miniature_texte", "accroche", "mot_fort", "titre_court_serie")


def erreurs_mots(d, lexique, champs=CHAMPS_AFFICHES):
    """Mots inconnus (faute de transcription, mot inventé) des champs affichés ; [] sans lexique."""
    if lexique is None:
        return []
    e = []
    for champ in champs:
        inconnus = lexique.inconnus(str(d.get(champ) or ""))
        if inconnus:
            e.append(lexique.message(champ, inconnus))
    return e


def erreurs_miniature(mini, yt):
    """Règles de forme du texte de miniature (nombre de mots des limites, sans virgule, qui complète le titre YouTube)."""
    e = []
    a, b = _lim()["redacteur.miniature_mots"]
    if "," in mini:
        e.append(f"miniature_texte : une expression de {LIM.intervalle(a, b, 'mots')}, pas une liste")
    if not a <= _mots(mini) <= b:                          # au-delà, c'est une liste de mots, même sans virgule
        e.append(f"miniature_texte : {_mots(mini)} mots ({LIM.intervalle(a, b, 'mots')}, une expression)")
    elif _norm(mini) and _norm(mini) in _norm(yt):
        e.append("miniature_texte répète le titre YouTube : il doit le compléter")
    return e


def redacteur(client=None):
    return Agent("redacteur", regles_redacteur() + "\n\n" + EXEMPLES_FIXES, schema_redacteur([]), valider_redacteur,
                 client=client)


# --------------------------------------------------------------------------- Monteur
_SYSTEME_MONTEUR = """Tu es monteur vidéo pour une chaîne d'enseignement chrétien. On te donne les phrases françaises
(interprétation) d'un chapitre de prédication, numérotées, avec l'heure MM:SS depuis le début du chapitre.
La transcription automatique contient des fautes. Tu choisis par NUMÉROS de phrases :
- "debut" : la première phrase où l'enseignement commence vraiment (saute louanges, « Alléluia », salutations, annonces,
  phrases coupées) ; 1 si le chapitre commence directement par le sujet ;
- "extrait" : [premier, dernier] : 1 à 3 phrases CONSÉCUTIVES, la déclaration la plus forte du chapitre, compréhensible
  sans contexte, concrète (promesse, révélation, fait marquant, image forte), @extrait@ secondes ; elle ouvre la vidéo ;
  évite les phrases abîmées par la transcription (mots qui n'existent pas, phrase incohérente) et les phrases qui
  n'ont de sens qu'avec ce qui précède (blague, dialogue d'une histoire) ;
- "chapitres" : @parties@ sous-parties dans l'ordre, chacune {"n": numéro de sa première phrase, "titre": @mots@ mots} ;
  la première commence à la phrase "debut" ; titres en texte brut, sans Markdown, majuscule au premier mot."""

def systeme_monteur(lim=None):
    """Consignes du Monteur, avec les limites actuelles (agents/limites.py)."""
    lim = lim or _lim()
    (ea, eb), (pa, pb), (ma, mb) = lim["monteur.extrait_s"], lim["monteur.sous_parties"], lim["monteur.sous_partie_mots"]
    return _remplir(_SYSTEME_MONTEUR, extrait=f"{ea} à {eb}", parties=f"{pa} à {pb}" if pa != pb else pa,
                    mots=f"{ma} à {mb}" if ma != mb else ma)


def schema_monteur(lim=None):
    lim = lim or _lim()
    pa, pb = lim["monteur.sous_parties"]
    return {
        "type": "object",
        "properties": {
            "debut": {"type": "integer"},
            "extrait": {"type": "array", "items": {"type": "integer"}, "minItems": 2, "maxItems": 2},
            "chapitres": {"type": "array", "minItems": pa, "maxItems": pb,
                          "items": {"type": "object", "properties": {"n": {"type": "integer"}, "titre": {"type": "string"}},
                                    "required": ["n", "titre"]}},
        },
        "required": ["debut", "extrait", "chapitres"],
    }


SCHEMA_MONTEUR = schema_monteur(LIM.defauts())          # valeurs par défaut (bancs d'essai, compatibilité)


def numeros_affiches(n, maxi=220):
    """Indices (0-based) des phrases montrées au modèle : toutes, ou une sur `pas` au-delà de `maxi`."""
    return list(range(0, n, max(1, n // maxi)))


def demande_monteur(ph, mmss, maxi=220):
    """ph = [(début relatif, fin relative, texte)] ; numéros = rang réel + 1 (même si on n'en montre qu'une partie)."""
    return "\n".join(f"{i + 1}. [{mmss(ph[i][0])}] {ph[i][2]}" for i in numeros_affiches(len(ph), maxi))


def valider_monteur(d, ph):
    """L'extrait est accepté un peu au-delà des limites (le code le recale ensuite dans ses bornes)."""
    e, n = [], len(ph)
    lim = _lim()
    (ea, eb), (pa, pb), (ma, mb) = lim["monteur.extrait_s"], lim["monteur.sous_parties"], lim["monteur.sous_partie_mots"]
    debut = d.get("debut")
    if not isinstance(debut, int) or not 1 <= debut <= n:
        e.append(f"debut doit être un numéro de phrase entre 1 et {n}")
    ex = d.get("extrait") or []
    if len(ex) != 2 or not all(isinstance(x, int) and 1 <= x <= n for x in ex):
        e.append(f"extrait doit être [premier, dernier] avec des numéros entre 1 et {n}")
    else:
        a, b = sorted(ex)
        if b - a > 3:
            e.append("extrait : 1 à 3 phrases consécutives seulement")
        duree = ph[b - 1][1] - ph[a - 1][0]
        if not max(1, ea - 2) <= duree <= eb + 4:
            e.append(f"extrait : {duree:.0f} s (vise {ea} à {eb} s)")
        if isinstance(debut, int) and a < debut:
            e.append("extrait : choisis-le après le début réel de l'enseignement")
    ch = d.get("chapitres") or []
    if not pa <= len(ch) <= pb:
        e.append(f"chapitres : {len(ch)} sous-parties ({pa} à {pb})")
    ns = [c.get("n") for c in ch if isinstance(c, dict)]
    if any(not isinstance(x, int) or not 1 <= x <= n for x in ns):
        e.append(f"chapitres : chaque n est un numéro de phrase entre 1 et {n}")
    elif ns != sorted(ns) or len(set(ns)) != len(ns):
        e.append("chapitres : numéros dans l'ordre croissant, sans doublon")
    for c in ch:
        if isinstance(c, dict) and not ma <= _mots(c.get("titre")) <= mb:
            e.append(f"chapitres : titre « {c.get('titre')} » de {ma} à {mb} mots")
    return e


def monteur(client=None):
    return Agent("monteur", systeme_monteur(), schema_monteur(), valider_monteur, client=client)


# --------------------------------------------------------------------------- Relecteur (miniature rendue)
_SYSTEME_RELECTEUR = """Tu relis la miniature d'une vidéo YouTube d'enseignement chrétien francophone, juste avant publication.
Le fond est une image de la vidéo : ses propres textes (bandeau de la retransmission, logos) ne sont pas à juger.
La petite ligne au-dessus (nom de l'événement ou de la série, ex. « CPJ 2026 ») n'est pas à juger non plus.
Tu juges SEULEMENT le GROS texte ajouté par le montage (@mini@ en capitales) :
- "textes" : recopie exactement chaque texte visible, du plus gros au plus petit ;
- "mots_douteux" : les mots du gros texte qui n'existent pas en français (faute de reconnaissance vocale, mot inventé,
  mot mal orthographié) ; [] s'il n'y en a pas ;
- "sens_clair" : false seulement si le gros texte est incompréhensible ou absurde ; une expression courte, forte ou
  imagée, qui complète le titre, a un sens clair (true) ;
- "lisible" : true si le gros texte est entièrement visible et lisible (ni coupé, ni caché, contraste suffisant) ;
- "probleme" : en une phrase, ce qui ne va pas dans le gros texte ; "" si tout va bien."""

SCHEMA_RELECTEUR = {
    "type": "object",
    "properties": {"textes": {"type": "array", "items": {"type": "string"}},
                   "mots_douteux": {"type": "array", "items": {"type": "string"}},
                   "sens_clair": {"type": "boolean"}, "lisible": {"type": "boolean"}, "probleme": {"type": "string"}},
    "required": ["textes", "mots_douteux", "sens_clair", "lisible", "probleme"],
}


def demande_relecteur(texte, surtitre="", youtube_titre=""):
    lignes = [f"Texte prévu en gros sur la miniature : « {texte} »."]
    if surtitre:
        lignes.append(f"Petite ligne prévue au-dessus : « {surtitre} ».")
    if youtube_titre:
        lignes.append(f"Titre YouTube affiché à côté de la miniature : « {youtube_titre} ».")
    lignes.append("Relis l'image jointe.")
    return "\n".join(lignes)


def valider_relecteur(d, ctx=None):
    e = []
    for champ in ("textes", "mots_douteux"):
        if not isinstance(d.get(champ), list):
            e.append(f"{champ} doit être une liste de textes")
    for champ in ("sens_clair", "lisible"):
        if not isinstance(d.get(champ), bool):
            e.append(f"{champ} doit valoir true ou false")
    if not isinstance(d.get("textes"), list) or not d.get("textes"):
        e.append("textes : recopie au moins le gros texte de la miniature")
    return e


def relecteur(client=None):
    return Agent("relecteur", systeme_relecteur(), SCHEMA_RELECTEUR, valider_relecteur, client=client)


def systeme_relecteur():
    return _remplir(_SYSTEME_RELECTEUR, mini=LIM.intervalle(*_lim()["redacteur.miniature_mots"], "mots"))



# --------------------------------------------------------------------------- Rédacteur : nouveau texte de miniature
SCHEMA_MINIATURE = {"type": "object", "properties": {"miniature_texte": {"type": "string"}},
                    "required": ["miniature_texte"]}


def demande_miniature(chapitre, youtube_titre, refuse, probleme):
    """`chapitre` : partie « Chapitre » du dossier de rédaction (thème, résumé, phrases numérotées)."""
    return "\n".join([chapitre.strip(), "",
                      f"Titre YouTube de ce chapitre : « {youtube_titre} ».",
                      f"Texte de miniature refusé à la relecture : « {refuse} » ({probleme}).",
                      f'Propose un nouveau "miniature_texte" : {LIM.intervalle(*_lim()["redacteur.miniature_mots"], "mots")} '
                      'très forts, sans virgule, en français correct, '
                      "tirés d'une idée réellement dite dans le passage, qui complètent le titre YouTube sans le répéter. "
                      "Ne recopie aucun mot douteux de la transcription automatique.",
                      'Réponds par un objet JSON : {"miniature_texte": "..."}.'])


def valider_miniature(d, ctx):
    """ctx : {"youtube_titre": ..., "refuses": [...], "lexique": Lexique ou None}."""
    ctx = ctx or {}
    mini = str(d.get("miniature_texte") or "").strip()
    e = erreurs_miniature(mini, ctx.get("youtube_titre", ""))
    if _norm(mini) in {_norm(r) for r in ctx.get("refuses", [])}:
        e.append("miniature_texte : ce texte vient d'être refusé, propose autre chose")
    m = RE_VOUS.search(mini)
    if m:
        e.append(f"miniature_texte : « {m.group(0)} » → tutoie le spectateur")
    return e + erreurs_mots(d, ctx.get("lexique"), ("miniature_texte",))


def redacteur_miniature(systeme, client=None):
    return Agent("redacteur", systeme, SCHEMA_MINIATURE, valider_miniature, client=client)


# --------------------------------------------------------------------------- Correcteur (transcription)
_SYSTEME_CORRECTEUR = """Tu corriges les fautes de la reconnaissance vocale automatique (Whisper) dans la transcription
française d'une prédication chrétienne (CMCI / CMFI). On te donne des passages numérotés ; dans chacun, UN mot douteux
est entre [[ ]] : il n'est pas dans le dictionnaire. Pour CHAQUE passage, une décision :
- "corriger" : le mot est une faute (mot mal entendu, mal orthographié, mot anglais ou nom propre mal transcrit) ;
  "remplacement" = le mot ou l'expression juste (@mots@), en français correct, tel qu'il doit s'écrire à cette
  place (accords, majuscule d'un nom propre), sans la ponctuation qui l'entoure ;
- "garder" : le mot est juste (nom propre, mot étranger vraiment prononcé, sigle) ; "remplacement" = "".
Tu ne réécris jamais la phrase : seulement le mot entre [[ ]]. Le remplacement doit SONNER comme le mot transcrit
(faute d'écoute ou d'orthographe) : jamais de traduction ni de synonyme. Un mot anglais vraiment prononcé se garde
(sauf s'il a un équivalent français presque identique : chameleon → caméléon). Un mot d'une langue inconnue (parler en
langues, chant, mot répété comme « Rabaka Rabaka »), un nom de personne ou de lieu local, un mot expliqué dans les
notes de l'éditeur : "garder".
Les noms bibliques s'écrivent comme dans la Bible Segond 1910 (Ésaïe, Élie, Béthanie). N'invente pas : dans le doute,
"garder"."""

SCHEMA_CORRECTEUR = {
    "type": "object",
    "properties": {"corrections": {"type": "array", "items": {
        "type": "object",
        "properties": {"n": {"type": "integer"}, "decision": {"type": "string", "enum": ["corriger", "garder"]},
                       "remplacement": {"type": "string"}},
        "required": ["n", "decision", "remplacement"]}}},
    "required": ["corrections"],
}


def demande_correcteur(theme, passages, noms=(), notes=""):
    """`passages` : textes avec le mot douteux entre [[ ]], dans l'ordre ; `noms` : noms propres de la chaîne ;
    `notes` : sens de mots propres à la chaîne (un mot expliqué par une note est juste : "garder")."""
    lignes = [f"Chapitre : « {theme} »." if theme else ""]
    if noms:
        lignes.append("Noms propres de la chaîne (orthographe juste) : " + ", ".join(noms) + ".")
    if notes:
        lignes.append(notes)
    lignes += ["", "Passages :"] + [f"{i}. {p}" for i, p in enumerate(passages, 1)]
    lignes.append(f'\nRéponds pour les {len(passages)} passages : {{"corrections": [{{"n": 1, "decision": "...", '
                  '"remplacement": "..."}, ...]}.')
    return "\n".join(l for l in lignes if l is not None)


RESSEMBLANCE_MIN = LIM.defauts()["correcteur.ressemblance_min"]   # défaut ; valeur réglable : ressemblance_min()


def ressemblance_min():
    """« crabeau » → « crapaud » 0,71 accepté ; « Rabaka » → « Rabbi » 0,55 refusé (avec le défaut 0,6)."""
    return _lim()["correcteur.ressemblance_min"]


def systeme_correcteur():
    m = _lim()["correcteur.remplacement_mots_max"]
    return _remplir(_SYSTEME_CORRECTEUR, mots=f"1 à {m} mots" if m > 1 else "1 mot")


def valider_correcteur(d, ctx):
    """ctx : {"mots": [mot douteux de chaque passage], "lexique": Lexique ou None}. Un remplacement doit ressembler
    au mot transcrit (faute d'écoute ou d'orthographe) : ni traduction (« rainbow » → « arc-en-ciel »), ni invention."""
    ctx = ctx or {}
    mots = ctx.get("mots", [])
    lex = ctx.get("lexique")
    lim = _lim()
    items = d.get("corrections")
    if not isinstance(items, list):
        return ["corrections doit être une liste"]
    e, vus = [], set()
    for it in items:
        if not isinstance(it, dict) or not isinstance(it.get("n"), int) or not 1 <= it["n"] <= len(mots):
            e.append(f"chaque élément a un n entre 1 et {len(mots)}")
            continue
        n = it["n"]
        if n in vus:
            e.append(f"n°{n} : une seule décision par passage")
        vus.add(n)
        if it.get("decision") != "corriger":
            continue
        rep = str(it.get("remplacement") or "").strip()
        if not rep:
            e.append(f"n°{n} : remplacement vide (ou decision \"garder\")")
        elif _mots(rep) > lim["correcteur.remplacement_mots_max"]:
            e.append(f"n°{n} : remplacement de {_mots(rep)} mots ({lim['correcteur.remplacement_mots_max']} au plus) : "
                     "ne réécris pas la phrase")
        elif lex is not None and lex.inconnus(rep):
            e.append(f"n°{n} : « {rep} » n'est pas un mot connu non plus : propose l'orthographe juste ou \"garder\"")
        elif ressemblance(mots[n - 1], rep) < lim["correcteur.ressemblance_min"]:
            e.append(f"n°{n} : « {rep} » ne sonne pas comme « {mots[n - 1]} » : corrige seulement une faute d'écoute "
                     "ou d'orthographe, sinon \"garder\"")
    manquants = [str(i) for i in range(1, len(mots) + 1) if i not in vus]
    if manquants:
        e.append("il manque une décision pour les passages " + ", ".join(manquants))
    return e


def correcteur(client=None):
    return Agent("correcteur", systeme_correcteur(), SCHEMA_CORRECTEUR, valider_correcteur, client=client)


# --------------------------------------------------------------------------- Analyste (pipeline 1)
_SYSTEME_ANALYSTE = """Tu structures la transcription d'un enregistrement (enseignement, prédication ou réunion chrétienne)
en grandes sections thématiques. Chaque section dure plusieurs minutes : le thème exprime l'idée centrale de TOUTE la
section, pas un détail. La transcription automatique contient des fautes : ne recopie jamais un mot douteux, reformule.
Règles :
- "theme" : UNE phrase complète et compréhensible (@theme@), qui énonce l'idée centrale de la section ; pas de
  liste de mots-clés, pas de titre télégraphique, pas de numérotation ;
- "titre_court" : titre de chapitre YouTube, concret et propre à CETTE section (ce qui la distingue des autres),
  différent des titres précédents, sans numérotation, sans guillemets, sans point final ;
- "description" : résumé de @desc@ : idées principales, arguments, exemples et références (textes bibliques,
  personnes, chiffres) effectivement cités ; n'invente rien qui ne soit pas dans le texte ;
- "suite_de" : le numéro de la section précédente UNIQUEMENT si celle-ci poursuit sans rupture son sujet précis (la
  même idée se prolonge) ; sinon 0. Un sujet voisin, un même thème général (foi, réveil, Saint-Esprit...) ou le retour à
  une idée évoquée plus tôt ne sont PAS une suite. Dans le doute : 0.
Texte brut dans tous les champs : aucun Markdown (ni **, ni *, ni #), aucun emoji ; majuscule au premier mot, aux noms
propres et aux noms divins (Dieu, Jésus, Christ, Saint-Esprit), nulle part ailleurs."""

SCHEMA_ANALYSTE = {
    "type": "object",
    "properties": {"theme": {"type": "string"}, "titre_court": {"type": "string"},
                   "description": {"type": "string"}, "suite_de": {"type": "integer"}},
    "required": ["theme", "titre_court", "description", "suite_de"],
}


def systeme_analyste(lim=None):
    """Consignes de l'Analyste, avec les limites actuelles (agents/limites.py)."""
    lim = lim or _lim()
    return _remplir(_SYSTEME_ANALYSTE, theme=LIM.intervalle(*lim["analyste.theme_mots"], "mots"),
                    desc=LIM.intervalle(*lim["analyste.description_phrases"], "phrases"))


def demande_analyste(texte, titres_avant, k, n, minutes, langue="français", titre_max=None, glossaire="", notes=""):
    """`titres_avant` : thèmes des sections déjà rédigées (les 8 derniers sont montrés) ; `notes` : sens de mots
    propres à la chaîne (agents.lexique.notes_pour)."""
    debut = max(0, len(titres_avant) - 8)
    prec = "\n".join(f"{j + 1}. {titres_avant[j]}" for j in range(debut, len(titres_avant))) \
        or "(aucune : c'est le début de l'enregistrement)"
    p = len(titres_avant)
    titre_max = titre_max or _lim()["analyste.titre_court_car_max"]
    suite = (f'"suite_de" : {p} seulement si cette section poursuit sans rupture le sujet précis de la section {p} ; sinon 0.'
             if p else '"suite_de" : 0 (première section).')
    return "\n".join([
        f"Section à analyser : n°{k} sur environ {n} (durée : {minutes} min). Langue des réponses : {langue}.",
        *([f"Termes et noms à orthographier ainsi : {glossaire}"] if glossaire.strip() else []),
        *([notes] if notes else []),
        "Thèmes des sections précédentes :", prec, "",
        "TRANSCRIPTION (reconnaissance vocale automatique, avec d'éventuelles erreurs) :", "<<<", texte, ">>>", "",
        f'"titre_court" : {titre_max} caractères au plus (compte-les). {suite}',
        'Réponds par un objet JSON : {"theme": "...", "titre_court": "...", "description": "...", "suite_de": 0}.'])


RE_MARKDOWN = re.compile(r"\*\*|^\s*#|`|^\s*[-*] ", re.M)
RE_NUMERO = re.compile(r"^\s*(\d+|[IVXLC]+)\s*[.):–-]\s")


def _phrases(t):
    return [p for p in re.split(r"(?<=[.?!…])\s+", (t or "").strip()) if len(p.split()) >= 3]


def valider_analyste(d, ctx):
    """ctx : {"p": numéro de la section précédente (0 = aucune), "titres": titres courts déjà pris,
    "titre_max": 45, "lexique": Lexique ou None}."""
    ctx = ctx or {}
    e = []
    theme, titre = str(d.get("theme") or "").strip(), str(d.get("titre_court") or "").strip()
    desc = str(d.get("description") or "").strip()
    for champ, val in (("theme", theme), ("titre_court", titre), ("description", desc)):
        if RE_MARKDOWN.search(val):
            e.append(f"{champ} : texte brut, sans Markdown")
    lim = _lim()
    (ta, tb), (da, db) = lim["analyste.theme_mots"], lim["analyste.description_phrases"]
    if not ta <= _mots(theme) <= tb:
        e.append(f"theme : {_mots(theme)} mots (une phrase de {ta} à {tb} mots)")
    elif len(_phrases(theme)) > 1:
        e.append("theme : une seule phrase")
    maxi = ctx.get("titre_max") or lim["analyste.titre_court_car_max"]
    if not 3 <= len(titre.rstrip(". ")) <= maxi:
        e.append(f"titre_court : {len(titre)} caractères ({maxi} au plus)")
    if RE_NUMERO.match(titre):
        e.append("titre_court : sans numérotation")
    if _norm(titre) and _norm(titre) in {_norm(t) for t in ctx.get("titres", [])}:
        e.append(f"titre_court « {titre} » déjà pris par une section précédente : dis ce qui distingue celle-ci")
    if not da <= len(_phrases(desc)) <= db:
        e.append(f"description : {len(_phrases(desc))} phrase(s) ({da} à {db})")
    sd, p = d.get("suite_de"), ctx.get("p", 0)
    if not isinstance(sd, int) or sd not in ({0, p} if p else {0}):
        e.append(f"suite_de : {p} ou 0" if p else "suite_de : 0 (première section)")
    return e + erreurs_mots(d, ctx.get("lexique"), ("theme", "titre_court"))


def analyste(client=None):
    return Agent("analyste", systeme_analyste(), SCHEMA_ANALYSTE, valider_analyste, client=client)
