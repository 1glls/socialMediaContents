"""Film final en un seul passage ffmpeg :

    [extrait fort de l'orateur]  →  intro de marque (se termine sur du blanc)  →  enseignement  →  ending

- l'extrait (6 à 15 s, sous-titré en grand) ouvre la vidéo pour accrocher dès la première seconde ;
- l'enseignement repart du blanc (fondu 0,6 s), coupé directement dans la vidéo source (pas de double compression),
  mis en 1920×1080, sous-titres .ass, bandeau titre / orateur (avec fondus), filigrane, voix à -14 LUFS ;
- fondu enchaîné de 0,5 s (image et son) vers l'ending.

Volume de la voix (chaîne de mixage de la parole) : coupe des graves sous 70 Hz, compresseur doux (les cris et les
chocs de micro d'une prédication en direct ont des crêtes ~20 dB au-dessus du niveau moyen), gain fixe, limiteur.
Le gain est calé par deux mesures EBU R128 (après compression, puis après toute la chaîne) : -14 LUFS à ±0,3 près.

Encodeur : "x264" (CPU) ou "vaapi" (encodeur H.264 matériel de l'iGPU AMD, beaucoup plus rapide).
"""
import json
from pathlib import Path

from decoupage.utils import run

FONDU_ENDING = 0.5
CRETE_DB = -2.0          # crête maximale de la voix (dBFS) ; marge pour les crêtes entre échantillons après AAC
COMPRESSEUR = "highpass=f=70,acompressor=threshold=-30dB:ratio=4:attack=2:release=120:knee=6"
DEVICE_VAAPI = "/dev/dri/renderD128"


def duree(path):
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", path]).stdout
    return float(json.loads(out)["format"]["duration"])


def mesurer_volume(source, debut, duree_s, chaine=""):
    """Volume moyen intégré (LUFS) de l'audio de `source` entre `debut` et `debut + duree_s`, après les filtres
    `chaine` éventuels ; None si silence."""
    af = (f"aresample=48000,{chaine}," if chaine else "") + "ebur128=framelog=quiet"
    r = run(["ffmpeg", "-hide_banner", "-nostats", "-ss", debut, "-t", round(duree_s, 3), "-i", Path(source).resolve(),
             "-vn", "-af", af, "-f", "null", "-"])
    return volume_integre(r.stderr)


def volume_integre(sortie_ebur128):
    """Lit « I: -23.4 LUFS » dans le résumé du filtre ebur128 ; None si absent ou silence (-70 LUFS)."""
    import re
    m = re.findall(r"I:\s+(-?\d+(?:\.\d+)?)\s+LUFS", sortie_ebur128 or "")
    if not m:
        return None
    v = float(m[-1])
    return v if v > -69.0 else None


def filtre_voix(mesure, cible, compresseur=COMPRESSEUR, correction=0.0):
    """Compresseur, gain fixe vers `cible` LUFS (+ `correction`), limiteur de crête (sans remontée auto : level=false).
    `mesure` = volume mesuré APRÈS le compresseur."""
    gain = 0.0 if mesure is None else max(-20.0, min(30.0, cible - mesure + correction))
    limite = round(10 ** (CRETE_DB / 20), 4)
    return (f"{compresseur}," if compresseur else "") + f"volume={gain:.2f}dB,alimiter=limit={limite}:level=false:latency=true"


def filtre_voix_cale(source, debut, duree_s, cible):
    """Filtre de la voix calé en deux mesures : après compression, puis après toute la chaîne (le limiteur rogne
    un peu le volume : on rattrape l'écart, au plus 3 dB)."""
    m1 = mesurer_volume(source, debut, duree_s, COMPRESSEUR)
    if m1 is None:
        return filtre_voix(None, cible)
    m2 = mesurer_volume(source, debut, duree_s, filtre_voix(m1, cible))
    corr = 0.0 if m2 is None else max(-3.0, min(3.0, cible - m2))
    return filtre_voix(m1, cible, correction=corr)


def options_encodage(encodeur, crf, preset, tune=None):
    """Arguments ffmpeg de sortie vidéo. VAAPI : `crf` sert de paramètre de quantification (qp)."""
    if encodeur == "vaapi":
        return ["-c:v", "h264_vaapi", "-rc_mode", "CQP", "-qp", crf, "-profile:v", "high"]
    if encodeur != "x264":
        raise ValueError(f"Encodeur inconnu : {encodeur} (x264 ou vaapi)")
    return ["-c:v", "libx264", "-preset", preset, "-crf", crf, *(["-tune", tune] if tune else []), "-pix_fmt", "yuv420p"]


def _segment_source(i, entree_ass, polices, sortie, fondu):
    """Filtre d'un morceau de la source : 1080p, 30 i/s, sous-titres éventuels, fondu d'entrée."""
    f = f"[{i}:v]scale=1920:1080:flags=lanczos,setsar=1,fps=30,format=yuv420p"
    if entree_ass:
        f += f",ass='{Path(entree_ass).resolve()}'" + (f":fontsdir='{Path(polices).resolve()}'" if polices else "")
    return f + (f",{fondu}" if fondu else "") + f"[{sortie}]"


def assembler(intro, source, debut, fin, ending, sortie, *, extrait=None, ass_extrait=None, ass=None,
              dossier_polices=None, bandeau=None, bandeau_debut=2.0, bandeau_duree=7.0, filigrane=None,
              voix_lufs=-14, crf=24, preset="medium", tune=None, encodeur="vaapi"):
    """`extrait` = (début, fin) en secondes absolues de la source, ou None ; `debut`/`fin` = l'enseignement."""
    if encodeur == "vaapi" and not Path(DEVICE_VAAPI).exists():
        print(f"   {DEVICE_VAAPI} introuvable : encodage x264 (CPU) à la place de vaapi")
        encodeur = "x264"
    sortie = Path(sortie).resolve()
    D = round(fin - debut, 3)
    entrees, filtres, morceaux_v, morceaux_a = [], [], [], []
    n = 0
    if extrait:
        e0, e1 = extrait
        entrees += ["-ss", e0, "-t", round(e1 - e0, 3), "-i", Path(source).resolve()]
        filtres.append(_segment_source(n, ass_extrait, dossier_polices, "ext", "fade=t=in:st=0:d=0.25"))
        voix_ext = filtre_voix_cale(source, e0, e1 - e0, voix_lufs)
        filtres.append(f"[{n}:a]aresample=48000,{voix_ext},"
                       f"afade=t=in:d=0.15,afade=t=out:st={max(0, e1 - e0 - 0.25):.3f}:d=0.25[exta]")
        morceaux_v.append("ext")
        morceaux_a.append("exta")
        n += 1
    entrees += ["-i", Path(intro).resolve()]
    filtres += [f"[{n}:v]fps=30,scale=1920:1080,setsar=1,format=yuv420p[int]", f"[{n}:a]aresample=48000[inta]"]
    morceaux_v.append("int")
    morceaux_a.append("inta")
    n += 1
    entrees += ["-ss", debut, "-t", D, "-i", Path(source).resolve()]
    i_corps = n
    filtres.append(_segment_source(n, ass, dossier_polices, "c0", None))
    n += 1
    entrees += ["-i", Path(ending).resolve()]
    i_end = n
    n += 1
    cour = "c0"
    if filigrane:
        entrees += ["-loop", 1, "-i", Path(filigrane).resolve()]
        filtres.append(f"[{n}:v]format=rgba[wm];[{cour}][wm]overlay=W-w-40:H-h-34:shortest=1[c2]")
        cour, n = "c2", n + 1
    if bandeau:
        fin_b = bandeau_debut + bandeau_duree
        entrees += ["-loop", 1, "-t", fin_b + 1, "-i", Path(bandeau).resolve()]
        filtres.append(f"[{n}:v]format=rgba,fade=t=in:st={bandeau_debut}:d=0.45:alpha=1,"
                       f"fade=t=out:st={fin_b - 0.45}:d=0.45:alpha=1[bd];[{cour}][bd]overlay=0:0:eof_action=pass[c3]")
        cour, n = "c3", n + 1
    filtres += [
        f"[{cour}]fade=t=in:st=0:d=0.6:color=white,format=yuv420p[corps]",
        f"[{i_corps}:a]aresample=48000,{filtre_voix_cale(source, debut, D, voix_lufs)},afade=t=in:d=0.4[voix]",
        f"[{i_end}:v]fps=30,scale=1920:1080,setsar=1,format=yuv420p,settb=AVTB[en]",
        f"[{i_end}:a]aresample=48000[ena]",
    ]
    morceaux_v.append("corps")
    morceaux_a.append("voix")
    paires = "".join(f"[{v}][{a}]" for v, a in zip(morceaux_v, morceaux_a))
    filtres.append(f"{paires}concat=n={len(morceaux_v)}:v=1:a=1[cv0][ca]")
    filtres.append("[cv0]fps=30,settb=AVTB[cv]")
    total = (round(extrait[1] - extrait[0], 3) if extrait else 0) + duree(intro) + D
    filtres.append(f"[cv][en]xfade=transition=fade:duration={FONDU_ENDING}:offset={total - FONDU_ENDING:.3f}[v]")
    filtres.append(f"[ca][ena]acrossfade=d={FONDU_ENDING}[a]")
    sortie_v, materiel = "[v]", []
    if encodeur == "vaapi":                       # filtres sur le CPU (agrandissement, .ass), puis envoi vers l'iGPU
        filtres.append("[v]format=nv12,hwupload[vh]")
        sortie_v, materiel = "[vh]", ["-init_hw_device", f"vaapi=va:{DEVICE_VAAPI}", "-filter_hw_device", "va"]
    cmd = ["ffmpeg", "-v", "error", "-y", *materiel, *entrees, "-filter_complex", ";".join(filtres),
           "-map", sortie_v, "-map", "[a]", *options_encodage(encodeur, crf, preset, tune), "-r", 30,
           "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", sortie]
    sortie.parent.mkdir(parents=True, exist_ok=True)
    run(cmd)
    return sortie
