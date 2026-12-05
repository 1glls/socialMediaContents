"""Validation manuelle avant le rendu : thèmes de l'Analyste et mots douteux de la transcription, chapitre par chapitre.

Étape `validation` du montage (après `correction`, avant `series` et `textes`) : tant qu'un chapitre à monter n'est pas
validé, le montage s'arrête (AttenteValidation, code de sortie 3) ; le traitement de l'interface passe « À valider » et
reprend tout seul quand le dernier chapitre est validé (page Validation de la fiche vidéo, utilisable sur le téléphone).

Ce qui est validé :
  - le thème, le titre court et la description du chapitre (sections.json, écrits par l'Analyste du pipeline 1) ;
  - chaque élément de NN/corrections.json : correction (glossaire, orthographe, Correcteur) acceptée, refusée ou
    remplacée par la tienne ; mot inconnu gardé tel quel ou corrigé à la main. Un élément validé n'est plus recalculé ;
  - le passage autour de chaque mot douteux, que l'utilisateur peut réécrire (fautes que le lexique ne voit pas :
    mot connu mais faux) : chaque mot changé devient un élément d'origine "main" (corrections_contexte).
État : outputs/<video>/validation.json ({"demandes": [chapitres à valider], "chapitres": {"3": {"valide": horodatage}}}).
"""
import json
import time
from pathlib import Path

from decoupage.utils import fmt_clock

from agents import lexique as L

from . import correction as C
from .sous_titres import joindre

FICHIER = "validation.json"
CODE_ATTENTE = 3                     # code de sortie de `python -m montage` en attente de validation
MOTS_CONTEXTE = 14                   # mots montrés de chaque côté d'un mot douteux
def titre_max():
    """Longueur maximale du titre court (data/limites.yaml : analyste.titre_court_car_max)."""
    from agents import limites
    return limites.charger()["analyste.titre_court_car_max"]


class AttenteValidation(Exception):
    """Des chapitres attendent la validation de l'utilisateur : le montage s'arrête avant les textes et le rendu."""


def lire(video_dir):
    try:
        d = json.loads((Path(video_dir) / FICHIER).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def ecrire(video_dir, etat):
    p = Path(video_dir) / FICHIER
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(etat, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def valide(etat, sid):
    return bool((etat.get("chapitres") or {}).get(str(sid), {}).get("valide"))


def demander(video_dir, ids):
    """Note les chapitres `ids` comme à valider ; renvoie ceux qui ne le sont pas encore."""
    etat = lire(video_dir)
    etat["demandes"] = sorted(set(etat.get("demandes") or []) | {int(i) for i in ids})
    reste = [int(i) for i in ids if not valide(etat, i)]
    if reste:
        etat["demande_le"] = time.time()
    ecrire(video_dir, etat)
    return reste


def restants(video_dir):
    etat = lire(video_dir)
    return [i for i in etat.get("demandes") or [] if not valide(etat, i)]


# --------------------------------------------------------------------------- contenu montré à l'utilisateur
def element(mots, e, k=MOTS_CONTEXTE):
    """Un mot douteux avec son contexte (texte transcrit autour) et ses horaires (écoute)."""
    i, n = e["i"], e["n"]
    av, coeur, ap = C.noyau(e["avant"])
    apres = C.noyau(e["apres"])[1] if e.get("apres") else None
    note_glossaire = L.note(coeur)
    return {"i": i, "origine": e["origine"], "decision": e.get("decision"), "mot": coeur, "propose": apres,
            "ponctuation": [av, ap], "note": e.get("note") or note_glossaire, "note_glossaire": note_glossaire,
            "gauche": joindre([w["mot"] for w in mots[max(0, i - k):i]]),
            "droite": joindre([w["mot"] for w in mots[i + n:i + n + k]]),
            "debut": round(mots[i]["start"], 2) if i < len(mots) else None,
            "fin": round(mots[min(i + n, len(mots)) - 1]["end"], 2) if mots else None,
            "passage": passage(mots, i, n, k)}


def passage(mots, i, n, k=MOTS_CONTEXTE, maxi=21.0):
    """[début, fin] du passage montré (écoute « tout le passage ») ; trop long (l'écoute est limitée à 25 s) : centré
    sur le mot douteux."""
    if not mots or i >= len(mots):
        return None
    a, b = mots[max(0, i - k)]["start"], mots[min(i + n + k, len(mots)) - 1]["end"]
    if b - a > maxi:
        m = (mots[i]["start"] + mots[min(i + n, len(mots)) - 1]["end"]) / 2
        a = max(a, min(m - maxi / 2, b - maxi))
        b = min(b, a + maxi)
    return [round(a, 2), round(b, 2)]


def bornes_contexte(i, n, nb, k=MOTS_CONTEXTE):
    """{"gauche": (a, b), "droite": (a, b)} : mots montrés avant et après l'élément (i, n) d'un chapitre de nb mots."""
    return {"gauche": (max(0, i - k), i), "droite": (i + n, min(nb, i + n + k))}


def sauver_brouillon(video_dir, sid, brouillon):
    """Enregistre ce que l'utilisateur a déjà saisi pour un chapitre (thème, décisions, corrections, notes), sans le
    valider : la validation reprend là où il s'est arrêté, sur le téléphone comme sur le PC."""
    if not isinstance(brouillon, dict):
        raise ValueError("brouillon : objet attendu")
    if len(json.dumps(brouillon, ensure_ascii=False)) > 200_000:
        raise ValueError("brouillon trop gros")
    etat = lire(video_dir)
    maj = time.time()
    etat.setdefault("brouillons", {})[str(sid)] = {**brouillon, "maj": maj}
    ecrire(video_dir, etat)
    return maj


def chapitre(video_dir, section, etat=None):
    """Tout ce que la page Validation montre d'un chapitre."""
    d = Path(video_dir) / "montage" / f"{section['id']:02d}"
    res = C.lire(d / "corrections.json") or {}
    try:
        mots = json.loads((d / "mots.json").read_text(encoding="utf-8"))["mots"]
    except (OSError, ValueError, KeyError):
        mots = []
    ok_mots = bool(mots) and res.get("signature") == C.signature(mots)
    etat = lire(video_dir) if etat is None else etat
    return {"id": section["id"], "valide": valide(etat, section["id"]),
            "brouillon": (etat.get("brouillons") or {}).get(str(section["id"])),
            "theme": section.get("theme", ""), "short_title": section.get("short_title") or "",
            "description": section.get("description", ""), "methode": section.get("method", ""),
            "debut": section.get("start"), "fin": section.get("end"),
            "horaire": f"{fmt_clock(section.get('start', 0), True)} - {fmt_clock(section.get('end', 0), True)}",
            "titre_max": titre_max(), "correction_faite": ok_mots,
            "elements": [element(mots, e) for e in res.get("elements", [])] if ok_mots else []}


def correction_requise(chaine=Path("data/montage_chaine.yaml")):
    """Faux seulement si la correction est désactivée (sous_titres.correction: non) : rien à attendre d'elle."""
    import yaml
    try:
        d = yaml.safe_load(Path(chaine).read_text(encoding="utf-8")) or {}
    except OSError:
        return True
    return (d.get("sous_titres") or {}).get("correction", "local") != "non"


def page(video_dir, requise=None):
    """Tous les chapitres à publier (`publier: false` de textes.yaml exclus), avec pour chacun `demande` (le montage
    attend sa validation) ; `a_traiter` : chapitres que le montage n'a pas encore corrigés ni demandés (il faut lancer
    la suite du montage : correction, puis arrêt pour validation)."""
    from .textes import charger as charger_textes
    sec = json.loads((Path(video_dir) / "sections.json").read_text(encoding="utf-8"))
    etat = lire(video_dir)
    demandes = etat.get("demandes") or []
    publier = charger_textes(Path(video_dir) / "montage" / "textes.yaml")["chapitres"]
    sections = [s for s in sec["sections"] if publier.get(s["id"], {}).get("publier", True) is not False]
    chapitres = [{**chapitre(video_dir, s, etat), "demande": s["id"] in demandes} for s in sections]
    requise = correction_requise() if requise is None else requise
    return {"chapitres": chapitres, "demandes": demandes, "correction_requise": requise,
            "restants": [i for i in demandes if not valide(etat, i)],
            "a_traiter": [c["id"] for c in chapitres if not c["valide"] and not c["demande"]
                          and (not c["correction_faite"] or not requise)]}


# --------------------------------------------------------------------------- enregistrement
def enregistrer_theme(video_dir, sid, theme, short_title, description):
    """Thème, titre court et description d'une section (sections.json) ; titres et plan recalculés."""
    from decoupage.config import Config
    from decoupage import themes
    from decoupage.utils import save_json
    from decoupage.video import video_bounds, yt_ts
    theme, short_title, description = (str(x or "").strip() for x in (theme, short_title, description))
    if not theme or not description:
        raise ValueError("thème et description obligatoires")
    if len(short_title) > titre_max():
        raise ValueError(f"titre court : {len(short_title)} caractères ({titre_max()} au plus)")
    p = Path(video_dir) / "sections.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    s = next((x for x in d["sections"] if x["id"] == sid), None)
    if s is None:
        raise KeyError(f"chapitre {sid} absent de sections.json")
    if (s.get("theme"), s.get("short_title") or "", s.get("description")) == (theme, short_title, description):
        return False
    s.update(theme=theme, short_title=short_title, description=description, modifie_a_la_main=True)
    d["sections"] = themes.finalize_titles(d["sections"], Config())
    save_json(p, d)
    long_fmt = (d.get("duration") or 0) >= 3600
    (Path(video_dir) / "plan_thematique.txt").write_text(themes.build_plan(d["sections"], long_fmt), encoding="utf-8")
    yt = Path(video_dir) / "chapitres_youtube.txt"
    if yt.exists():
        bornes = video_bounds(d["sections"], d.get("duration") or d["sections"][-1]["end"])
        yt.write_text("\n".join(f"{yt_ts(a)} {r['chapter_title']}" for (a, _), r in zip(bornes, d["sections"])) + "\n",
                      encoding="utf-8")
    return True


def appliquer_decisions(res, decisions):
    """Décisions de l'utilisateur sur les éléments de corrections.json (modifié sur place).

    decisions : {i: {"decision": "accepte" | "refuse" | "manuel", "texte": "...", "note": "...", "retenir": bool}} ;
    un élément sans décision est accepté tel que proposé (correction appliquée, mot inconnu gardé). `note` : ce que
    le mot veut dire ici (gardée sur l'élément ; au glossaire si `retenir`, pour les agents des prochaines vidéos).
    Renvoie ce qu'il faut retenir dans le glossaire : ([mots justes], {faute: forme correcte}, {mot: note})."""
    mots_admis, corrections, notes = [], {}, {}
    for e in res.get("elements", []):
        d = decisions.get(e["i"]) or decisions.get(str(e["i"])) or {}
        choix = d.get("decision") or "accepte"
        av, coeur, ap = C.noyau(e["avant"])
        if choix == "manuel":
            texte = str(d.get("texte") or "").strip()
            if not texte:
                raise ValueError(f"« {coeur} » : correction vide")
            if len(texte.split()) > 6:
                raise ValueError(f"« {coeur} » : 6 mots au plus (ne réécris que le mot douteux)")
            if texte == coeur:                         # même mot : c'est « garder »
                choix, e["apres"] = ("refuse" if e.get("apres") else "accepte"), e.get("apres")
            else:
                e["apres"] = av + texte + ap
        elif choix not in ("accepte", "refuse"):
            raise ValueError(f"décision inconnue « {choix} »")
        e["decision"] = choix
        note = " ".join(str(d.get("note") or "").split())
        if len(note) > 300:
            raise ValueError(f"« {coeur} » : note de 300 caractères au plus")
        if note:
            e["note"] = note
        else:
            e.pop("note", None)
        if d.get("retenir") and " " not in coeur:             # un passage corrigé à la main n'est pas « retenu »
            juste = C.noyau(e["apres"])[1] if e.get("apres") and choix != "refuse" else coeur
            if juste != coeur:
                corrections[coeur] = juste
            else:
                mots_admis.append(coeur)
            if note:
                notes[juste] = note
    return mots_admis, corrections, notes


def corrections_contexte(mots, res, contextes):
    """Passages autour des mots douteux réécrits par l'utilisateur → nouveaux éléments (origine "main", acceptés).

    contextes : {i: {"gauche": "texte corrigé", "droite": "..."}} (i = élément dont la carte montre le passage).
    Un même mot corrigé dans deux cartes voisines (passages qui se recouvrent) n'est gardé qu'une fois ; corrigé de
    deux façons, ou mot douteux d'une autre carte changé dans un passage : refusé (sa carte est faite pour ça)."""
    par_i = {e["i"]: e for e in res.get("elements", [])}
    pris = {}                                            # mot de Whisper → élément existant qui le couvre
    for e in res.get("elements", []):
        for k in range(e["i"], e["i"] + e["n"]):
            pris[k] = e
    nouveaux = {}
    for i, cx in (contextes or {}).items():
        e = par_i.get(int(i))
        if e is None or not isinstance(cx, dict):
            continue
        for cote, (a, b) in bornes_contexte(e["i"], e["n"], len(mots)).items():
            if cx.get(cote) is None:
                continue
            for m in C.modifications(mots, a, b, cx[cote]):
                autre = next((pris[k] for k in range(m["i"], m["i"] + m["n"]) if k in pris), None)
                if autre is not None and autre.get("origine") != "main":
                    raise ValueError(f"« {C.noyau(autre['avant'])[1]} » a sa propre carte : corrige-le là, "
                                     f"pas dans le passage autour de « {C.noyau(e['avant'])[1]} »")
                if autre is not None:
                    raise ValueError(f"« {autre['avant']} » est déjà corrigé à la main (« {autre['apres']} ») : "
                                     "change-le sur sa carte")
                deja = nouveaux.get(m["i"])
                if deja and (deja["n"], deja["apres"]) != (m["n"], m["apres"]):
                    raise ValueError(f"« {m['avant']} » corrigé de deux façons (« {deja['apres']} », « {m['apres']} ») "
                                     "dans deux passages qui se recouvrent : garde une seule correction")
                if any(k in range(x["i"], x["i"] + x["n"]) for x in nouveaux.values() if x["i"] != m["i"]
                       for k in range(m["i"], m["i"] + m["n"])):
                    raise ValueError(f"« {m['avant']} » corrigé différemment dans deux passages qui se recouvrent")
                nouveaux[m["i"]] = {**m, "origine": "main", "decision": "accepte"}
    return sorted(nouveaux.values(), key=lambda x: x["i"])


def valider_chapitre(video_dir, sid, theme=None, decisions=None, requise=None, contextes=None):
    """Enregistre la validation d'un chapitre ; renvoie ({"restants": [...], "theme_modifie": bool}, retenir).
    Refusé tant que la correction de la transcription n'a pas tourné pour ce chapitre (ses mots douteux
    échapperaient sinon à la validation), sauf si elle est désactivée."""
    requise = correction_requise() if requise is None else requise
    sec = json.loads((Path(video_dir) / "sections.json").read_text(encoding="utf-8"))
    s = next((x for x in sec["sections"] if x["id"] == sid), None)
    if s is None:
        raise KeyError(f"chapitre {sid} absent de sections.json")
    if requise and not chapitre(video_dir, s)["correction_faite"]:
        raise ValueError(f"chapitre {sid} : la correction de la transcription n'a pas encore tourné ; "
                         "lance d'abord la suite du montage (elle s'arrêtera pour ta validation)")
    modifie = False
    if theme:
        modifie = enregistrer_theme(video_dir, sid, theme.get("theme"), theme.get("short_title"), theme.get("description"))
    chemin = Path(video_dir) / "montage" / f"{sid:02d}" / "corrections.json"
    res = C.lire(chemin)
    retenir = ([], {}, {})
    if res and res.get("elements"):
        if contextes:
            mots = json.loads((chemin.parent / "mots.json").read_text(encoding="utf-8"))["mots"]
            if res.get("signature") != C.signature(mots):
                raise ValueError(f"chapitre {sid} : transcription changée depuis la correction ; recharge la page")
            main = corrections_contexte(mots, res, contextes)
        retenir = appliquer_decisions(res, decisions or {})
        if contextes:
            res["elements"] = sorted(res["elements"] + main, key=lambda e: e["i"])
        res["valide_le"] = time.time()
        C.ecrire(chemin, res)
    etat = lire(video_dir)
    etat.setdefault("chapitres", {})[str(sid)] = {"valide": time.time()}
    (etat.get("brouillons") or {}).pop(str(sid), None)       # validé : le brouillon n'a plus lieu d'être
    ecrire(video_dir, etat)
    return {"restants": restants(video_dir), "theme_modifie": modifie}, retenir
