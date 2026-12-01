"""Médias préparés pour chaque chapitre : extraits de chants, logo, plan de l'orateur ralenti (fond de l'ending)."""
import json
import subprocess
from pathlib import Path

import numpy as np

from decoupage.utils import run

FPS_ANALYSE = 2            # images analysées par seconde pour chercher le plan de l'orateur
DUREE_PLAN = 5.2           # secondes de source ralenties ×2 → 10 s d'ending
HAUT_BAS = 0.14            # part du cadre retirée en haut et en bas (bandeaux TV incrustés)


def dimensions(path):
    out = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
               "-of", "json", path]).stdout
    s = json.loads(out)["streams"][0]
    return int(s["width"]), int(s["height"])


# --------------------------------------------------------------------------- chants
def extrait_chant(chant, out, lufs=-16, duree=10.0, fondu_fin=0.8):  # noqa: D401
    """Extrait `duree` s d'un chant du catalogue (à partir de chant['debut']), volume harmonisé, fondu de fin."""
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    af = (f"loudnorm=I={lufs}:TP=-1.5:LRA=11,afade=t=in:d=0.06,"
          f"afade=t=out:st={duree - fondu_fin}:d={fondu_fin}")
    run(["ffmpeg", "-v", "error", "-y", "-ss", chant["debut"], "-t", duree, "-i", chant["fichier"], "-vn",
         "-af", af, "-ar", 48000, "-c:a", "aac", "-b:a", "192k", out])
    return out


# --------------------------------------------------------------------------- logo
def logo_recadre(src, out):
    """Retire les marges transparentes du logo (il paraît plus grand à hauteur égale)."""
    from PIL import Image
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if not src or not Path(src).exists():
        Image.new("RGBA", (16, 16), (0, 0, 0, 0)).save(out)       # pas de logo : image transparente
        return out
    im = Image.open(src).convert("RGBA")
    boite = im.getchannel("A").point(lambda a: 255 if a > 8 else 0).getbbox()
    (im.crop(boite) if boite else im).save(out)
    return out


# --------------------------------------------------------------------------- plan de l'orateur
def lire_vignettes(source, debut, duree, fps, largeur=16, hauteur=9):
    """Vignettes couleur minuscules (largeur×hauteur) : signature de cadrage de chaque image échantillonnée."""
    cmd = ["ffmpeg", "-v", "error", "-ss", str(debut), "-t", str(duree), "-i", str(source),
           "-vf", f"fps={fps},scale={largeur}:{hauteur}:flags=area,format=rgb24", "-f", "rawvideo", "-"]
    data = subprocess.run(cmd, capture_output=True, check=True).stdout
    taille = largeur * hauteur * 3
    n = len(data) // taille
    return np.frombuffer(data[:n * taille], np.uint8).reshape(n, taille).astype(np.float32)


def cadrage_dominant(sig, seuil=14.0):
    """Signature moyenne du cadrage le plus fréquent (en général la caméra fixe sur l'orateur) et sa part."""
    d = np.concatenate([np.abs(sig[i:i + 200, None, :] - sig[None, :, :]).mean(axis=2) for i in range(0, len(sig), 200)])
    voisins = (d < seuil).sum(axis=1)
    centre = int(np.argmax(voisins))
    return np.median(sig[d[centre] < seuil], axis=0), voisins[centre] / len(sig)


def cadrage_orateur(source, duree_video, cache):
    """Cadrage le plus fréquent de TOUTE la vidéo (calculé une fois, gardé dans `cache`)."""
    cache = Path(cache)
    if cache.exists():
        return np.load(cache)
    ref, part = cadrage_dominant(lire_vignettes(source, 0, duree_video, fps=0.1))
    print(f"Cadrage de l'orateur : {part:.0%} de la vidéo")
    cache.parent.mkdir(parents=True, exist_ok=True)
    np.save(cache, ref)
    return ref


def choisir_plan_orateur(source, debut_section, fin_section, ref):
    """Plan de l'orateur pour l'ending : passage de 5 s sans coupure dans le cadrage `ref`, le plus tard possible
    dans le chapitre, avec un peu de geste.

    Renvoie {"t": seconde dans le chapitre, "cx": centre horizontal du recadrage (0-1), "score": ...}.
    """
    duree = fin_section - debut_section
    sig = lire_vignettes(source, debut_section, duree, fps=FPS_ANALYSE, largeur=32, hauteur=18)
    petit = sig.reshape(len(sig), 18, 32, 3).reshape(len(sig), 9, 2, 16, 2, 3).mean(axis=(2, 4)).reshape(len(sig), -1)
    ecart = np.abs(petit - ref).mean(axis=1)
    mouvement = np.r_[0, np.abs(np.diff(sig, axis=0)).mean(axis=1)]
    n = int(DUREE_PLAN * FPS_ANALYSE) + 1
    meilleur = None
    for i in range(0, len(sig) - n - 2 * FPS_ANALYSE):
        if ecart[i:i + n].max() > 16 or (mouvement[i + 1:i + n] > 18).any():      # hors cadrage ou coupure
            continue
        geste = float(np.clip(mouvement[i + 1:i + n], 0, 6).mean()) / 6
        score = 0.5 * geste + 0.3 * (i / len(sig)) + 0.2 * (1 - ecart[i:i + n].mean() / 16)
        if not meilleur or score > meilleur["score"]:
            meilleur = {"t": round(i / FPS_ANALYSE, 2), "cx": 0.5, "score": round(float(score), 3)}
    if not meilleur:                       # l'orateur n'apparaît pas : plan le plus semblable, sans contrainte
        i = int(np.argmin(ecart[:max(1, len(sig) - n)]))
        meilleur = {"t": round(i / FPS_ANALYSE, 2), "cx": 0.5, "score": 0.0}
    return meilleur


def planche_plan(source, t_source, out, n=5):
    """Planche de contrôle du plan choisi (n images sur 5 s)."""
    run(["ffmpeg", "-v", "error", "-y", "-ss", t_source, "-t", DUREE_PLAN, "-i", source,
         "-vf", f"fps={n / DUREE_PLAN},scale=384:-2,tile={n}x1", "-frames:v", 1, out])
    return out


def fonds_ending(source, t_source, cx, dossier, duree=20.0):
    """Ralenti (images interpolées) du plan de l'orateur jusqu'à `duree` s, recadré sans bandeaux : version nette et floue."""
    dossier = Path(dossier)
    dossier.mkdir(parents=True, exist_ok=True)
    w, h = dimensions(source)
    ch = int(h * (1 - 2 * HAUT_BAS)) // 2 * 2
    cw = min(w, int(ch * 16 / 9)) // 2 * 2
    x = int(min(max(cx * w - cw / 2, 0), w - cw))
    y = int(h * HAUT_BAS)
    brut = dossier / "ralenti_brut.mp4"
    run(["ffmpeg", "-v", "error", "-y", "-ss", t_source, "-t", DUREE_PLAN, "-i", source, "-an",
         "-vf", f"crop={cw}:{ch}:{x}:{y},setpts={duree / (DUREE_PLAN - 0.2):.3f}*PTS,"
                f"minterpolate=fps=30:mi_mode=mci:mc_mode=aobmc:vsbmc=1",
         "-t", duree, "-c:v", "libx264", "-crf", 14, brut])
    commun = "scale=1920:1080:flags=lanczos"
    run(["ffmpeg", "-v", "error", "-y", "-i", brut, "-vf",
         f"{commun},eq=saturation=0.9,colorbalance=rs=0.06:gs=0.02:bs=-0.06",
         "-c:v", "libx264", "-crf", 18, "-g", 30, "-pix_fmt", "yuv420p", dossier / "fond_net.mp4"])
    run(["ffmpeg", "-v", "error", "-y", "-i", brut, "-vf",
         f"{commun},gblur=sigma=14,eq=saturation=0.8:brightness=-0.06,colorbalance=rs=0.10:gs=0.03:bs=-0.10",
         "-c:v", "libx264", "-crf", 18, "-g", 30, "-pix_fmt", "yuv420p", dossier / "fond_flou.mp4"])
    brut.unlink()
    return dossier / "fond_net.mp4", dossier / "fond_flou.mp4"
