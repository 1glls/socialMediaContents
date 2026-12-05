"""Apprentissage par l'exemple : tes titres et descriptions publiés sur YouTube guident les prochaines rédactions.

    python -m montage.apprentissage              # relit la chaîne, apparie vidéos publiées et propositions des IA (0 token)
    python -m montage.apprentissage --regles     # + règles de style tirées de tes corrections, par Claude (~10k tokens)

1. Récolte (YouTube Data API, ~3 unités de quota) : titre, description, date, vues de chaque vidéo de la chaîne.
2. Appariement avec les chapitres de outputs/ : par youtube_id (manifest.json), sinon par ressemblance du titre ou du
   début de description. La proposition des IA vient de montage/propositions_ia.json (instantané pris à la rédaction),
   à défaut de textes.yaml.
3. data/style/corpus.json : paires « proposé → publié ». Les publiés servent d'exemples aux agents locaux et à Claude
   (les plus proches du chapitre à rédiger), à la place des exemples fixes.
4. data/style/regles.md : règles de style déduites de tes corrections (Claude), injectées dans les consignes.
   Tu peux le relire et le corriger à la main : il n'est réécrit que par --regles.
"""
import json
import re
import time
from pathlib import Path

import yaml

from .bible import mots_normalises, ressemblance

DOSSIER = Path("data/style")
CORPUS = DOSSIER / "corpus.json"
REGLES = DOSSIER / "regles.md"
MARQUES_FIN = ("Série «", "À suivre", "Partie précédente", "Toute la série", "Chapitres :", "Musiques :", "Site de l",
               "CPJ ", "#")


# --------------------------------------------------------------------------- fonctions pures
def coeur_description(desc):
    """Partie rédigée d'une description publiée (avant série, chapitres, verset, crédits, hashtags)."""
    garde = []
    for ligne in (desc or "").splitlines():
        l = ligne.strip()
        if l.startswith(MARQUES_FIN) or re.match(r"^\d{1,2}:\d\d", l) or (l.startswith("«") and l.endswith(")")):
            break
        garde.append(ligne)
    return "\n".join(garde).strip()


def propositions(racine="outputs"):
    """Chapitres rédigés par les IA : [{video, chapitre, youtube_id, propose: {...}}]."""
    out = []
    for textes_yaml in sorted(Path(racine).glob("*/montage/textes.yaml")):
        m = textes_yaml.parent
        if m.parent.name.startswith("_"):
            continue
        try:
            chap = (yaml.safe_load(textes_yaml.read_text(encoding="utf-8")) or {}).get("chapitres") or {}
        except yaml.YAMLError:
            continue
        instant = _json(m / "propositions_ia.json", {})
        man = _json(m / "manifest.json", {})
        for sid, c in chap.items():
            if not isinstance(c, dict):
                continue
            p = instant.get(str(sid)) or c
            out.append({"video": m.parent.name, "chapitre": int(sid),
                        "youtube_id": (man.get(str(sid)) or {}).get("youtube_id"),
                        "propose": {k: (p.get(k) or "") for k in ("titre", "youtube_titre", "youtube_description",
                                                                  "miniature_texte")},
                        "auteur": p.get("auteur", "")})
    return out


def apparier(publiees, props, seuil=0.55):
    """Paires (proposition, vidéo publiée) : d'abord par youtube_id, puis par ressemblance (chaque vidéo une fois)."""
    par_id = {v["id"]: v for v in publiees}
    pris, paires = set(), []
    for p in props:
        v = par_id.get(p["youtube_id"] or "")
        if v:
            pris.add(v["id"])
            paires.append((p, v, 1.0))
    for p in props:
        if p["youtube_id"] in pris or (p["youtube_id"] and p["youtube_id"] in par_id):
            continue
        meilleur, score = None, 0.0
        for v in publiees:
            if v["id"] in pris:
                continue
            s = max(ressemblance(p["propose"]["youtube_titre"], v["titre"]),
                    ressemblance(p["propose"]["youtube_description"][:300], coeur_description(v["description"])[:300]))
            if s > score:
                meilleur, score = v, s
        if meilleur and score >= seuil:
            pris.add(meilleur["id"])
            paires.append((p, meilleur, round(score, 2)))
    return paires


def corpus_de(paires):
    out = []
    for p, v, score in paires:
        pub = {"titre": v["titre"], "description": coeur_description(v["description"])}
        pro = {"titre": p["propose"]["youtube_titre"], "description": p["propose"]["youtube_description"].strip()}
        out.append({"video": p["video"], "chapitre": p["chapitre"], "youtube_id": v["id"], "vues": v.get("vues"),
                    "publie_le": v.get("date"), "appariement": score, "auteur": p.get("auteur", ""),
                    "miniature_texte": p["propose"]["miniature_texte"], "propose": pro, "publie": pub,
                    "titre_modifie": pro["titre"].strip() != pub["titre"].strip(),
                    "description_modifiee": ressemblance(pro["description"], pub["description"]) < 0.95})
    return out


def exemples(texte, k=3, corpus=None):
    """Les k vidéos publiées les plus proches de `texte` (mots en commun) : exemples de style pour la rédaction."""
    paires = corpus if corpus is not None else charger().get("paires", [])
    if not paires:
        return []
    cible = set(mots_normalises(texte))
    def score(e):
        mots = set(mots_normalises(e["publie"]["titre"] + " " + e["publie"]["description"]))
        return len(cible & mots) / (1 + len(mots) ** 0.5)
    return [{"youtube_titre": e["publie"]["titre"], "youtube_description": e["publie"]["description"],
             "miniature_texte": e.get("miniature_texte", "")}
            for e in sorted(paires, key=score, reverse=True)[:k]]


def bloc_exemples(liste):
    """Texte des exemples pour une consigne (titre, miniature, description)."""
    if not liste:
        return ""
    lignes = ["Exemples publiés sur la chaîne, validés par l'éditeur (s'en inspirer pour le ton et la forme, sans "
              "recopier : ton chapitre parle d'autre chose) :"]
    for e in liste:
        lignes.append(f"- youtube_titre « {e['youtube_titre']} »"
                      + (f" ; miniature_texte « {e['miniature_texte']} »" if e.get("miniature_texte") else "")
                      + f" ; youtube_description « {' '.join(e['youtube_description'].split())[:400]} »")
    return "\n".join(lignes)


def texte_regles(chemin=REGLES):
    """Règles de style apprises (lignes de commentaire « # » et « <!-- --> » ignorées), ou ""."""
    try:
        t = Path(chemin).read_text(encoding="utf-8")
    except OSError:
        return ""
    t = re.sub(r"<!--.*?-->", "", t, flags=re.S)
    lignes = [l for l in t.splitlines() if l.strip() and not l.lstrip().startswith("#")]
    return "\n".join(lignes).strip()


def demande_regles(paires, maxi=40):
    """Message pour Claude : les corrections (proposé → publié) à résumer en règles."""
    mod = [e for e in paires if e["titre_modifie"] or e["description_modifiee"]][:maxi]
    lignes = ["Voici des textes YouTube proposés par des IA puis corrigés par l'éditeur avant publication.",
              "Déduis-en les préférences de l'éditeur : règles de style courtes et concrètes, applicables à de "
              "nouveaux chapitres (forme des titres, préfixes de série, longueur, ton, ce qu'il retire ou ajoute, "
              "ponctuation, majuscules). Ignore les détails propres à un seul chapitre. Le préfixe de série « Nom de "
              "la série part N : » est déjà ajouté par le code : n'en fais pas une règle.", ""]
    for e in mod:
        lignes += [f"## {e['video']} · chapitre {e['chapitre']}",
                   f"Titre proposé : {e['propose']['titre']}", f"Titre publié : {e['publie']['titre']}",
                   f"Description proposée : {' '.join(e['propose']['description'].split())}",
                   f"Description publiée : {' '.join(e['publie']['description'].split())}", ""]
    lignes.append("Réponds en Markdown : 6 à 12 puces, chacune une règle à l'impératif (ex. « Commence le titre "
                  "par… »), sans introduction ni conclusion.")
    return "\n".join(lignes)


# --------------------------------------------------------------------------- fichiers
def _json(p, defaut):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defaut


def charger():
    return _json(CORPUS, {})


def noter_propositions(montage_dir, doc, ids, auteur=""):
    """Instantané des textes proposés par les IA (avant toute correction dans Studio) : montage/propositions_ia.json."""
    chemin = Path(montage_dir) / "propositions_ia.json"
    inst = _json(chemin, {})
    for sid in ids:
        c = doc["chapitres"].get(sid) or {}
        if c.get("youtube_titre"):
            inst[str(sid)] = {k: c.get(k, "") for k in ("titre", "youtube_titre", "youtube_description", "miniature_texte")}
            inst[str(sid)].update(auteur=auteur, date=time.strftime("%Y-%m-%d"))
    chemin.write_text(json.dumps(inst, ensure_ascii=False, indent=1), encoding="utf-8")


# --------------------------------------------------------------------------- YouTube et Claude
def recolter(yt):
    """Toutes les vidéos de la chaîne : [{id, titre, description, date, vues, etat}]."""
    from .publication import executer
    ch = executer(yt.channels().list(part="contentDetails", mine=True))["items"][0]
    up = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    ids, tok = [], None
    while True:
        r = executer(yt.playlistItems().list(part="contentDetails", playlistId=up, maxResults=50, pageToken=tok))
        ids += [i["contentDetails"]["videoId"] for i in r["items"]]
        tok = r.get("nextPageToken")
        if not tok:
            break
    out = []
    for k in range(0, len(ids), 50):
        for v in executer(yt.videos().list(part="snippet,status,statistics", id=",".join(ids[k:k + 50])))["items"]:
            s = v["snippet"]
            out.append({"id": v["id"], "titre": s["title"], "description": s.get("description", ""),
                        "date": s.get("publishedAt", "")[:10], "etat": v["status"]["privacyStatus"],
                        "vues": int((v.get("statistics") or {}).get("viewCount") or 0)})
    return out


def mettre_a_jour(yt=None, regles=False, racine="outputs"):
    """Récolte, appariement, corpus ; règles de style par Claude si demandé. Renvoie le résumé."""
    from .publication import service
    publiees = recolter(yt or service())
    paires = corpus_de(apparier(publiees, propositions(racine)))
    DOSSIER.mkdir(parents=True, exist_ok=True)
    resume = {"maj": time.strftime("%Y-%m-%d %H:%M"), "videos_chaine": len(publiees), "appariees": len(paires),
              "titres_modifies": sum(e["titre_modifie"] for e in paires),
              "descriptions_modifiees": sum(e["description_modifiee"] for e in paires)}
    CORPUS.write_text(json.dumps({**resume, "paires": paires}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{resume['appariees']} vidéos publiées appariées à des chapitres ({resume['titres_modifies']} titres et "
          f"{resume['descriptions_modifiees']} descriptions corrigés par toi) → {CORPUS}")
    if regles:
        resume["regles"] = ecrire_regles(paires)
    return resume


def ecrire_regles(paires, modele="sonnet"):
    """Règles de style par Claude (claude -p, abonnement) → data/style/regles.md. Renvoie True si écrit."""
    from . import redaction_claude as R
    from decoupage import progression as prog
    exe = R.trouver_claude()
    if not exe or not any(e["titre_modifie"] or e["description_modifiee"] for e in paires):
        print("Règles : rien à apprendre (aucune correction) ou Claude introuvable.")
        return False
    prog.avance(None, None, "Claude résume tes corrections en règles de style", force=True)
    rep = R.appeler(exe, demande_regles(paires), modele, tache="règles de style",
                    systeme="Tu es éditeur d'une chaîne YouTube d'enseignement chrétien en français.")
    if rep.get("is_error"):
        print(f"Règles : Claude indisponible ({str(rep.get('result'))[:150]})")
        return False
    texte = (rep.get("result") or "").strip()
    REGLES.write_text("<!-- Règles de style apprises de tes corrections dans YouTube Studio (python -m montage."
                      "apprentissage --regles). Tu peux les corriger : elles sont ajoutées telles quelles aux "
                      "consignes des agents locaux et de Claude. -->\n# Règles de style de la chaîne\n\n" + texte + "\n",
                      encoding="utf-8")
    entree, sortie = R.tokens(rep)
    prog.info(claude_tokens=entree + sortie, claude_modele=modele)
    print(f"Règles de style écrites dans {REGLES} ({entree + sortie} tokens).")
    return True


if __name__ == "__main__":
    import argparse
    from decoupage import progression as prog
    ap = argparse.ArgumentParser(prog="python -m montage.apprentissage", description=__doc__.splitlines()[0])
    ap.add_argument("--regles", action="store_true", help="résumer aussi tes corrections en règles de style (Claude)")
    a = ap.parse_args()
    prog.debut("apprentissage", ["apprentissage"])
    prog.etape("apprentissage")
    try:
        mettre_a_jour(regles=a.regles)
    except BaseException as e:
        prog.erreur(str(e))
        raise
    prog.fin_etape()
    prog.fin()
