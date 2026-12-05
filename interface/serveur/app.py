"""Serveur de l'interface : API REST, flux en direct (SSE), fichiers produits, interface construite (web/dist)."""
import asyncio
import hashlib
import hmac
import ipaddress
import json
import os
import shutil
import sys
import secrets
import time
from pathlib import Path

import yaml
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import catalogue, options, progres, sorties, sources, systeme
from .taches import Gestionnaire, autres_calculs, externes

RACINE = Path(__file__).resolve().parents[2]
WEB = RACINE / "interface" / "web" / "dist"
AUTORISES = ("outputs", "data")
FICHIER_ACCES = systeme.SECRETS / "interface.json"
COOKIE = "smc_acces"


# --------------------------------------------------------------------------- accès
def acces():
    """Code d'accès (créé au premier lancement) et clé de signature du cookie."""
    try:
        d = json.loads(FICHIER_ACCES.read_text())
        if d.get("code") and d.get("cle"):
            return d
    except (OSError, ValueError):
        pass
    d = {"code": f"{secrets.randbelow(10**4):04d}-{secrets.randbelow(10**4):04d}", "cle": secrets.token_hex(32)}
    FICHIER_ACCES.parent.mkdir(parents=True, exist_ok=True)
    FICHIER_ACCES.write_text(json.dumps(d))
    FICHIER_ACCES.chmod(0o600)
    return d


def jeton(d):
    return hmac.new(d["cle"].encode(), d["code"].encode(), hashlib.sha256).hexdigest()


def local(request):
    try:
        return ipaddress.ip_address(request.client.host).is_loopback
    except (ValueError, AttributeError):
        return False


def chemin_sur(rel):
    """Chemin relatif à la racine du projet, limité à outputs/ et data/ (aucune remontée « .. ») ;
    « archives/<vidéo>/... » désigne le dossier d'archive (disque SAVE)."""
    if rel.startswith("archives/"):
        from montage.archive import reglages
        base = Path(reglages(RACINE / "data/montage_chaine.yaml")["dossier"]).resolve()
        p = (base / rel[len("archives/"):]).resolve()
        if not p.is_relative_to(base):
            raise HTTPException(403, "Chemin non autorisé")
        return p
    p = (RACINE / rel).resolve()
    if not any(p.is_relative_to(RACINE / a) for a in AUTORISES):
        raise HTTPException(403, "Chemin non autorisé")
    return p


def _meme_groupe(pid, chef):
    """Vrai si `pid` appartient au groupe de processus `chef` (sous-processus d'un traitement de l'interface)."""
    try:
        return os.getpgid(pid) == chef
    except OSError:
        return False


# --------------------------------------------------------------------------- application
def creer_app(gestionnaire=None):
    app = FastAPI(title="socialMediaContents", docs_url=None, redoc_url=None)
    taches = gestionnaire or Gestionnaire(RACINE)
    app.state.taches = taches
    d_acces = acces()

    @app.middleware("http")
    async def verifier(request: Request, suite):
        p = request.url.path
        libre = p in ("/api/connexion", "/api/moi") or not p.startswith("/api/")
        if not libre and not local(request) and not hmac.compare_digest(request.cookies.get(COOKIE, ""), jeton(d_acces)):
            return JSONResponse({"detail": "Code d'accès requis"}, status_code=401)
        return await suite(request)

    @app.on_event("startup")
    def _demarrer():
        taches.demarrer()

    # ------------------------------------------------------------------ accès
    @app.get("/api/moi")
    def moi(request: Request):
        ok = local(request) or hmac.compare_digest(request.cookies.get(COOKIE, ""), jeton(d_acces))
        return JSONResponse({"connecte": ok, "local": local(request)}, status_code=200 if ok else 401)

    @app.post("/api/connexion")
    async def connexion(request: Request):
        corps = await request.json()
        if not hmac.compare_digest(str(corps.get("code", "")).strip(), d_acces["code"]):
            await asyncio.sleep(1.5)                       # freine les essais au hasard
            raise HTTPException(401, "Code incorrect")
        r = JSONResponse({"connecte": True})
        r.set_cookie(COOKIE, jeton(d_acces), max_age=180 * 86400, httponly=True, samesite="lax")
        return r

    # ------------------------------------------------------------------ lecture
    @app.get("/api/systeme")
    def api_systeme():
        return systeme.etat()

    @app.get("/api/catalogue")
    def api_catalogue():
        fiches = catalogue.videos(RACINE / "outputs")
        compteur = catalogue.tokens()
        for f in fiches:                                   # tokens de la vidéo : compteur unique, toutes tâches
            v = compteur["videos"].get(f["id"], {})
            f["agents"].update(tokens_claude=v.get("claude", 0), tokens_locaux=v.get("local", 0))
        return {"videos": fiches, "totaux": catalogue.totaux(fiches, compteur)}

    @app.get("/api/videos/{vid}")
    def api_video(vid: str):
        d = chemin_sur(f"outputs/{vid}")
        if "/" in vid or not d.is_dir():
            raise HTTPException(404, "Vidéo inconnue")
        etats_youtube()
        return catalogue.detail(d)

    @app.put("/api/videos/{vid}/titre")
    async def api_titre(vid: str, request: Request):
        """Événement, jour et orateur de la vidéo (bloc video de textes.yaml) : titre affiché, surtitre, crédits."""
        d = chemin_sur(f"outputs/{vid}")
        if "/" in vid or not d.is_dir():
            raise HTTPException(404, "Vidéo inconnue")
        from montage.textes import remplacer_video
        corps = await request.json()
        p = d / "montage" / "textes.yaml"
        p.parent.mkdir(exist_ok=True)
        ancien = p.read_text(encoding="utf-8") if p.exists() else ""
        p.write_text(remplacer_video(ancien, corps), encoding="utf-8")
        return catalogue.fiche(d)

    # ------------------------------------------------------------------ corrections manuelles
    def dossier_video(vid):
        d = chemin_sur(f"outputs/{vid}")
        if "/" in vid or not d.is_dir():
            raise HTTPException(404, "Vidéo inconnue")
        return d

    @app.put("/api/videos/{vid}/chapitres/{sid}")
    async def api_corriger(vid: str, sid: int, request: Request):
        """Textes (textes.yaml) et lignes de sous-titres corrigés d'un chapitre ; dit ce qu'il faut refaire."""
        from . import corrections
        corps = await request.json()
        try:
            return corrections.enregistrer(dossier_video(vid), sid, corps.get("champs"), corps.get("sous_titres"))
        except (KeyError, FileNotFoundError) as e:
            raise HTTPException(400, str(e).strip("'\""))

    @app.post("/api/videos/{vid}/refaire")
    async def api_refaire(vid: str, request: Request):
        """Refait la miniature, le film ou le texte YouTube des chapitres corrigés (traitement en file d'attente)."""
        from . import corrections
        dossier_video(vid)
        corps = await request.json()
        try:
            plan_, est = corrections.commande_refaire(vid, corps.get("sections") or [], corps.get("quoi", "film"))
        except ValueError as e:
            raise HTTPException(400, str(e))
        return taches.creer(f"Corrections · {vid}", {"source": f"outputs/{vid}"}, plan_, est)

    # ------------------------------------------------------------------ validation manuelle avant le rendu
    @app.get("/api/videos/{vid}/validation")
    def api_validation(vid: str):
        """Thèmes et mots douteux des chapitres à valider (montage/validation.py)."""
        from montage import validation
        d = dossier_video(vid)
        if not (d / "sections.json").exists():
            raise HTTPException(404, "Pas encore de chapitres pour cette vidéo")
        return {**validation.page(d), "video": vid, "titre": catalogue.fiche(d)["titre"],
                "attente": taches.en_attente_de_validation(f"outputs/{vid}"), "en_file": taches.en_file(f"outputs/{vid}")}

    @app.post("/api/videos/{vid}/validation/continuer")
    async def api_validation_continuer(vid: str, request: Request):
        """Lance la suite du montage (file d'attente). Par défaut : les chapitres validés, une fois tout validé ;
        {"tous": true} : tous les chapitres, y compris ceux pas encore corrigés (correction, puis arrêt pour ta
        validation ; ce qui est déjà fait est repris de son cache)."""
        from montage import validation
        d = dossier_video(vid)
        try:
            tous = bool((await request.json()).get("tous"))
        except ValueError:
            tous = False
        if taches.en_file(f"outputs/{vid}") and (tous or not taches.en_attente_de_validation(f"outputs/{vid}")):
            raise HTTPException(409, "Un traitement de cette vidéo est déjà dans la file (voir Suivi)")
        if not tous and validation.restants(d):
            raise HTTPException(409, "Des chapitres restent à valider")
        if not tous and taches.reprendre_validation(f"outputs/{vid}"):
            return {"reprise": True}
        argv = [sys.executable, "-m", "montage", f"outputs/{vid}", "--tout"]
        demandes = [] if tous else validation.lire(d).get("demandes") or []
        if demandes:
            argv += ["--sections", ",".join(map(str, demandes))]
        plan_ = {"commandes": [{"argv": argv, "libelle": "Montage (pipeline 2)", "pipeline": "montage"}],
                 "sorties": ["films"], "projet": f"outputs/{vid}"}
        n = len(demandes) or catalogue.fiche(d)["chapitres"]
        return {"reprise": True, "tache": taches.creer(f"Montage · {vid}", {"source": f"outputs/{vid}"}, plan_,
                                                        {"temps_s": 900 * n, "disque_go": 0.3 * n, "ram_go": 12})}

    @app.put("/api/videos/{vid}/validation/{sid}/brouillon")
    async def api_brouillon(vid: str, sid: int, request: Request):
        """Sauvegarde progressive de la validation d'un chapitre (rien n'est validé ni appliqué)."""
        from montage import validation
        try:
            return {"maj": validation.sauver_brouillon(dossier_video(vid), sid, await request.json())}
        except ValueError as e:
            raise HTTPException(400, str(e))

    @app.post("/api/videos/{vid}/validation/{sid}")
    async def api_valider_chapitre(vid: str, sid: int, request: Request):
        """Valide un chapitre : thème modifié, décision sur chaque mot douteux, mots à retenir dans le glossaire.
        Le dernier chapitre validé relance le montage qui attendait."""
        from montage import validation
        from . import corrections
        d = dossier_video(vid)
        corps = await request.json()
        try:
            r, (mots, fautes, notes) = validation.valider_chapitre(d, sid, corps.get("theme"),
                                                            {int(k): v for k, v in (corps.get("decisions") or {}).items()},
                                                            contextes={int(k): v for k, v in (corps.get("contextes") or {}).items()})
        except (KeyError, ValueError) as e:
            raise HTTPException(400, str(e).strip("'\""))
        gloss = RACINE / "data" / "glossaire.yaml"
        retenus = [corrections.ajouter_glossaire(m, gloss)["mot"] for m in mots if " " not in m]
        retenus += [f"{f} → {v}" for f, v in fautes.items() if corrections.ajouter_correction_glossaire(f, v, gloss)["ajoute"]]
        retenus += [f"note sur « {m} »" for m, n in notes.items() if corrections.ajouter_note_glossaire(m, n, gloss)]
        reprise = not r["restants"] and taches.reprendre_validation(f"outputs/{vid}") > 0
        return {**r, "retenus": retenus, "reprise": reprise,
                "attente": taches.en_attente_de_validation(f"outputs/{vid}")}

    @app.get("/api/videos/{vid}/ecoute")
    def api_ecoute(vid: str, debut: float, fin: float):
        """Quelques secondes d'audio (MP3) autour d'un mot douteux, pour l'écouter avant de valider."""
        import subprocess
        from fastapi import Response
        d = dossier_video(vid)
        src = d / "audio.wav"
        if not src.exists():
            sec = json.loads((d / "sections.json").read_text(encoding="utf-8"))
            src = RACINE / "data" / sec.get("source", "")
        if not src.is_file():
            raise HTTPException(404, "Audio introuvable (archivé ?)")
        a = max(0.0, debut - 2.0)
        duree = min(max(fin + 1.5 - a, 1.0), 25.0)
        p = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{a:.2f}", "-t", f"{duree:.2f}", "-i", str(src), "-vn",
                            "-ac", "1", "-ar", "22050", "-b:a", "64k", "-f", "mp3", "pipe:1"], capture_output=True, timeout=60)
        if p.returncode or not p.stdout:
            raise HTTPException(500, "Extrait audio impossible")
        return Response(p.stdout, media_type="audio/mpeg", headers={"Cache-Control": "private, max-age=3600"})

    @app.post("/api/glossaire")
    async def api_glossaire(request: Request):
        """Un mot juste refusé à tort (nom propre, sigle) rejoint data/glossaire.yaml."""
        from . import corrections
        try:
            return corrections.ajouter_glossaire((await request.json()).get("mot"), RACINE / "data" / "glossaire.yaml")
        except ValueError as e:
            raise HTTPException(400, str(e))

    @app.get("/api/sorties")
    def api_sorties():
        return {"sorties": sorties.SORTIES, "modules": sorties.MODULES}

    @app.get("/api/options")
    def api_options():
        return options.catalogue(RACINE / "data" / "montage_chaine.yaml")

    @app.get("/api/reglages")
    def api_reglages():
        lire = lambda p: yaml.safe_load((RACINE / p).read_text(encoding="utf-8")) if (RACINE / p).exists() else {}
        reg = lire("data/series.yaml") or {}
        return {"agents": lire("agents/modeles.yaml"), "chaine": lire("data/montage_chaine.yaml"),
                "series": [{"cle": k, "titre_court": v.get("titre_court"), "episodes": len(v.get("episodes") or []),
                            "playlist": v.get("playlist")} for k, v in (reg.get("series") or {}).items()]}

    @app.get("/api/limites")
    def api_limites():
        """Limites des textes (agents/limites.py, data/limites.yaml) : valeurs, défauts, bornes, explications."""
        from agents import limites
        return {"limites": limites.description(RACINE / "data" / "limites.yaml")}

    @app.put("/api/limites")
    async def api_limites_ecrire(request: Request):
        """Enregistre les limites modifiées ({"valeurs": {cle: valeur}}) ; valent pour les prochains traitements."""
        from agents import limites
        try:
            limites.ecrire((await request.json()).get("valeurs") or {}, RACINE / "data" / "limites.yaml")
        except (ValueError, TypeError) as e:
            raise HTTPException(400, str(e))
        return {"limites": limites.description(RACINE / "data" / "limites.yaml")}

    def etats_youtube():
        """Statuts YouTube relus au plus toutes les 10 minutes (une vidéo planifiée passe seule de privé à public)."""
        if not systeme.youtube().get("connecte"):
            return {}
        from montage.publication import actualiser_etats
        return systeme._memo("etats_youtube", 600, lambda: actualiser_etats(RACINE / "outputs"))

    @app.get("/api/publication")
    def api_publication():
        actu = etats_youtube()
        chaine = yaml.safe_load((RACINE / "data/montage_chaine.yaml").read_text(encoding="utf-8")) or {}
        from montage.publication import reglages
        out = []
        for f in catalogue.videos(RACINE / "outputs"):
            if not f["sorties"]["films"] and not f["sorties"]["publies"]:
                continue
            det = catalogue.detail(RACINE / "outputs" / f["id"])
            out.append({"id": f["id"], "titre": f["titre"], "evenement": f["evenement"], "jour": f["jour"], "orateur": f["orateur"], "films": f["sorties"]["films"], "publies": f["sorties"]["publies"],
                        "chapitres": [{k: c[k] for k in ("id", "titre", "youtube_titre", "film", "miniature", "youtube_id",
                                                          "etat_youtube", "publish_at", "publie_le", "publier", "playlists")}
                                      for c in det["chapitres_detail"] if c["film"] or c["youtube_id"]]})
        return {"reglages": reglages(chaine), "videos": out, "youtube": {**systeme.youtube(), "actualisation": actu},
                "quota": {"jour": 10_000, "par_video": 2150}}

    def youtube_requis():
        if not systeme.youtube().get("connecte"):
            raise HTTPException(400, "YouTube non connecté : lance « python -m montage.publication » sur le PC")

    @app.get("/api/publication/playlists")
    async def api_playlists(actualiser: bool = False):
        """Playlists de la chaîne (relues au plus toutes les 10 min, ou tout de suite avec ?actualiser=1)."""
        youtube_requis()
        from montage.publication import playlists_chaine
        if actualiser:
            systeme._cache.pop("playlists_youtube", None)
        res = await asyncio.to_thread(systeme._memo, "playlists_youtube", 600, lambda: {"playlists": playlists_chaine()})
        if "erreur" in res:
            systeme._cache.pop("playlists_youtube", None)
            raise HTTPException(502, f"YouTube : {res['erreur']}")
        return res

    @app.post("/api/publication/playlists")
    async def api_playlist_creer(request: Request):
        """Crée une playlist : {"titre", "visibilite": public|unlisted|private, "description"}."""
        youtube_requis()
        from montage.publication import creer_playlist
        corps = await request.json()
        try:
            pl = await asyncio.to_thread(creer_playlist, corps.get("titre"), corps.get("visibilite") or "public",
                                         corps.get("description") or "")
        except ValueError as e:
            raise HTTPException(400, str(e))
        except Exception as e:
            raise HTTPException(502, f"YouTube : {e}")
        systeme._cache.pop("playlists_youtube", None)
        return {"playlist": pl}

    @app.post("/api/publication/playlists/ajouter")
    async def api_playlists_ajouter(request: Request):
        """Range un chapitre déjà envoyé dans des playlists : {"video", "chapitre", "playlists": [id, ...]}."""
        youtube_requis()
        corps = await request.json()
        vid = str(corps.get("video") or "")
        if not vid or "/" in vid or not chemin_sur(f"outputs/{vid}").is_dir():
            raise HTTPException(404, "Vidéo inconnue")
        from montage.publication import ajouter_playlists
        try:
            entree = await asyncio.to_thread(ajouter_playlists, RACINE / "outputs" / vid, int(corps.get("chapitre")),
                                             list(corps.get("playlists") or []))
        except (ValueError, TypeError) as e:
            raise HTTPException(400, str(e))
        except Exception as e:
            raise HTTPException(502, f"YouTube : {e}")
        systeme._cache.pop("playlists_youtube", None)
        return {"chapitre": entree}

    @app.post("/api/publication/date")
    async def api_publication_date(request: Request):
        """Change la date de sortie d'un chapitre envoyé, pas encore public : {"video", "chapitre", "date":
        "AAAA-MM-JJTHH:MM" (heure du fuseau de la chaîne) ou null = privé sans date}."""
        if not systeme.youtube().get("connecte"):
            raise HTTPException(400, "YouTube non connecté : lance « python -m montage.publication » sur le PC")
        corps = await request.json()
        vid = str(corps.get("video") or "")
        if not vid or "/" in vid or not chemin_sur(f"outputs/{vid}").is_dir():
            raise HTTPException(404, "Vidéo inconnue")
        from montage import publication as pub
        chaine = yaml.safe_load((RACINE / "data/montage_chaine.yaml").read_text(encoding="utf-8")) or {}
        try:
            date = pub.en_utc(corps["date"], pub.reglages(chaine)["fuseau"]) if corps.get("date") else None
            entree = await asyncio.to_thread(pub.changer_date, RACINE / "outputs" / vid, int(corps.get("chapitre")), date)
        except (ValueError, TypeError) as e:
            raise HTTPException(400, str(e))
        except Exception as e:                                       # réseau, quota, jeton expiré
            raise HTTPException(502, f"YouTube : {e}")
        systeme._cache.pop("etats_youtube", None)
        return {"chapitre": entree}

    @app.post("/api/publication/synchroniser")
    async def api_synchroniser(request: Request):
        """Relit tout de suite les statuts YouTube (privé, planifié, public), puis lance en tâche l'étape
        `synchroniser` (titres corrigés dans Studio → textes.yaml) pour une vidéo ou toutes celles déjà envoyées."""
        if not systeme.youtube().get("connecte"):
            raise HTTPException(400, "YouTube non connecté : lance « python -m montage.publication » sur le PC")
        corps = await request.json() if int(request.headers.get("content-length") or 0) else {}
        systeme._cache.pop("etats_youtube", None)
        etats = await asyncio.to_thread(etats_youtube)              # appel réseau : hors de la boucle du serveur
        vid = corps.get("video")
        if vid:
            if "/" in vid or not chemin_sur(f"outputs/{vid}").is_dir():
                raise HTTPException(404, "Vidéo inconnue")
            ids = [vid]
        else:
            ids = [f["id"] for f in catalogue.videos(RACINE / "outputs") if f["sorties"]["publies"]]
        if not ids:
            return {"etats": etats, "tache": None}
        commandes = [{"argv": [sys.executable, "-m", "montage", f"outputs/{i}", "--etapes", "synchroniser"],
                      "libelle": f"Synchronisation YouTube · {i}", "pipeline": "publication"} for i in ids]
        titre = f"Synchronisation YouTube · {vid or f'{len(ids)} vidéo(s)'}"
        pl = {"commandes": commandes, "sorties": [], "projet": f"outputs/{vid}" if vid else None}
        return {"etats": etats, "tache": taches.creer(titre, {"source": f"outputs/{vid}" if vid else ""}, pl,
                                                       {"temps_s": 15 * len(ids), "disque_go": 0, "ram_go": 1})}

    # ------------------------------------------------------------------ stockage (disque SAVE)
    def tache_simple(titre, argv, projet=None, libelle=""):
        pl = {"commandes": [{"argv": argv, "libelle": libelle or titre, "pipeline": "outil"}], "sorties": [], "projet": projet}
        return taches.creer(titre, {"source": projet or ""}, pl, {"temps_s": 300, "disque_go": 0, "ram_go": 1})

    @app.get("/api/stockage")
    def api_stockage():
        from montage import archive
        def ligne(f):
            pc = archive.sur_pc(RACINE / "outputs" / f["id"])
            return {"id": f["id"], "titre": f["titre"], "archive": f["archive"], "pc": pc, "chapitres": f["chapitres"],
                    "films": f["sorties"]["films"], "publies": f["sorties"]["publies"], "en_cours": f["en_cours"]}
        u = shutil.disk_usage(RACINE)
        return {**archive.etat(), "pc_libre_go": round(u.free / 1e9, 1),
                "videos": [ligne(f) for f in catalogue.videos(RACINE / "outputs")]}

    @app.post("/api/stockage/archiver")
    async def api_archiver_lot(request: Request):
        """Archive (ou restaure) plusieurs vidéos à la suite : une seule tâche, une commande par vidéo."""
        corps = await request.json() if int(request.headers.get("content-length") or 0) else {}
        ids = [str(i) for i in corps.get("videos") or []]
        if not ids:
            raise HTTPException(400, "Aucune vidéo choisie")
        for i in ids:
            if "/" in i or not (RACINE / "outputs" / i).is_dir():
                raise HTTPException(404, f"Vidéo inconnue : {i}")
        restaurer = bool(corps.get("restaurer"))
        extra = ["--restaurer"] if restaurer else (["--source"] if corps.get("source") else [])
        cmds = [{"argv": [sys.executable, "-m", "montage.archive", f"outputs/{i}", *extra],
                 "libelle": f"{'Restauration' if restaurer else 'Archivage'} · {i}", "pipeline": "outil"} for i in ids]
        titre = f"{'Restauration' if restaurer else 'Archivage'} · " + (ids[0] if len(ids) == 1 else f"{len(ids)} vidéos")
        systeme._cache.pop("stockage", None)
        return taches.creer(titre, {"source": f"outputs/{ids[0]}" if len(ids) == 1 else ""},
                            {"commandes": cmds, "sorties": [], "projet": f"outputs/{ids[0]}" if len(ids) == 1 else None},
                            {"temps_s": 120 * len(ids), "disque_go": 0, "ram_go": 1})

    @app.post("/api/stockage/monter")
    def api_monter():
        from montage import archive
        ok, msg = archive.monter()
        systeme._cache.pop("stockage", None)
        if not ok:
            raise HTTPException(500, f"Montage impossible : {msg}")
        return {"monte": True, "message": msg}

    @app.post("/api/videos/{vid}/archiver")
    async def api_archiver(vid: str, request: Request):
        d = chemin_sur(f"outputs/{vid}")
        if "/" in vid or not d.is_dir():
            raise HTTPException(404, "Vidéo inconnue")
        corps = await request.json() if int(request.headers.get("content-length") or 0) else {}
        argv = [sys.executable, "-m", "montage.archive", f"outputs/{vid}"]
        if corps.get("restaurer"):
            argv.append("--restaurer")
        elif corps.get("source"):
            argv.append("--source")
        titre = f"{'Restauration' if corps.get('restaurer') else 'Archivage'} · {vid}"
        return tache_simple(titre, argv, f"outputs/{vid}")

    # ------------------------------------------------------------------ apprentissage
    @app.get("/api/apprentissage")
    def api_apprentissage():
        from montage import apprentissage as Ap
        c = Ap.charger()
        regles = Ap.REGLES.read_text(encoding="utf-8") if (RACINE / Ap.REGLES).exists() else ""
        return {"resume": {k: v for k, v in c.items() if k != "paires"}, "regles": regles,
                "corrections": [e for e in c.get("paires", []) if e.get("titre_modifie") or e.get("description_modifiee")]}

    @app.post("/api/apprentissage")
    async def api_apprendre(request: Request):
        corps = await request.json() if int(request.headers.get("content-length") or 0) else {}
        argv = [sys.executable, "-m", "montage.apprentissage"] + (["--regles"] if corps.get("regles") else [])
        return tache_simple("Apprentissage" + (" + règles (Claude)" if corps.get("regles") else ""), argv)

    @app.put("/api/apprentissage/regles")
    async def api_regles(request: Request):
        from montage import apprentissage as Ap
        texte = str((await request.json()).get("texte", ""))
        (RACINE / Ap.REGLES).parent.mkdir(parents=True, exist_ok=True)
        (RACINE / Ap.REGLES).write_text(texte, encoding="utf-8")
        return {"ok": True}

    @app.get("/api/fichier")
    def api_fichier(chemin: str):
        p = chemin_sur(chemin)
        if not p.is_file():
            raise HTTPException(404, "Fichier introuvable")
        return FileResponse(p)

    # ------------------------------------------------------------------ sources
    @app.get("/api/sources/locales")
    def api_locales():
        return {"fichiers": sources.locales(RACINE / "data")}

    @app.post("/api/sources/analyser")
    async def api_analyser(request: Request):
        corps = await request.json()
        src = str(corps.get("source", "")).strip()
        if src and not sources.is_url(src):
            src = str(chemin_sur(src).relative_to(RACINE))
        return await asyncio.to_thread(sources.analyser, src)

    @app.post("/api/sources/envoi")
    async def api_envoi(fichier: UploadFile = File(...)):
        dest_dir = RACINE / "data" / "envois"
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / sources.nom_sur(fichier.filename or "video.mp4")
        if systeme.disque(RACINE)["libre_go"] < 2:
            raise HTTPException(507, "Disque presque plein : libère de la place avant d'envoyer une vidéo.")
        with open(dest, "wb") as out:
            while morceau := await fichier.read(8 << 20):
                out.write(morceau)
        return {"chemin": str(dest.relative_to(RACINE)), "taille_mo": round(dest.stat().st_size / 1e6)}

    # ------------------------------------------------------------------ traitements
    def _plan(corps):
        demande = corps.get("demande") or {}
        src = str(demande.get("source", ""))
        video = None
        if src.startswith("outputs/"):
            d = chemin_sur(src)
            video = catalogue.fiche(d) if d.is_dir() else None
        elif src and not sources.is_url(src):
            chemin_sur(src)
        pl = sorties.plan(demande, video)
        duree = demande.get("duree_s") or (video or {}).get("duree_s") or 0
        est = sorties.estimer(pl, duree, (video or {}).get("chapitres") or None)
        sys_ = systeme.etat()
        est["disque_libre_go"] = sys_["disque"]["libre_go"]
        est["ram_disponible_go"] = round(sys_["memoire"].get("total_mo", 0) / 1024, 1)
        alertes = []
        if est["disque_go"] + 1 > est["disque_libre_go"]:
            fr = lambda x: f"{x:g}".replace(".", ",")
            alertes.append(f"Disque : il faut environ {fr(est['disque_go'])} Go, il en reste {fr(est['disque_libre_go'])}.")
        if autres_calculs():
            alertes.append("Un autre calcul tourne déjà : ce traitement attendra qu'il soit fini.")
        return demande, pl, est, alertes

    @app.post("/api/plan")
    async def api_plan(request: Request):
        demande, pl, est, alertes = _plan(await request.json())
        return {"plan": pl, "estimation": est, "alertes": alertes}

    @app.post("/api/taches")
    async def api_creer(request: Request):
        corps = await request.json()
        demande, pl, est, _ = _plan(corps)
        if not pl["commandes"]:
            raise HTTPException(400, "Rien à faire : tout est déjà prêt (coche « refaire » pour recalculer).")
        titre = corps.get("titre") or Path(str(demande.get("source", ""))).stem or "Traitement"
        return taches.creer(titre, demande, pl, est)

    @app.get("/api/taches")
    def api_taches():
        return {"taches": taches.liste()}

    @app.delete("/api/taches/{tid}")
    def api_annuler(tid: str):
        t = taches.trouver(tid)
        if not t:
            raise HTTPException(404, "Traitement inconnu")
        if t["etat"] in ("en_attente", "en_cours", "a_valider"):
            return taches.annuler(tid)
        taches.supprimer(tid)
        return {"supprime": True}

    @app.post("/api/taches/{tid}/reessayer")
    def api_reessayer(tid: str):
        if not taches.trouver(tid):
            raise HTTPException(404, "Traitement inconnu")
        t = taches.reessayer(tid)
        if t is None:
            raise HTTPException(409, "Ce traitement n'est pas en échec ni arrêté.")
        return t

    @app.get("/api/taches/{tid}/journal")
    def api_journal(tid: str, lignes: int = 300):
        return {"journal": taches.journal(tid, min(lignes, 2000))}

    @app.get("/api/flux")
    async def api_flux(request: Request):
        async def generer():
            while not await request.is_disconnected():
                propres = [t["pid"] for t in taches.taches if t.get("pid") and t["etat"] == "en_cours"]
                actives = progres.actives(RACINE / "outputs")
                suivis = {a["video"] for a in actives}
                ext = [e for e in externes() if e["pid"] not in propres and not any(_meme_groupe(e["pid"], p) for p in propres)
                       and e["video"] not in suivis]
                donnees = {"taches": taches.liste(), "actives": actives, "externes": ext,
                           "systeme": systeme.etat(), "t": time.time()}
                yield f"data: {json.dumps(donnees, ensure_ascii=False, default=str)}\n\n"
                await asyncio.sleep(2)
        return StreamingResponse(generer(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    # ------------------------------------------------------------------ interface construite
    if WEB.exists():
        app.mount("/assets", StaticFiles(directory=WEB / "assets"), name="assets")

        @app.get("/{chemin:path}")
        def page(chemin: str):
            f = WEB / chemin
            if chemin and f.is_file() and f.resolve().is_relative_to(WEB):
                return FileResponse(f)
            return FileResponse(WEB / "index.html")
    else:
        @app.get("/")
        def absente():
            return JSONResponse({"detail": "Interface non construite : cd interface/web && npm install && npm run build"})

    return app
