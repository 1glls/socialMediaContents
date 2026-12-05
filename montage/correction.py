"""Agent Correcteur : fautes de reconnaissance vocale dans les mots horodatés d'un chapitre (NN/mots.json).

Étape `correction` du montage, juste après `transcription` : tout ce qui suit (début réel, extrait d'ouverture,
dossier de rédaction, sous-titres) lit les mots corrigés.
    1. repérage : mots de la partie française (sous_titres.etiqueter) inconnus du lexique (agents/lexique.py) ;
       « aujourd » + « 'hui » (un mot coupé par Whisper) est relu d'un bloc ;
    2. sans modèle : glossaire (data/glossaire.yaml, rubrique `corrections`), puis accent circonflexe de
       l'orthographe de 1990 absent du dictionnaire classique (« plait » → « plaît », « connait » → « connaît ») ;
    3. Correcteur (modèle local) pour les autres : « corriger » ou « garder » ; le code n'accepte qu'un remplacement de
       mots connus (nombre et ressemblance minimale : data/limites.yaml) qui SONNE comme le mot transcrit : ni
       traduction, ni invention ;
    4. NN/corrections.json garde le résultat ; mots.json n'est jamais modifié, `appliquer` refait le texte corrigé.
Tout est ensuite validé par l'utilisateur (étape `validation`, montage/validation.py) avant les textes et le rendu.

Réglage : sous_titres.correction dans data/montage_chaine.yaml ("local" = glossaire puis agent, "glossaire" = sans
modèle, "non" = rien).
"""
import hashlib
import json
from pathlib import Path

from agents import lexique as L
from agents import roles

from .sous_titres import etiqueter, joindre

AVANT = "'’«\"(“"
APRES = ".,;:?!…»\")”"
ELISIONS = L.ELISIONS


def noyau(mot):
    """(ponctuation avant, mot, ponctuation après) : « 'Félochip. » → ("'", "Félochip", ".")."""
    i, j = 0, len(mot)
    while i < j and mot[i] in AVANT:
        i += 1
    while j > i and mot[j - 1] in APRES:
        j -= 1
    return mot[:i], mot[i:j], mot[j:]


def groupes(mots):
    """[(i, j)] : mots de Whisper qui forment un seul mot écrit (« aujourd » + « 'hui », « miqu' » + « ... »)."""
    out, i = [], 0
    while i < len(mots):
        j = i + 1
        while j < len(mots) and (mots[j]["mot"][:1] in "'’" or mots[j - 1]["mot"][-1:] in "'’"):
            j += 1
        out.append((i, j))
        i = j
    return out


def corriger_mot(coeur, corrections):
    """Forme du glossaire pour `coeur` (« Félochip » → « fellowship », « l'Andosé » → « l'Andoseh ») ou None."""
    n = L.normaliser(coeur)
    if n in corrections:
        return corrections[n]
    for el in ELISIONS:
        if n.startswith(el + "'") and n[len(el) + 1:] in corrections:
            return coeur[:len(el) + 1] + corrections[n[len(el) + 1:]]
    return None


def circonflexe(coeur, lexique):
    """« plait » → « plaît », « connaitre » → « connaître » (un seul i/u qui prend l'accent) ; None sinon."""
    for k, ch in enumerate(coeur):
        if ch in "iu":
            essai = coeur[:k] + {"i": "î", "u": "û"}[ch] + coeur[k + 1:]
            if lexique.connu(essai):
                return essai
    return None


def douteux(mots, lexique, langues=("fr",)):
    """[(i, j, texte)] : blocs de la partie dans `langues` dont un mot est inconnu du lexique."""
    if not mots or lexique is None or not lexique.actif:
        return []
    langue = etiqueter(mots)
    out = []
    for i, j in groupes(mots):
        if langues and not all(langue[k] in langues for k in range(i, j)):
            continue
        texte = joindre([w["mot"] for w in mots[i:j]])
        if lexique.inconnus(noyau(texte)[1]):
            out.append((i, j, texte))
    return out


def contexte(mots, i, j, k=10):
    """Le bloc douteux entre [[ ]], avec `k` mots de chaque côté."""
    gauche = joindre([w["mot"] for w in mots[max(0, i - k):i]])
    droite = joindre([w["mot"] for w in mots[j:j + k]])
    return f"{gauche} [[{noyau(joindre([w['mot'] for w in mots[i:j]]))[1]}]] {droite}".strip()


def signature(mots):
    """Identifie la liste de mots corrigée (corrections.json périmé si mots.json a changé)."""
    if not mots:
        return ""
    return f"{len(mots)}:{mots[0]['start']}:{mots[-1]['end']}"


GARDES = ("repete", "garde", "sans_reponse")       # origines d'un mot inconnu laissé tel quel


# --------------------------------------------------------------------------- passage corrigé à la main (validation)
def jetons(mots, a, b):
    """[(texte, debut, fin)] : les mots affichés de mots[a:b] (séparés par une espace), chacun avec les mots de Whisper
    qu'il recouvre (« qu » + « 'on » → « qu'on » couvre 2 mots ; « ? » précédé d'une espace insécable est à part)."""
    out = []
    for k in range(a, b):
        m = mots[k]["mot"]
        if out and (m[:1] in "'’,.)…-" or out[-1][0].endswith(("'", "’", "(", "-"))):
            t, d, _ = out[-1]
            out[-1] = (t + m, d, k + 1)
        else:
            out.append((m.strip(), k, k + 1))
    return out


def modifications(mots, a, b, texte, mots_max=12):
    """Passage mots[a:b] réécrit par l'utilisateur (`texte`) → [{i, n, avant, apres}] : seuls les mots changés, à la
    façon d'un « diff » mot à mot. Un mot ajouté ou effacé est rattaché à son voisin inchangé (un élément remplace
    toujours au moins un mot de Whisper, dont il garde les horaires)."""
    from difflib import SequenceMatcher
    orig = jetons(mots, a, b)
    neuf = str(texte or "").split()
    if [t for t, _, _ in orig] == neuf:
        return []
    if not orig:
        raise ValueError("passage vide : rien à corriger")
    if not neuf:
        raise ValueError("passage entièrement effacé : corrige-le plutôt mot par mot")
    sm = SequenceMatcher(None, [t for t, _, _ in orig], neuf, autojunk=False)
    blocs = []                                           # [i1, i2, j1, j2] en jetons, non vides des deux côtés
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            continue
        if blocs and blocs[-1][1] >= i1 and blocs[-1][3] >= j1:      # deux changements collés : un seul bloc
            blocs[-1][1], blocs[-1][3] = i2, j2
        else:
            blocs.append([i1, i2, j1, j2])
    for bl in blocs:
        if bl[0] == bl[1] or bl[2] == bl[3]:             # ajout ou effacement : on prend le voisin inchangé
            if bl[0] > 0:
                bl[0] -= 1; bl[2] -= 1
            else:
                bl[1] += 1; bl[3] += 1
    fusion = []
    for bl in blocs:
        if fusion and bl[0] < fusion[-1][1]:
            fusion[-1][1], fusion[-1][3] = max(fusion[-1][1], bl[1]), max(fusion[-1][3], bl[3])
        else:
            fusion.append(bl)
    out = []
    for i1, i2, j1, j2 in fusion:
        i, f = orig[i1][1], orig[i2 - 1][2]
        apres = " ".join(neuf[j1:j2])
        if len(neuf[j1:j2]) > mots_max or i2 - i1 > mots_max:
            raise ValueError(f"« {apres[:60]} » : {mots_max} mots au plus d'un coup (corrige le passage, ne le réécris pas)")
        out.append({"i": i, "n": f - i, "avant": joindre([w["mot"] for w in mots[i:f]]), "apres": apres})
    return out


def corriger(mots, lexique, agent=None, theme="", langues=("fr",), lot=25, cle=""):
    """Mots douteux d'un chapitre : {"signature", "elements": [{i, n, avant, apres, origine, decision}]}.

    origine : "glossaire", "orthographe", "correcteur" (corrigé, `apres` = texte corrigé) ; "repete" (« Rabaka Rabaka »),
    "garde" (le Correcteur dit juste), "sans_reponse" (pas de réponse valable) : `apres` None, mot laissé tel quel.
    decision : None tant que l'utilisateur n'a pas validé (montage/validation.py). `agent` None = sans modèle."""
    elements, a_voir = [], []
    blocs = douteux(mots, lexique, langues)
    repetes = {k for k in range(len(blocs)) for k2 in (k - 1, k + 1)       # « Rabaka Rabaka » : parler en langues,
               if 0 <= k2 < len(blocs) and abs(blocs[k2][0] - blocs[k][0]) <= 2  # chant : jamais « corrigé » par le modèle
               and L.normaliser(noyau(blocs[k2][2])[1]) == L.normaliser(noyau(blocs[k][2])[1])}
    el = lambda i, j, texte, apres, origine: {"i": i, "n": j - i, "avant": texte, "apres": apres, "origine": origine,
                                              "decision": None}
    for k, (i, j, texte) in enumerate(blocs):
        av, coeur, ap = noyau(texte)
        bon, origine = corriger_mot(coeur, lexique.corrections), "glossaire"
        if not bon:
            bon, origine = circonflexe(coeur, lexique), "orthographe"
        if bon:
            elements.append(el(i, j, texte, av + bon + ap, origine))
        elif k in repetes:
            elements.append(el(i, j, texte, None, "repete"))
        else:
            a_voir.append((i, j, texte))
    noms = L.glossaire().get("mots_admis", [])
    seuil = roles.ressemblance_min()                     # data/limites.yaml (correcteur.ressemblance_min)
    for debut in range(0, len(a_voir), lot):
        paquet = a_voir[debut:debut + lot]
        if agent is None:
            elements += [el(i, j, t, None, "sans_reponse") for i, j, t in paquet]
            continue
        coeurs = [noyau(t)[1] for _, _, t in paquet]
        passages = [contexte(mots, i, j) for i, j, _ in paquet]
        d = agent.executer(roles.demande_correcteur(theme, passages, noms, L.notes_pour(" ".join(passages))),
                           {"mots": coeurs, "lexique": lexique}, cle=cle)
        decisions = {it["n"]: it for it in (d or {}).get("corrections", []) if isinstance(it, dict)}
        for k, (i, j, texte) in enumerate(paquet, 1):
            it = decisions.get(k)
            av, coeur, ap = noyau(texte)
            rep = str((it or {}).get("remplacement") or "").strip().strip("[]").strip()
            sur = not lexique.inconnus(rep) and L.ressemblance(coeur, rep) >= seuil
            if it and it.get("decision") == "corriger" and rep and L.normaliser(rep) != L.normaliser(coeur) and sur:
                elements.append(el(i, j, texte, av + rep + ap, "correcteur"))
            else:
                elements.append(el(i, j, texte, None, "garde" if it else "sans_reponse"))
    elements.sort(key=lambda e: e["i"])
    return {"signature": signature(mots), "elements": elements}


def appliquees(resultat):
    """Éléments qui changent le texte : corrigés et non refusés à la validation."""
    return [e for e in (resultat or {}).get("elements", []) if e.get("apres") and e.get("decision") != "refuse"]


def appliquer(mots, resultat):
    """Mots corrigés : chaque bloc corrigé devient un seul mot, du début du premier à la fin du dernier.
    Une correction qui ne correspond plus au texte (mots.json changé) est ignorée."""
    cs = appliquees(resultat)
    if not cs or resultat.get("signature") != signature(mots):
        return mots
    par_i = {c["i"]: c for c in cs}
    out, i = [], 0
    while i < len(mots):
        c = par_i.get(i)
        if c and i + c["n"] <= len(mots) and joindre([w["mot"] for w in mots[i:i + c["n"]]]) == c["avant"]:
            out.append({**mots[i], "end": mots[i + c["n"] - 1]["end"], "mot": c["apres"]})
            i += c["n"]
        else:
            out.append(mots[i])
            i += 1
    return out


def lire(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def ecrire(path, resultat):
    Path(path).write_text(json.dumps(resultat, ensure_ascii=False, indent=1), encoding="utf-8")


def version(resultat):
    """Empreinte des corrections appliquées (sous-titres à refaire si elle change) ; "" sans correction."""
    cs = appliquees(resultat)
    if not cs:
        return ""
    brut = json.dumps([(c["i"], c["apres"]) for c in cs], ensure_ascii=False)
    return hashlib.sha1(brut.encode()).hexdigest()[:12]


def compter(resultat):
    """{"glossaire": 2, "correcteur": 1, "gardes": 3, ...} pour les messages."""
    out = {}
    for e in (resultat or {}).get("elements", []):
        cle = "gardes" if e["origine"] in GARDES else e["origine"]
        out[cle] = out.get(cle, 0) + 1
    return out


def resume(resultat, maxi=8):
    """Message du rapport pour un chapitre, ou "" s'il n'y a rien à signaler."""
    if not resultat:
        return ""
    cs = appliquees(resultat)
    parties = []
    surs = [c for c in cs if c["origine"] in ("glossaire", "orthographe")]
    autres = [c for c in cs if c not in surs]
    if surs:
        parties.append(f"transcription : {len(surs)} mot(s) corrigé(s) par le glossaire et l'orthographe")
    if autres:
        vus = list(dict.fromkeys(f"« {noyau(c['avant'])[1]} » → « {noyau(c['apres'])[1]} »" for c in autres))
        parties.append("corrigés par l'agent Correcteur ou à la main : " + ", ".join(vus[:12])
                       + (", …" if len(vus) > 12 else ""))
    reste = list(dict.fromkeys(noyau(e["avant"])[1] for e in resultat.get("elements", [])
                               if not e.get("apres") or e.get("decision") == "refuse"))
    if reste:
        parties.append("mots inconnus gardés tels quels (au glossaire s'ils sont justes) : "
                       + ", ".join(reste[:maxi]) + (", …" if len(reste) > maxi else ""))
    return " ; ".join(parties)
