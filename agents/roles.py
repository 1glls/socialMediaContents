"""Les rôles des agents locaux : consignes, schéma de réponse, validation. Le code Python les enchaîne.

    Rédacteur  : titre, titre YouTube, texte de miniature, accroche, description, choix d'UNE référence citée
    Monteur    : début réel de l'enseignement, extrait fort d'ouverture, chapitres YouTube (par numéros de phrases)
    Relecteur  : lit la miniature rendue (modèle qui voit les images) : textes visibles, mots douteux, sens, lisibilité
    Rédacteur (miniature) : réécrit seulement le texte d'une miniature refusée par la relecture

Les fonctions `demande_*` construisent le message (le « dossier » du chapitre), les fonctions `valider_*` listent
les erreurs que le modèle doit corriger. Ce que le code sait corriger lui-même (casse, « ! ») n'est pas une erreur.
"""
import re

from .base import Agent

# --------------------------------------------------------------------------- Rédacteur
REGLES_REDACTEUR = """Tu es un créateur de contenu YouTube expérimenté, spécialisé dans l'enseignement chrétien (CMCI / CMFI),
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
- "titre" : précis et concret (pas seulement le nom du grand thème), 55 caractères au plus ;
- n'écris jamais le nom de la série ni « part N » : le code les ajoute devant le titre YouTube ;
- "youtube_titre" : 45 à 90 caractères (clair plutôt que court), une promesse concrète ou une question qui touche la vie du spectateur, mot-clé
  principal au début ; ni nom d'événement, ni point d'exclamation, ni majuscule à chaque mot ;
- "miniature_texte" : 2 ou 3 mots très forts, sans virgule, qui COMPLÈTENT le titre YouTube sans le répéter ;
- "accroche" : 6 mots au plus, tutoiement, tirée d'une idée réelle du passage ; "mot_fort" : son mot le plus fort, recopié tel quel ;
- "verset_ref" : une référence de la liste fournie, la plus liée au propos ; "" seulement si la liste est vide ou
  si aucune n'a de lien avec le propos ;
- "youtube_description" : 2 ou 3 phrases ; la première (moins de 150 caractères) dit ce que le spectateur va recevoir ;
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

SYSTEME_REDACTEUR = REGLES_REDACTEUR + "\n\n" + EXEMPLES_FIXES   # consignes complètes (dossiers, compatibilité)


def systeme_redacteur(regles_apprises=""):
    """Consignes du Rédacteur + règles de style apprises des corrections de l'éditeur (data/style/regles.md).
    Les exemples ne sont plus ici : chaque demande reçoit les vidéos publiées les plus proches du chapitre."""
    if not regles_apprises:
        return REGLES_REDACTEUR
    return (REGLES_REDACTEUR + "\n\nRègles de style de la chaîne, apprises des corrections de l'éditeur (priment sur "
            "les règles générales en cas de doute, sauf les longueurs) :\n" + regles_apprises)


def schema_redacteur(refs, avec_serie=False):
    props = {"titre": {"type": "string"}, "youtube_titre": {"type": "string"}, "miniature_texte": {"type": "string"},
             "accroche": {"type": "string"}, "mot_fort": {"type": "string"},
             "verset_ref": {"type": "string", "enum": list(refs) + [""]},
             "youtube_description": {"type": "string"}}
    if avec_serie:
        props["titre_court_serie"] = {"type": "string"}
    return {"type": "object", "properties": props, "required": list(props)}


def demande_redacteur(theme, description, texte, refs, serie_tete="", exemples=""):
    """`exemples` : bloc d'exemples publiés (montage.apprentissage.bloc_exemples) ; vide = exemples fixes."""
    lignes = [exemples or EXEMPLES_FIXES, "", f"Chapitre : « {theme} ».", f"Résumé : {description}", "",
              "Extrait de la transcription automatique :", f'"""{texte}"""', "",
              "Références bibliques citées par l'orateur : " + (", ".join(refs) if refs else "aucune (verset_ref = \"\")") + "."]
    if serie_tete:
        lignes.append(f'Ajoute "titre_court_serie" : nom court (2 à 4 mots) du grand thème « {serie_tete} », '
                      "pour l'annoncer comme une série.")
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
    if not 3 <= len(titre) <= 60:
        e.append(f"titre : {len(titre)} caractères (entre 3 et 60)")
    if not 30 <= len(yt) <= 90:
        e.append(f"youtube_titre : {len(yt)} caractères (entre 45 et 90)")
    ev = (ctx or {}).get("evenement", "")
    for mot in [m for m in re.split(r"\W+", ev) if len(m) >= 3 and not m.isdigit()]:
        if mot.lower() in yt.lower().split():
            e.append(f"youtube_titre : retire le nom d'événement « {mot} »")
    e += erreurs_miniature(mini, yt)
    acc = d.get("accroche", "").strip()
    if not 1 <= _mots(acc) <= 6:
        e.append(f"accroche : {_mots(acc)} mots (6 au plus)")
    # mot_fort absent de l'accroche : accepté (l'opening n'est alors pas doré) ; signalé dans rapport.md (textes.verifier)
    refs = (ctx or {}).get("refs", [])
    if d.get("verset_ref", "") not in list(refs) + [""]:
        e.append(f"verset_ref « {d.get('verset_ref')} » n'est pas dans la liste : {', '.join(refs) or 'liste vide'}")
    desc = d.get("youtube_description", "").strip()
    premiere = re.split(r"(?<=[.?!])\s", desc, maxsplit=1)[0] if desc else ""
    if not desc:
        e.append("youtube_description vide")
    elif len(premiere) > 160:
        e.append(f"youtube_description : 1re phrase de {len(premiere)} caractères (moins de 150)")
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
    """Règles de forme du texte de miniature (2 ou 3 mots, sans virgule, qui complète le titre YouTube)."""
    e = []
    if "," in mini:
        e.append("miniature_texte : une expression de 2 ou 3 mots, pas une liste")
    if not 1 <= _mots(mini) <= 3:                          # au-delà, c'est une liste de mots, même sans virgule
        e.append(f"miniature_texte : {_mots(mini)} mots (2 ou 3, une expression)")
    elif _norm(mini) and _norm(mini) in _norm(yt):
        e.append("miniature_texte répète le titre YouTube : il doit le compléter")
    return e


def redacteur(client=None):
    return Agent("redacteur", SYSTEME_REDACTEUR, schema_redacteur([]), valider_redacteur, client=client)


# --------------------------------------------------------------------------- Monteur
SYSTEME_MONTEUR = """Tu es monteur vidéo pour une chaîne d'enseignement chrétien. On te donne les phrases françaises
(interprétation) d'un chapitre de prédication, numérotées, avec l'heure MM:SS depuis le début du chapitre.
La transcription automatique contient des fautes. Tu choisis par NUMÉROS de phrases :
- "debut" : la première phrase où l'enseignement commence vraiment (saute louanges, « Alléluia », salutations, annonces,
  phrases coupées) ; 1 si le chapitre commence directement par le sujet ;
- "extrait" : [premier, dernier] : 1 à 3 phrases CONSÉCUTIVES, la déclaration la plus forte du chapitre, compréhensible
  sans contexte, concrète (promesse, révélation, fait marquant, image forte), 6 à 15 secondes ; elle ouvre la vidéo ;
  évite les phrases abîmées par la transcription (mots qui n'existent pas, phrase incohérente) et les phrases qui
  n'ont de sens qu'avec ce qui précède (blague, dialogue d'une histoire) ;
- "chapitres" : 3 à 6 sous-parties dans l'ordre, chacune {"n": numéro de sa première phrase, "titre": 4 à 6 mots} ;
  la première commence à la phrase "debut" ; titres en texte brut, sans Markdown, majuscule au premier mot."""

SCHEMA_MONTEUR = {
    "type": "object",
    "properties": {
        "debut": {"type": "integer"},
        "extrait": {"type": "array", "items": {"type": "integer"}, "minItems": 2, "maxItems": 2},
        "chapitres": {"type": "array", "minItems": 3, "maxItems": 6,
                      "items": {"type": "object", "properties": {"n": {"type": "integer"}, "titre": {"type": "string"}},
                                "required": ["n", "titre"]}},
    },
    "required": ["debut", "extrait", "chapitres"],
}


def numeros_affiches(n, maxi=220):
    """Indices (0-based) des phrases montrées au modèle : toutes, ou une sur `pas` au-delà de `maxi`."""
    return list(range(0, n, max(1, n // maxi)))


def demande_monteur(ph, mmss, maxi=220):
    """ph = [(début relatif, fin relative, texte)] ; numéros = rang réel + 1 (même si on n'en montre qu'une partie)."""
    return "\n".join(f"{i + 1}. [{mmss(ph[i][0])}] {ph[i][2]}" for i in numeros_affiches(len(ph), maxi))


def valider_monteur(d, ph):
    e, n = [], len(ph)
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
        if not 4 <= duree <= 20:
            e.append(f"extrait : {duree:.0f} s (vise 6 à 15 s)")
        if isinstance(debut, int) and a < debut:
            e.append("extrait : choisis-le après le début réel de l'enseignement")
    ch = d.get("chapitres") or []
    if not 3 <= len(ch) <= 6:
        e.append(f"chapitres : {len(ch)} sous-parties (3 à 6)")
    ns = [c.get("n") for c in ch if isinstance(c, dict)]
    if any(not isinstance(x, int) or not 1 <= x <= n for x in ns):
        e.append(f"chapitres : chaque n est un numéro de phrase entre 1 et {n}")
    elif ns != sorted(ns) or len(set(ns)) != len(ns):
        e.append("chapitres : numéros dans l'ordre croissant, sans doublon")
    for c in ch:
        if isinstance(c, dict) and not 2 <= _mots(c.get("titre")) <= 8:
            e.append(f"chapitres : titre « {c.get('titre')} » de 4 à 6 mots")
    return e


def monteur(client=None):
    return Agent("monteur", SYSTEME_MONTEUR, SCHEMA_MONTEUR, valider_monteur, client=client)


# --------------------------------------------------------------------------- Relecteur (miniature rendue)
SYSTEME_RELECTEUR = """Tu relis la miniature d'une vidéo YouTube d'enseignement chrétien francophone, juste avant publication.
Le fond est une image de la vidéo : ses propres textes (bandeau de la retransmission, logos) ne sont pas à juger.
La petite ligne au-dessus (nom de l'événement ou de la série, ex. « CPJ 2026 ») n'est pas à juger non plus.
Tu juges SEULEMENT le GROS texte ajouté par le montage (2 ou 3 mots en capitales) :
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
    return Agent("relecteur", SYSTEME_RELECTEUR, SCHEMA_RELECTEUR, valider_relecteur, client=client)


# --------------------------------------------------------------------------- Rédacteur : nouveau texte de miniature
SCHEMA_MINIATURE = {"type": "object", "properties": {"miniature_texte": {"type": "string"}},
                    "required": ["miniature_texte"]}


def demande_miniature(chapitre, youtube_titre, refuse, probleme):
    """`chapitre` : partie « Chapitre » du dossier de rédaction (thème, résumé, phrases numérotées)."""
    return "\n".join([chapitre.strip(), "",
                      f"Titre YouTube de ce chapitre : « {youtube_titre} ».",
                      f"Texte de miniature refusé à la relecture : « {refuse} » ({probleme}).",
                      'Propose un nouveau "miniature_texte" : 2 ou 3 mots très forts, sans virgule, en français correct, '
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
