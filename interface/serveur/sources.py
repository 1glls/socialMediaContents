"""Sources à traiter : vidéos locales de data/, envoi depuis le navigateur, liens YouTube (vidéo ou playlist)."""
import json
import re
import shutil
import subprocess
from pathlib import Path

from decoupage.utils import VIDEO_EXTS, is_url

EXCLUS = {"openings", "endings", "bible", "polices"}       # dossiers de data/ qui ne sont pas des prédications
AUDIO_EXTS = (".mp3", ".m4a", ".wav", ".aac", ".ogg", ".flac")


def duree(chemin):
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(chemin)],
                           capture_output=True, text=True, timeout=20)
        return round(float(r.stdout.strip()))
    except (ValueError, subprocess.SubprocessError, OSError):
        return None


def locales(racine="data"):
    """Vidéos et audios de data/ (deux niveaux), avec taille et durée."""
    out = []
    r = Path(racine)
    for p in sorted(list(r.glob("*")) + list(r.glob("*/*"))):
        if not p.is_file() or p.suffix.lower() not in VIDEO_EXTS + AUDIO_EXTS:
            continue
        if any(part in EXCLUS for part in p.relative_to(r).parts[:-1]):
            continue
        out.append({"chemin": str(p), "nom": p.name, "dossier": str(p.parent.relative_to(r)) if p.parent != r else "",
                    "taille_mo": round(p.stat().st_size / 1e6), "duree_s": duree(p)})
    return out


def analyser_playlist_json(d):
    """Sortie de `yt-dlp -J --flat-playlist` → {type, titre, entrees: [{index, id, titre, duree_s, url, miniature}]}."""
    if d.get("_type") == "playlist" or d.get("entries"):
        entrees = []
        for i, e in enumerate(d.get("entries") or [], 1):
            if not e:
                continue
            vignettes = e.get("thumbnails") or []
            entrees.append({"index": i, "id": e.get("id"), "titre": e.get("title") or e.get("id"),
                            "duree_s": round(e["duration"]) if e.get("duration") else None,
                            "url": e.get("url") or (f"https://www.youtube.com/watch?v={e['id']}" if e.get("id") else None),
                            "miniature": (vignettes[-1].get("url") if vignettes else None),
                            "disponible": e.get("title") not in ("[Private video]", "[Deleted video]")})
        return {"type": "playlist", "titre": d.get("title"), "auteur": d.get("uploader") or d.get("channel"),
                "entrees": entrees}
    return {"type": "video", "titre": d.get("title"), "auteur": d.get("uploader") or d.get("channel"),
            "duree_s": round(d["duration"]) if d.get("duration") else None, "miniature": d.get("thumbnail"),
            "date": d.get("upload_date"), "entrees": []}


def analyser(source, playlist=True):
    """Décrit une source : fichier, dossier de vidéos ou URL (playlist : liste des vidéos à cocher)."""
    source = (source or "").strip()
    if is_url(source):
        if not shutil.which("yt-dlp"):
            return {"erreur": "yt-dlp n'est pas installé (pip install yt-dlp)."}
        url = source
        if playlist and "list=" in source and "/playlist" not in source:
            m = re.search(r"[?&]list=([\w-]+)", source)
            url = f"https://www.youtube.com/playlist?list={m.group(1)}" if m else source
        cmd = ["yt-dlp", "-J", "--flat-playlist" if "/playlist" in url else "--no-playlist", "--skip-download", url]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            d = json.loads(r.stdout)
        except (subprocess.SubprocessError, ValueError, OSError):
            return {"erreur": "Lien illisible : vérifie l'adresse ou ta connexion (yt-dlp)."}
        return {"source": source, "url": url, **analyser_playlist_json(d)}
    p = Path(source)
    if p.is_dir():
        vids = [x for x in sorted(p.iterdir()) if x.suffix.lower() in VIDEO_EXTS + AUDIO_EXTS]
        return {"source": source, "type": "dossier", "titre": p.name,
                "entrees": [{"index": i, "titre": x.name, "duree_s": duree(x), "chemin": str(x)} for i, x in enumerate(vids, 1)]}
    if p.is_file():
        return {"source": source, "type": "fichier", "titre": p.stem, "duree_s": duree(p),
                "taille_mo": round(p.stat().st_size / 1e6), "entrees": []}
    return {"erreur": f"Introuvable : {source}"}


def nom_sur(nom):
    """Nom de fichier sans chemin ni caractère gênant."""
    nom = Path(nom).name
    nom = re.sub(r"[^\w.\- ]+", "_", nom, flags=re.U).strip(" .")
    return nom or "video.mp4"
