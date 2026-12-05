"""Publication YouTube automatique (YouTube Data API v3, gratuite) : envoi en PRIVÉ, sortie planifiée ou non.

Mode d'envoi (publication.mode dans data/montage_chaine.yaml, ou choisi à chaque envoi dans l'interface) :
  prive      : reste privé, sans date ; tu publies toi-même dans Studio.
  delai      : privé, puis public `delai_heures` après l'envoi (48 h par défaut), `par_jour` sorties par jour au plus.
  calendrier : privé, puis public à `heure`, `par_jour` par jour, à partir de demain (ou de `premier_jour`).
  dates      : privé, puis public à la date choisie pour chaque chapitre ; un chapitre sans date reste privé sans date.
Quel que soit le mode, un chapitre présent dans `dates` ({chapitre: "AAAA-MM-JJTHH:MM"}, heure locale de `fuseau`,
choisie sur sa ligne dans la page Publication) sort à cette date ; les autres suivent le mode.
Une vidéo envoyée mais pas encore publique change de date avec `changer_date` (page Publication de l'interface).
Playlists de la chaîne : `playlists_chaine` les lit, `creer_playlist` en crée une ; `playlists` ({chapitre: [id de
playlist, ...]}) range chaque chapitre envoyé dans les playlists choisies (50 unités chacune), en plus de celle de sa
série ; `ajouter_playlists` le fait pour un chapitre déjà envoyé.

Tu relis et valides ensuite dans YouTube Studio (titre, description, sous-titres, écran de fin) : rien n'est public
avant la date `publishAt`, et tu peux la changer ou repasser la vidéo en privé à tout moment.

Pour chaque chapitre monté et pas encore envoyé (manifest.json sans `youtube_id`) :
  1. videos.insert : film, titre, description, tags, catégorie, privé + publishAt (≈ 1600 unités de quota)
  2. thumbnails.set : miniature (50)          3. captions.insert : NN_sous_titres_youtube.srt (400)
  4. playlistItems.insert : playlist de la série, créée si besoin (50 + 50)
  5. lien youtu.be noté dans textes.yaml (youtube_lien) et manifest.json
  6. partie précédente de la série déjà en ligne : sa ligne « À suivre » reçoit le lien (videos.update, 50 + 1).
     Seule cette ligne est remplacée dans la description EN LIGNE : tes corrections faites dans Studio sont gardées.
Quota : 10 000 unités par jour, soit ≈ 4 vidéos ; au-delà, arrêt propre et reprise à la relance suivante (cron).

`synchroniser` relit les vidéos en ligne : titre corrigé dans Studio → youtube_titre de textes.yaml ;
statut et date de sortie → manifest.json.

Prérequis (une fois) : un projet Google Cloud avec « YouTube Data API v3 », un identifiant OAuth « application de
bureau » téléchargé dans ~/.config/socialMediaContents/client_secret.json, l'application passée « En production »
(sinon le jeton expire au bout de 7 jours), puis `pip install google-api-python-client google-auth-oauthlib`.
    python -m montage.publication                       # première connexion (navigateur), affiche la chaîne
    python -m montage.publication --essai FILM.mp4 --miniature NN_miniature.jpg   # 15 s en privé planifié
Le jeton est gardé dans ~/.config/socialMediaContents/token_youtube.json (hors du dépôt).
"""
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

DOSSIER_SECRETS = Path.home() / ".config" / "socialMediaContents"
PORTEES = ["https://www.googleapis.com/auth/youtube.force-ssl", "https://www.googleapis.com/auth/youtube.upload"]
COUT = {"insert": 1600, "thumbnail": 50, "caption": 400, "playlist": 50, "playlist_item": 50, "update": 50, "list": 1}
QUOTA_JOUR = 10_000
MODES = ("prive", "delai", "calendrier", "dates")
DEFAUTS = {"mode": "calendrier", "delai_heures": 48, "categorie": "29", "langue": "fr", "heure": "18:00", "fuseau": "Europe/Brussels", "par_jour": 1,
           "premier_jour": "", "dates": {}, "playlists": {}, "playlists_auto": True, "playlist_visibilite": "public", "pour_enfants": False}
RE_A_SUIVRE = re.compile(r"^À suivre : partie \d+.*$", re.M)


# --------------------------------------------------------------------------- fonctions pures
def reglages(chaine):
    """Réglages de publication complétés ; l'ancien `planifier: true/false` vaut mode calendrier / prive."""
    pub = chaine.get("publication") or {}
    reg = {**DEFAUTS, **pub}
    if "mode" not in pub and "planifier" in pub:
        reg["mode"] = "calendrier" if pub["planifier"] else "prive"
    reg["mode"] = str(reg["mode"]).strip().lower()
    if reg["mode"] not in MODES:
        raise ValueError(f"publication.mode « {reg['mode']} » inconnu : {', '.join(MODES)}")
    reg["delai_heures"] = float(reg["delai_heures"])
    if reg["mode"] == "delai" and reg["delai_heures"] < 1:
        raise ValueError("publication.delai_heures : au moins 1 heure (YouTube refuse une date de sortie passée)")
    reg["planifier"] = reg["mode"] != "prive"
    dates = reg["dates"] or {}
    if isinstance(dates, str):                           # --chaine publication.dates='{"3": "2026-12-10T18:00"}'
        dates = json.loads(dates) if dates.strip() else {}
    if not isinstance(dates, dict):
        raise ValueError("publication.dates : {chapitre: \"AAAA-MM-JJTHH:MM\"} attendu")
    reg["dates"] = {int(k): en_utc(v, reg["fuseau"]) for k, v in dates.items() if v}
    pls = reg["playlists"] or {}
    if isinstance(pls, str):                             # --chaine publication.playlists='{"3": ["PL..."]}'
        pls = json.loads(pls) if pls.strip() else {}
    if not isinstance(pls, dict):
        raise ValueError("publication.playlists : {chapitre: [identifiants de playlist]} attendu")
    reg["playlists"] = {int(k): playlists_uniques(v if isinstance(v, list) else [v]) for k, v in pls.items() if v}
    return reg


def playlists_uniques(ids, sauf=()):
    """Identifiants de playlist (ou liens …?list=ID) nettoyés, sans doublon ni ceux de `sauf`, dans l'ordre."""
    out = []
    for x in ids:
        x = str(x or "").strip()
        pid = id_playlist(x) or (x if re.fullmatch(r"[\w-]{10,64}", x) else "")
        if pid and pid not in out and pid not in sauf:
            out.append(pid)
    return out


def en_utc(texte, fuseau):
    """« 2026-12-10T18:00 » (heure locale de `fuseau`) ou ISO avec Z/décalage → « 2026-12-10T17:00:00Z »."""
    try:
        d = datetime.fromisoformat(str(texte).strip().replace(" ", "T").replace("Z", "+00:00"))
    except ValueError:
        raise ValueError(f"date de sortie « {texte} » illisible : AAAA-MM-JJTHH:MM attendu") from None
    if d.tzinfo is None:
        d = d.replace(tzinfo=ZoneInfo(fuseau))
    return d.astimezone(timezone.utc).replace(second=0, microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")


MARGE_MIN = 15                                           # YouTube refuse une date de sortie passée


def date_possible(publish_at, maintenant=None):
    """Date de sortie encore acceptable par YouTube (au moins MARGE_MIN minutes dans le futur) ?"""
    maintenant = maintenant or datetime.now(timezone.utc)
    return datetime.fromisoformat(publish_at.replace("Z", "+00:00")) >= maintenant + timedelta(minutes=MARGE_MIN)


def statut_avec_date(statut, publish_at):
    """Statut YouTube lu (videos.list part=status) → corps de videos.update : privé, `publishAt` changé (None =
    privé sans date), les autres réglages gardés (YouTube remet à défaut ceux qu'on n'envoie pas)."""
    garde = ("embeddable", "license", "publicStatsViewable", "selfDeclaredMadeForKids", "containsSyntheticMedia")
    out = {k: statut[k] for k in garde if k in statut}
    out["privacyStatus"] = "private"
    if publish_at:
        out["publishAt"] = publish_at
    return out


def apres_delai(deja, reg, maintenant=None):
    """Date de sortie (ISO 8601 UTC) d'une vidéo envoyée maintenant en mode « delai » : `delai_heures` plus tard,
    arrondie au quart d'heure suivant, et au moins 24 h / `par_jour` après la dernière sortie déjà planifiée (`deja`)."""
    maintenant = maintenant or datetime.now(timezone.utc)
    date = maintenant + timedelta(hours=reg["delai_heures"])
    if deja:
        derniere = max(datetime.fromisoformat(d.replace("Z", "+00:00")) for d in deja)
        date = max(date, derniere + timedelta(hours=24 / max(1, int(reg["par_jour"]))))
    date = date.astimezone(timezone.utc).replace(second=0, microsecond=0)
    if date.minute % 15:
        date += timedelta(minutes=15 - date.minute % 15)
    return date.strftime("%Y-%m-%dT%H:%M:%SZ")


def tags(hashtags, *mots):
    """« #Foi #CMFI » + mots → ["Foi", "CMFI", ...] (sans doublon, 500 caractères au plus au total)."""
    out = []
    for t in [h.lstrip("#") for h in (hashtags or "").split()] + [m for m in mots if m]:
        if t and t.lower() not in {x.lower() for x in out} and sum(len(x) + 1 for x in out) + len(t) < 480:
            out.append(t)
    return out


def creneaux(n, deja, reg, maintenant=None):
    """`n` dates de sortie (ISO 8601 UTC) : `par_jour` vidéos par jour à `heure` (heure locale de `fuseau`),
    après la dernière date déjà planifiée (`deja`) et au plus tôt demain (ou `premier_jour` AAAA-MM-JJ)."""
    tz = ZoneInfo(reg["fuseau"])
    maintenant = maintenant or datetime.now(timezone.utc)
    h, m = map(int, reg["heure"].split(":"))
    jour = (maintenant.astimezone(tz) + timedelta(days=1)).date()
    if reg.get("premier_jour"):
        jour = max(jour, datetime.strptime(reg["premier_jour"], "%Y-%m-%d").date())
    pris = {}
    for d in deja:
        jl = datetime.fromisoformat(d.replace("Z", "+00:00")).astimezone(tz).date()
        pris[jl] = pris.get(jl, 0) + 1
        if jl >= jour:
            jour = jl
    out = []
    while len(out) < n:
        if pris.get(jour, 0) < reg["par_jour"]:
            pris[jour] = pris.get(jour, 0) + 1
            local = datetime(jour.year, jour.month, jour.day, h, m, tzinfo=tz)
            out.append(local.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
        else:
            jour += timedelta(days=1)
    return out


def dates_d_envoi(a_envoyer, deja, reg, maintenant=None):
    """Date de sortie de chaque chapitre à envoyer : celle choisie pour lui (`reg["dates"]`), sinon celle du mode
    (calendrier : créneaux libres autour des dates choisies ; delai : None ici, calculée juste avant l'envoi)."""
    fixes = reg["dates"]
    libres = [sid for sid in a_envoyer if sid not in fixes]
    auto = {}
    if reg["mode"] == "calendrier" and libres:
        auto = dict(zip(libres, creneaux(len(libres), deja + [fixes[s] for s in a_envoyer if s in fixes], reg, maintenant)))
    return [fixes.get(sid) or auto.get(sid) for sid in a_envoyer]


def corps_video(titre, description, tags_, reg, publish_at=None):
    """Métadonnées d'envoi : toujours en privé ; `publish_at` (ISO UTC) = sortie planifiée, None = privé sans date."""
    statut = {"privacyStatus": "private", "selfDeclaredMadeForKids": bool(reg["pour_enfants"]), "embeddable": True}
    if publish_at:
        statut["publishAt"] = publish_at
    return {"snippet": {"title": titre[:100], "description": description[:5000], "tags": tags_,
                        "categoryId": str(reg["categorie"]), "defaultLanguage": reg["langue"],
                        "defaultAudioLanguage": reg["langue"]},
            "status": statut}


def remplacer_a_suivre(description_en_ligne, ligne):
    """Remplace la ligne « À suivre : partie N ... » de la description en ligne (ou l'ajoute avant les chapitres)."""
    if RE_A_SUIVRE.search(description_en_ligne):
        return RE_A_SUIVRE.sub(ligne, description_en_ligne, count=1)
    if "\nChapitres :" in description_en_ligne:
        return description_en_ligne.replace("\nChapitres :", f"\n{ligne}\n\nChapitres :", 1)
    return description_en_ligne.rstrip() + "\n\n" + ligne


def id_playlist(lien):
    m = re.search(r"[?&]list=([\w-]+)", lien or "")
    return m.group(1) if m else ""


# --------------------------------------------------------------------------- API
class QuotaAtteint(Exception):
    pass


def service(interactif=True):
    """Client YouTube. interactif=False (serveur) : pas de fenêtre de connexion, erreur si le jeton manque."""
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build
    jeton, secret = DOSSIER_SECRETS / "token_youtube.json", DOSSIER_SECRETS / "client_secret.json"
    cred = Credentials.from_authorized_user_file(str(jeton), PORTEES) if jeton.exists() else None
    if cred and cred.expired and cred.refresh_token:
        cred.refresh(Request())
    if not cred or not cred.valid:
        if not interactif:
            raise PermissionError("YouTube non connecté : lance « python -m montage.publication » sur le PC")
        if not secret.exists():
            raise FileNotFoundError(f"Identifiant OAuth absent : {secret} (voir l'en-tête de montage/publication.py)")
        cred = InstalledAppFlow.from_client_secrets_file(str(secret), PORTEES).run_local_server(port=0)
    DOSSIER_SECRETS.mkdir(parents=True, exist_ok=True)
    jeton.write_text(cred.to_json(), encoding="utf-8")
    jeton.chmod(0o600)
    return build("youtube", "v3", credentials=cred, cache_discovery=False)


def executer(requete):
    from googleapiclient.errors import HttpError
    try:
        return requete.execute()
    except HttpError as e:
        if e.resp.status == 403 and b"quotaExceeded" in (e.content or b""):
            raise QuotaAtteint() from e
        raise


def envoyer_film(yt, film, corps):
    from googleapiclient.http import MediaFileUpload
    media = MediaFileUpload(str(film), mimetype="video/mp4", chunksize=16 * 1024 * 1024, resumable=True)
    req = yt.videos().insert(part="snippet,status", body=corps, media_body=media)
    rep = None
    from googleapiclient.errors import HttpError
    while rep is None:
        try:
            etat, rep = req.next_chunk()
        except HttpError as e:
            if e.resp.status == 403 and b"quotaExceeded" in (e.content or b""):
                raise QuotaAtteint() from e
            raise
        if etat:
            print(f"   envoi {int(etat.progress() * 100)} %", end="\r", flush=True)
    return rep["id"]


def playlist_de_serie(yt, ctx, cle, reg_pub):
    """Identifiant de la playlist de la série (créée et notée dans series.yaml si `playlists_auto`)."""
    from . import series as S
    serie = ctx.reg["series"][cle]
    pid = id_playlist(serie.get("playlist"))
    if pid or not reg_pub["playlists_auto"]:
        return pid
    rep = executer(yt.playlists().insert(part="snippet,status", body={
        "snippet": {"title": serie["titre_court"], "description": serie["titre"], "defaultLanguage": reg_pub["langue"]},
        "status": {"privacyStatus": reg_pub["playlist_visibilite"]}}))
    serie["playlist"] = f"https://www.youtube.com/playlist?list={rep['id']}"
    S.sauver(ctx.cfg.SERIES_YAML, ctx.reg)
    return rep["id"]


# --------------------------------------------------------------------------- étapes
def manifest(ctx):
    p = ctx.cfg.montage_dir / "manifest.json"
    return p, (json.loads(p.read_text(encoding="utf-8")) if p.exists() else {})


def noter_lien(ctx, sid, video_id):
    """youtube_lien dans textes.yaml (relu juste avant : tes modifications en cours sont gardées)."""
    from . import textes
    path = ctx.cfg.montage_dir / "textes.yaml"
    ctx.doc = textes.charger(path)
    ctx.doc["chapitres"].setdefault(sid, {})["youtube_lien"] = f"https://youtu.be/{video_id}"
    textes.sauver(path, ctx.cfg, ctx.doc, ctx.sections, ctx.reg)


def completer_precedente(yt, ctx, sid, inf, man):
    """La partie précédente déjà en ligne reçoit le lien de celle-ci dans sa ligne « À suivre »."""
    from . import pipeline as P
    if not inf.en_serie or inf.partie < 2:
        return 0
    prec = ctx.reg["series"][inf.cle]["episodes"][inf.partie - 2]
    if prec["video"] == ctx.cfg.video_id:
        vid = (man.get(str(prec["section"])) or {}).get("youtube_id")
    else:                                             # partie précédente dans une autre vidéo (day précédent)
        autre = ctx.cfg.video_dir.parent / prec["video"] / "montage" / "manifest.json"
        vid = (json.loads(autre.read_text()).get(str(prec["section"])) or {}).get("youtube_id") if autre.exists() else None
    if not vid:
        return 0
    lien = P.lien_de(ctx, ctx.cfg.video_id, sid)
    ligne = f"À suivre : partie {inf.partie}, « {inf.titre} » : {lien}"
    rep = executer(yt.videos().list(part="snippet", id=vid))
    if not rep.get("items"):
        return COUT["list"]
    sn = rep["items"][0]["snippet"]
    nouvelle = remplacer_a_suivre(sn.get("description", ""), ligne)
    if nouvelle != sn.get("description", ""):
        corps = {"id": vid, "snippet": {"title": sn["title"], "description": nouvelle, "categoryId": sn["categoryId"],
                                        "tags": sn.get("tags", []), "defaultLanguage": sn.get("defaultLanguage", "fr")}}
        executer(yt.videos().update(part="snippet", body=corps))
        print(f"   partie précédente ({vid}) : lien « À suivre » ajouté")
        return COUT["list"] + COUT["update"]
    return COUT["list"]


def etape_publication(ctx, maxi=None):
    """Envoie en privé les chapitres montés pas encore envoyés, dans l'ordre, jusqu'au quota.

    publication.mode (data/montage_chaine.yaml ou --chaine) : « prive » = sans date, « delai » = public `delai_heures`
    après l'envoi, « calendrier » = public à `heure`, `par_jour` par jour (voir l'en-tête du module)."""
    from . import pipeline as P
    reg_pub = reglages(ctx.chaine)
    path_man, man = manifest(ctx)
    a_envoyer = [sid for sid in P.chapitres(ctx)
                 if P.nom_film(ctx, sid).exists() and not (man.get(str(sid)) or {}).get("youtube_id")]
    if maxi:
        a_envoyer = a_envoyer[:maxi]
    if not a_envoyer:
        print("Publication : rien à envoyer (tout est déjà sur YouTube, ou aucun film monté).")
        return
    deja = [v["publish_at"] for v in man.values() if isinstance(v, dict) and v.get("publish_at")]
    dates = dates_d_envoi(a_envoyer, deja, reg_pub)  # « delai » : date calculée au moment de chaque envoi
    yt = service()
    depense = 0
    from decoupage import progression as prog
    for k, (sid, date) in enumerate(zip(a_envoyer, dates)):
        prog.avance(k, len(a_envoyer), f"chapitre {sid} · envoi", force=True)
        inf = P.infos(ctx, sid)
        titre, description = P.titre_description(ctx, sid, inf)
        t = tags(ctx.chaine["chaine"].get("hashtags", ""), inf.serie["titre_court"] if inf.en_serie else "",
                 ctx.doc["video"].get("evenement", ""), ctx.doc["video"].get("orateur", ""))
        choisies = reg_pub["playlists"].get(sid, [])
        cout = (COUT["insert"] + COUT["thumbnail"] + COUT["caption"] + COUT["playlist_item"] * (1 + len(choisies))
                + COUT["update"])
        if depense + cout > QUOTA_JOUR:
            print(f"Quota du jour presque atteint : reprise à la prochaine relance (chapitres restants : "
                  f"{a_envoyer[a_envoyer.index(sid):]}).")
            break
        if reg_pub["mode"] == "delai" and sid not in reg_pub["dates"]:   # l'envoi prend du temps : date prise juste avant
            date = apres_delai(deja, reg_pub)
            deja.append(date)
        if date and not date_possible(date):            # date choisie déjà passée (ex. reprise après le quota)
            print(f"Chapitre {sid} : date de sortie {date} passée ou trop proche : envoyé privé SANS date, "
                  "à reprogrammer dans la page Publication ou dans Studio.")
            date = None
        sortie = f"sortie planifiée {date}" if date else "sans date de sortie"
        print(f"Chapitre {sid} : envoi « {titre} » ({sortie}) ...", flush=True)
        try:
            vid = envoyer_film(yt, P.nom_film(ctx, sid), corps_video(titre, description, t, reg_pub, date))
            depense += COUT["insert"]
            entree = man.setdefault(str(sid), {})
            entree.update({"youtube_id": vid, "publish_at": date, "titre_envoye": titre})
            path_man.write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
            noter_lien(ctx, sid, vid)
            mini = ctx.cfg.montage_dir / f"{sid:02d}_miniature.jpg"
            if mini.exists():
                from googleapiclient.http import MediaFileUpload
                executer(yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(str(mini), mimetype="image/jpeg")))
                depense += COUT["thumbnail"]
            srt = ctx.cfg.montage_dir / f"{sid:02d}_sous_titres_youtube.srt"
            if srt.exists():
                from googleapiclient.http import MediaFileUpload
                executer(yt.captions().insert(part="snippet", body={"snippet": {
                    "videoId": vid, "language": reg_pub["langue"], "name": "Français", "isDraft": False}},
                    media_body=MediaFileUpload(str(srt), mimetype="application/octet-stream")))
                depense += COUT["caption"]
            serie = playlist_de_serie(yt, ctx, inf.cle, reg_pub) if inf.en_serie else None
            if serie:
                executer(yt.playlistItems().insert(part="snippet", body={"snippet": {
                    "playlistId": serie, "resourceId": {"kind": "youtube#video", "videoId": vid}}}))
                depense += COUT["playlist_item"]
            ajoutees = ranger(yt, vid, playlists_uniques(choisies, sauf=[serie]))
            depense += COUT["playlist_item"] * len(choisies)
            if serie or ajoutees:
                entree["playlists"] = [p for p in [serie, *ajoutees] if p]
                path_man.write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
            depense += completer_precedente(yt, ctx, sid, inf, man)
            print(f"   https://youtu.be/{vid} · privé, {sortie}")
        except QuotaAtteint:
            print("Quota YouTube atteint : reprise à la prochaine relance.")
            break
    print(f"Quota utilisé dans cette session : ≈ {depense} / {QUOTA_JOUR} unités.")


def synchroniser(ctx):
    """Relit les vidéos envoyées : titre corrigé dans Studio → youtube_titre ; statut et date → manifest.json."""
    from . import textes
    path_man, man = manifest(ctx)
    ids = {sid: v["youtube_id"] for sid, v in man.items() if isinstance(v, dict) and v.get("youtube_id")}
    if not ids:
        print("Synchronisation : aucune vidéo envoyée.")
        return
    yt = service()
    path = ctx.cfg.montage_dir / "textes.yaml"
    ctx.doc = textes.charger(path)
    vus = {}
    liste = list(ids.items())
    for i in range(0, len(liste), 50):
        rep = executer(yt.videos().list(part="snippet,status", id=",".join(v for _, v in liste[i:i + 50])))
        vus.update({it["id"]: it for it in rep.get("items", [])})
    for sid, vid in ids.items():
        it = vus.get(vid)
        if not it:
            man[sid]["etat"] = "supprimée ou introuvable"
            continue
        man[sid].update({"etat": it["status"]["privacyStatus"], "publish_at": it["status"].get("publishAt", man[sid].get("publish_at")),
                         "description_en_ligne": it["snippet"]["description"]})
        if it["status"]["privacyStatus"] == "public":
            man[sid]["publie_le"] = it["snippet"].get("publishedAt")
        c = ctx.doc["chapitres"].setdefault(int(sid), {})
        if it["snippet"]["title"] != c.get("youtube_titre"):
            print(f"Chapitre {sid} : titre repris de YouTube « {it['snippet']['title']} »")
            c["youtube_titre"] = it["snippet"]["title"]
    textes.sauver(path, ctx.cfg, ctx.doc, ctx.sections, ctx.reg)
    path_man.write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Synchronisation : {len(vus)} vidéo(s) relue(s).")


def appliquer_etats(man, vus):
    """Met à jour statut, date de sortie et date de publication (`publie_le`, vidéo publique : snippet.publishedAt)
    dans un manifest d'après {youtube_id: status (+ "publishedAt")} ; True si changé."""
    change = False
    for v in man.values():
        if not isinstance(v, dict) or not v.get("youtube_id"):
            continue
        st = vus.get(v["youtube_id"])
        nouveau = ({"etat": "supprimée ou introuvable"} if st is None else
                   {"etat": st.get("privacyStatus"), "publish_at": st.get("publishAt", v.get("publish_at"))})
        if st and st.get("privacyStatus") == "public" and st.get("publishedAt"):
            nouveau["publie_le"] = st["publishedAt"]
        if any(v.get(k) != x for k, x in nouveau.items()):
            v.update(nouveau)
            change = True
    return change


def ranger(yt, vid, pids):
    """Ajoute la vidéo à chaque playlist ; une playlist supprimée ou refusée n'arrête pas l'envoi. → ids ajoutés."""
    from googleapiclient.errors import HttpError
    ok = []
    for pid in pids:
        try:
            executer(yt.playlistItems().insert(part="snippet", body={"snippet": {
                "playlistId": pid, "resourceId": {"kind": "youtube#video", "videoId": vid}}}))
            ok.append(pid)
            print(f"   ajoutée à la playlist {pid}")
        except HttpError as e:
            print(f"   playlist {pid} : ajout refusé ({e.resp.status}), vidéo envoyée quand même")
    return ok


def playlists_chaine():
    """Playlists de la chaîne connectée (1 unité par lot de 50), triées par titre."""
    yt = service(interactif=False)
    out, page = [], None
    while True:
        rep = executer(yt.playlists().list(part="snippet,status,contentDetails", mine=True, maxResults=50, pageToken=page))
        for it in rep.get("items", []):
            mini = (it["snippet"].get("thumbnails") or {}).get("medium") or (it["snippet"].get("thumbnails") or {}).get("default") or {}
            out.append({"id": it["id"], "titre": it["snippet"]["title"], "visibilite": it["status"]["privacyStatus"],
                        "videos": it["contentDetails"].get("itemCount", 0), "miniature": mini.get("url")})
        page = rep.get("nextPageToken")
        if not page:
            return sorted(out, key=lambda p: p["titre"].lower())


def creer_playlist(titre, visibilite="public", description="", langue="fr"):
    """Crée une playlist sur la chaîne (50 unités) ; renvoie sa description comme `playlists_chaine`."""
    titre = (titre or "").strip()
    if not titre:
        raise ValueError("titre de la playlist vide")
    if len(titre) > 150:
        raise ValueError("titre de la playlist trop long (150 caractères au plus)")
    if visibilite not in ("public", "unlisted", "private"):
        raise ValueError(f"visibilité « {visibilite} » inconnue : public, unlisted ou private")
    yt = service(interactif=False)
    rep = executer(yt.playlists().insert(part="snippet,status", body={
        "snippet": {"title": titre, "description": (description or "").strip()[:5000], "defaultLanguage": langue},
        "status": {"privacyStatus": visibilite}}))
    return {"id": rep["id"], "titre": titre, "visibilite": visibilite, "videos": 0, "miniature": None}


def ajouter_playlists(video_dir, sid, pids):
    """Range un chapitre déjà envoyé dans des playlists (50 unités chacune) ; note-les dans manifest.json."""
    p = Path(video_dir) / "montage" / "manifest.json"
    man = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    vid = (man.get(str(sid)) or {}).get("youtube_id")
    if not vid:
        raise ValueError(f"chapitre {sid} : pas encore envoyé sur YouTube")
    deja = man[str(sid)].get("playlists") or []
    nouvelles = playlists_uniques(pids, sauf=deja)
    if not nouvelles:
        return man[str(sid)]
    ok = ranger(service(interactif=False), vid, nouvelles)
    if not ok:
        raise ValueError("YouTube a refusé l'ajout (playlist supprimée ?)")
    man = json.loads(p.read_text(encoding="utf-8"))
    man[str(sid)]["playlists"] = deja + ok
    p.write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
    return man[str(sid)]


def changer_date(video_dir, sid, publish_at):
    """Change la date de sortie d'un chapitre envoyé mais pas encore public (None = privé sans date).
    Coût : 1 (lecture du statut) + 50 (videos.update) unités. Met manifest.json à jour ; renvoie son entrée."""
    p = Path(video_dir) / "montage" / "manifest.json"
    man = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    entree = man.get(str(sid)) or {}
    vid = entree.get("youtube_id")
    if not vid:
        raise ValueError(f"chapitre {sid} : pas encore envoyé sur YouTube")
    if publish_at and not date_possible(publish_at):
        raise ValueError(f"date de sortie passée ou dans moins de {MARGE_MIN} minutes")
    yt = service(interactif=False)
    rep = executer(yt.videos().list(part="status", id=vid))
    if not rep.get("items"):
        raise ValueError("vidéo introuvable sur YouTube (supprimée ?)")
    statut = rep["items"][0]["status"]
    if statut.get("privacyStatus") != "private":
        raise ValueError(f"vidéo déjà {statut.get('privacyStatus')} : sa date de sortie ne se change plus")
    nouveau = executer(yt.videos().update(part="status", body={"id": vid, "status": statut_avec_date(statut, publish_at)}))
    man = json.loads(p.read_text(encoding="utf-8"))                # relu : un envoi en cours n'est pas écrasé
    man[str(sid)].update({"etat": "private", "publish_at": nouveau.get("status", {}).get("publishAt")})
    p.write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
    return man[str(sid)]


def actualiser_etats(racine="outputs"):
    """Relit le statut (privé, public, planifié...) de toutes les vidéos envoyées, sans toucher aux textes.
    Coût : 1 unité de quota par lot de 50 vidéos (part snippet,status : même coût). Sans fenêtre de connexion (appelé par l'interface)."""
    chemins = sorted(Path(racine).glob("*/montage/manifest.json"))
    ids = sorted({v["youtube_id"] for p in chemins for v in json.loads(p.read_text(encoding="utf-8")).values()
                  if isinstance(v, dict) and v.get("youtube_id")})
    if not ids:
        return {"videos": 0}
    yt = service(interactif=False)
    vus = {}
    for i in range(0, len(ids), 50):
        rep = executer(yt.videos().list(part="snippet,status", id=",".join(ids[i:i + 50])))
        vus.update({it["id"]: {**it["status"], "publishedAt": it["snippet"].get("publishedAt")} for it in rep.get("items", [])})
    for p in chemins:                                  # relu après l'appel : un envoi en cours n'est pas écrasé
        man = json.loads(p.read_text(encoding="utf-8"))
        if appliquer_etats(man, vus):
            p.write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"videos": len(ids), "trouvees": len(vus)}


# --------------------------------------------------------------------------- mise en route (une fois)
def connexion():
    """Première connexion : ouvre le navigateur pour ton accord, garde le jeton, affiche la chaîne (1 unité)."""
    yt = service()
    rep = executer(yt.channels().list(part="snippet,status", mine=True))
    for it in rep.get("items", []):
        print(f"Connecté à la chaîne « {it['snippet']['title']} » (id {it['id']}).")
    if not rep.get("items"):
        print("Connecté, mais ce compte Google n'a pas de chaîne YouTube.")
    return yt


def essai_envoi(film, miniature=None, secondes=15, jours=30):
    """Envoie les `secondes` premières secondes de `film` en PRIVÉ, sortie planifiée dans `jours` jours, avec la
    miniature ; affiche le statut lu en retour (≈ 1700 unités). Supprime-la ensuite dans Studio (ou --supprimer ID)."""
    import subprocess
    import tempfile
    from googleapiclient.http import MediaFileUpload
    yt = connexion()
    with tempfile.TemporaryDirectory() as d:
        court = Path(d) / "essai.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(film), "-t", str(secondes), "-c", "copy", str(court)], check=True)
        date = (datetime.now(timezone.utc) + timedelta(days=jours)).strftime("%Y-%m-%dT%H:%M:%SZ")
        corps = corps_video("Essai d'envoi automatique (à supprimer)", "Vidéo d'essai de montage/publication.py.",
                            ["essai"], reglages({}), date)
        vid = envoyer_film(yt, court, corps)
    print(f"\nEnvoyée : https://youtu.be/{vid}")
    if miniature and Path(miniature).exists():
        try:
            executer(yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(str(miniature), mimetype="image/jpeg")))
            print("Miniature : ok")
        except Exception as e:                       # chaîne non validée par téléphone : miniatures refusées
            print(f"Miniature refusée : {str(e)[:200]}")
    it = executer(yt.videos().list(part="status", id=vid))["items"][0]["status"]
    print(f"Statut : {it.get('privacyStatus')} · sortie planifiée : {it.get('publishAt') or 'AUCUNE'} · "
          f"envoi : {it.get('uploadStatus')}" + (f" · refus : {it['rejectionReason']}" if it.get("rejectionReason") else ""))
    print("Vérifie dans YouTube Studio qu'elle n'est pas « verrouillée en privé », puis supprime-la :\n"
          f"   python -m montage.publication --supprimer {vid}")
    return vid


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(prog="python -m montage.publication", description="Mise en route de la publication YouTube.")
    ap.add_argument("--essai", metavar="FILM", help="envoie 15 s de ce film en privé planifié, pour vérifier")
    ap.add_argument("--miniature", help="miniature JPEG pour l'essai")
    ap.add_argument("--supprimer", metavar="ID", help="supprime la vidéo d'essai (50 unités)")
    a = ap.parse_args()
    if a.supprimer:
        executer(service().videos().delete(id=a.supprimer))
        print(f"Vidéo {a.supprimer} supprimée.")
    elif a.essai:
        essai_envoi(a.essai, a.miniature)
    else:
        connexion()
