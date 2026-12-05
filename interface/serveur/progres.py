"""Lecture des journaux d'avancement (decoupage/progression.py) : étapes, pourcentage, temps restant."""
import json
import os
import time
from pathlib import Path

ACTIF_S = 180          # sans nouvel événement depuis 3 min (et sans « fin ») : traitement considéré comme arrêté

# Durée typique d'une unité de chaque étape (secondes), pour pondérer les étapes et estimer le temps restant
# avant d'avoir assez de mesures. Unités : secondes de vidéo pour la transcription, chapitres/sections sinon.
POIDS = {
    "audio": (60, 0), "transcription": (0, 1.4), "vecteurs": (120, 0), "themes": (0, 300), "exports": (10, 0),
    "video": (60, 0),
    "series": (2, 0), "correction": (0, 170), "validation": (1, 0), "textes": (0, 360), "medias": (0, 60), "apercus": (0, 20), "sous_titres": (0, 10),
    "animation": (0, 120), "assemblage": (0, 300), "relecture": (0, 150), "controle": (0, 30), "synchroniser": (10, 0), "publication": (0, 600),
}
LIBELLES = {
    "audio": "Extraction de l'audio", "transcription": "Transcription (Whisper)", "vecteurs": "Analyse des sujets (bge-m3)",
    "themes": "Thèmes et titres (agent Analyste)", "exports": "Exports", "video": "Vidéo et chapitres", "series": "Séries",
    "correction": "Correction de la transcription (agent)", "validation": "Ta validation (thèmes, corrections)",
    "textes": "Textes YouTube (agents)", "medias": "Médias (chants, logo, fonds)", "apercus": "Aperçus",
    "sous_titres": "Sous-titres", "animation": "Animations (intro, ending)", "assemblage": "Assemblage des films",
    "relecture": "Relecture des miniatures (agent)", "controle": "Contrôle technique", "synchroniser": "Synchronisation YouTube", "publication": "Envoi sur YouTube",
}


def _vivant(pid):
    """Faux seulement si on sait que le processus du traitement n'existe plus (arrêt brutal, PC redémarré)."""
    if not pid:
        return True
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, ValueError):
        return False


def libelle(nom):
    return LIBELLES.get(nom, nom.replace("_", " ").capitalize())


def poids(nom, n=None):
    fixe, unitaire = POIDS.get(nom, (30, 0))
    return fixe + unitaire * (n or (1 if unitaire else 0))


def lire(chemin, depuis=0.0):
    """Événements d'un fichier JSONL (lignes illisibles ignorées), à partir de l'horodatage `depuis`."""
    out = []
    try:
        with open(chemin, encoding="utf-8") as f:
            for ligne in f:
                try:
                    e = json.loads(ligne)
                except ValueError:
                    continue
                if isinstance(e, dict) and e.get("t", 0) >= depuis:
                    out.append(e)
    except OSError:
        pass
    return out


def executions(evts):
    """Découpe en exécutions (un « debut » chacune) et résume chacune."""
    runs, cour = [], None
    for e in evts:
        if e.get("type") == "debut" or cour is None:
            cour = {"evts": []}
            runs.append(cour)
        cour["evts"].append(e)
    return [resumer(r["evts"]) for r in runs]


def resumer(evts, maintenant=None):
    """État d'une exécution : étapes (faite / en cours / à venir / échec), pourcentage, temps restant, infos."""
    maintenant = maintenant or time.time()
    d0 = evts[0] if evts else {}
    prevues = list(d0.get("etapes") or []) if d0.get("type") == "debut" else []
    etapes, infos, erreur, termine, attente = {}, {}, "", False, ""
    ordre = list(prevues)
    for e in evts:
        nom, typ = e.get("etape") or "", e.get("type")
        if typ == "debut":
            infos.update({k: v for k, v in e.items() if k not in ("t", "type", "etapes", "pipeline", "etape")})
            continue
        if typ == "info":
            infos.update({k: v for k, v in e.items() if k not in ("t", "type", "pipeline", "etape")})
        if not nom:
            if typ == "fin":
                termine = True
            elif typ == "erreur":
                erreur = e.get("message", "")
            continue
        if nom not in ordre:
            ordre.append(nom)
        s = etapes.setdefault(nom, {"nom": nom, "libelle": libelle(nom), "etat": "a_venir", "debut": None, "fin": None,
                                    "i": None, "n": None, "detail": ""})
        if typ == "etape":
            s.update(etat="en_cours", debut=e["t"], fin=None, n=e.get("n"), i=0)
        elif typ == "avance":
            s.update(etat="en_cours", detail=e.get("detail") or s["detail"])
            if e.get("i") is not None:
                s["i"] = e["i"]
            if e.get("n") is not None:
                s["n"] = e["n"]
            s["debut"] = s["debut"] or e["t"]
        elif typ == "fin_etape":
            s.update(etat="fait", fin=e["t"])
        elif typ == "erreur":
            s["etat"], erreur = "echec", e.get("message", "")
        elif typ == "attente":                              # arrêt volontaire : validation manuelle
            s["etat"], attente = "attente", e.get("message", "")
        elif typ == "fin":
            termine = True
    liste = [etapes.get(n) or {"nom": n, "libelle": libelle(n), "etat": "a_venir", "debut": None, "fin": None,
                               "i": None, "n": None, "detail": ""} for n in ordre]
    dernier = evts[-1]["t"] if evts else 0
    actif = not termine and not erreur and not attente and maintenant - dernier < ACTIF_S and _vivant(d0.get("pid"))
    total = fait = 0.0
    for s in liste:
        w = poids(s["nom"], s["n"])
        s["duree"] = round((s["fin"] or (maintenant if s["etat"] == "en_cours" and actif else dernier)) - s["debut"]) \
            if s["debut"] else None
        frac = 1.0 if s["etat"] == "fait" or termine else (
            min(1.0, (s["i"] or 0) / s["n"]) if s["etat"] == "en_cours" and s["n"] else 0.0)
        s["fraction"] = round(frac, 3)
        total += w
        fait += w * frac
    pct = 100.0 if termine else (100.0 * fait / total if total else 0.0)
    debut_t = d0.get("t", dernier)
    ecoule = (maintenant if actif else dernier) - debut_t
    reste = None
    if actif:
        reste = ecoule * (100 - pct) / pct if pct >= 3 else sum(
            poids(s["nom"], s["n"]) * (1 - s["fraction"]) for s in liste)
    cour = next((s for s in liste if s["etat"] == "en_cours"), None)
    return {"pipeline": d0.get("pipeline", ""), "debut": debut_t, "maj": dernier, "etapes": liste,
            "etape": cour["nom"] if cour else "", "detail": cour["detail"] if cour else "",
            "pourcentage": round(pct, 1), "ecoule_s": round(ecoule), "reste_s": round(reste) if reste is not None else None,
            "infos": infos, "termine": termine, "erreur": erreur, "attente": attente, "actif": actif}


def derniere(chemin):
    """Dernière exécution d'un journal (None si vide)."""
    runs = executions(lire(chemin))
    return runs[-1] if runs else None


def actives(racine="outputs"):
    """Exécutions en cours dans outputs/*/progression.jsonl (lancées par l'interface ou en ligne de commande)."""
    out = []
    for p in Path(racine).glob("*/progression.jsonl"):
        if time.time() - p.stat().st_mtime > ACTIF_S:
            continue
        r = derniere(p)
        if r and r["actif"]:
            out.append({"video": p.parent.name, **r})
    return out
