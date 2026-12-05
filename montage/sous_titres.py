"""Sous-titres précis : audio du chapitre → faster-whisper (heure de chaque mot) → `sous_titres.srt` (corrigeable) → `.ass` stylé.

Le fichier .srt n'est jamais écrasé s'il existe déjà : corrige-le à la main (fautes, noms propres), puis relance l'assemblage.
"""
import json
import re
from pathlib import Path

from decoupage.utils import run

GLOSSAIRE = "Jésus-Christ, Saint-Esprit, CMCI, CMFI, ZTF, convention, jeûne, réveil, repentance, Alléluia, Amen."


# --------------------------------------------------------------------------- polices
def police_statique(variable, poids, dossier):
    """Instance fixe d'une police variable (ex. Montserrat wght=600 → « Montserrat SemiBold »), pour libass et Pillow."""
    noms = {400: "Regular", 500: "Medium", 600: "SemiBold", 700: "Bold", 800: "ExtraBold", 900: "Black"}
    from fontTools.ttLib import TTFont
    from fontTools.varLib import instancer
    nom = f"Montserrat {noms[poids]}"
    out = Path(dossier) / f"Montserrat-{noms[poids]}.ttf"
    if out.exists():
        return out, nom
    out.parent.mkdir(parents=True, exist_ok=True)
    f = instancer.instantiateVariableFont(TTFont(variable), {"wght": poids})
    t = f["name"]
    for rec in list(t.names):
        if rec.nameID in (1, 4, 16, 17, 6):
            t.removeNames(nameID=rec.nameID)
    t.setName(nom, 1, 3, 1, 0x409)
    t.setName("Regular", 2, 3, 1, 0x409)
    t.setName(nom, 4, 3, 1, 0x409)
    t.setName(nom.replace(" ", "-"), 6, 3, 1, 0x409)
    f["OS/2"].usWeightClass = 400
    f.save(out)
    return out, nom


# --------------------------------------------------------------------------- transcription
MARGE = 45.0       # secondes transcrites en plus de chaque côté du chapitre (pour finir ou commencer une phrase)


def mots_depuis_transcript(transcript, a, b):
    """Mots horodatés entre `a` et `b` (secondes absolues) repris du transcript.json du pipeline 1, ou None
    s'il n'a pas l'heure de chaque mot (anciennes vidéos, sous-titres .vtt importés)."""
    if not isinstance(transcript, dict) or not transcript.get("meta", {}).get("word_timestamps"):
        return None
    mots = [{"start": round(w["s"], 3), "end": round(w["e"], 3), "mot": w["w"].strip()}
            for u in transcript.get("units", []) if u["end"] > a and u["start"] < b
            for w in u.get("words", []) if a <= w["s"] <= b and w["w"].strip()]
    return mots or None


def transcrire_mots(audio_video, debut, fin, out_json, modele="small", marge=MARGE, transcript=None):
    """Mots horodatés du chapitre ± `marge` s, en secondes ABSOLUES de la vidéo source (cache `out_json`).

    Si `transcript` (chemin du transcript.json du pipeline 1) contient l'heure de chaque mot, les mots en sont repris
    (Whisper `medium`, aucun calcul) ; sinon Whisper `modele` est relancé sur la fenêtre du chapitre.
    """
    out_json = Path(out_json)
    a, b = max(0.0, debut - marge), fin + marge
    if out_json.exists():
        d = json.loads(out_json.read_text(encoding="utf-8"))
        if isinstance(d, dict) and d.get("debut", 1e9) <= a + 0.5 and d.get("fin", 0) >= b - 0.5:
            return d["mots"]
    if transcript and Path(transcript).exists():
        mots = mots_depuis_transcript(json.loads(Path(transcript).read_text(encoding="utf-8")), a, b)
        if mots:
            out_json.write_text(json.dumps({"debut": a, "fin": b, "origine": "transcript", "mots": mots},
                                           ensure_ascii=False), encoding="utf-8")
            return mots
    wav = out_json.with_suffix(".wav")
    run(["ffmpeg", "-v", "error", "-y", "-ss", a, "-to", b, "-i", audio_video, "-ac", 1, "-ar", 16000, wav])
    from faster_whisper import WhisperModel
    m = WhisperModel(modele, device="cpu", compute_type="int8")
    segs, _ = m.transcribe(str(wav), language="fr", word_timestamps=True, vad_filter=True,
                           initial_prompt=GLOSSAIRE, beam_size=5)
    mots = [{"start": round(a + w.start, 3), "end": round(a + w.end, 3), "mot": w.word.strip()}
            for s in segs for w in (s.words or []) if w.word.strip()]
    del m
    wav.unlink()
    out_json.write_text(json.dumps({"debut": a, "fin": b, "mots": mots}, ensure_ascii=False), encoding="utf-8")
    return mots


# --------------------------------------------------------------------------- phrases et calage
FIN_PHRASE = re.compile(r"[.?!…]['»\"]?$")


def phrases(mots, pause=1.2):
    """Phrases [(i_début, i_fin)] : coupure après une ponctuation finale ou un silence de plus de `pause` s."""
    out, i0 = [], 0
    for i, w in enumerate(mots):
        dernier = i == len(mots) - 1
        if dernier or FIN_PHRASE.search(w["mot"]) or mots[i + 1]["start"] - w["end"] > pause:
            out.append((i0, i))
            i0 = i + 1
    return out


def caler(mots, debut, fin, coupe_debut=0.0, prolongement=45.0, coupe_fin=None):
    """Bornes de l'enseignement calées sur des phrases complètes (secondes absolues).

    - début : première phrase qui commence à partir de `debut + coupe_debut` (positif : louanges et salutations
      retirées ; négatif : on reprend la fin du chapitre précédent, jusqu'à 45 s) ;
    - fin : si `coupe_fin` (secondes depuis `debut`) est donné, fin de la dernière phrase terminée avant ce moment ;
      sinon on termine la phrase en cours à `fin` (jusqu'à `prolongement` s de plus), ou on s'arrête à la dernière
      phrase complète avant `fin`.
    """
    coupe_debut = coupe_debut or 0.0
    if not mots:
        return debut + coupe_debut, fin if coupe_fin is None else debut + coupe_fin
    ph = phrases(mots)
    cible = debut + coupe_debut
    starts = [mots[i0]["start"] for i0, _ in ph]
    d = next((t for t in starts if t >= cible - 0.3), cible)
    d = max(debut, d - 0.25) if coupe_debut == 0 else d - 0.25
    if coupe_fin is not None:
        limite = debut + coupe_fin
        f = max([mots[j1]["end"] for j0, j1 in ph if mots[j1]["end"] <= limite + 0.3] or [limite]) + 0.5
        return round(max(0.0, d), 2), round(f, 2)
    f = fin
    for i0, i1 in ph:
        if mots[i0]["start"] < fin <= mots[i1]["end"] + 0.6:        # la phrase en cours au moment de la coupure
            f = mots[i1]["end"] + 0.5 if mots[i1]["end"] - fin <= prolongement else \
                max([mots[j1]["end"] for j0, j1 in ph if mots[j1]["end"] <= fin] or [fin]) + 0.5
            break
    return round(max(0.0, d), 2), round(f, 2)


def cues_texte(texte, duree, car_par_ligne=30, lignes_max=2):
    """Sous-titres d'un texte corrigé à la main, répartis sur `duree` s au prorata du nombre de caractères."""
    mots_t = texte.split()
    blocs, cour = [], []
    for m in mots_t:
        essai = " ".join(cour + [m])
        if cour and (len(essai) > car_par_ligne * lignes_max - 4
                     or max(map(len, couper_lignes(essai, car_par_ligne, lignes_max).split("\n"))) > car_par_ligne):
            blocs.append(" ".join(cour))
            cour = []
        cour.append(m)
        if re.search(r"[.?!…:]$", m) and len(" ".join(cour)) > 18:
            blocs.append(" ".join(cour))
            cour = []
    if cour:
        blocs.append(" ".join(cour))
    total = sum(len(b) for b in blocs) or 1
    t, out = 0.0, []
    for b in blocs:
        dt = duree * len(b) / total
        out.append((round(t, 3), round(t + dt - 0.05, 3), couper_lignes(b, car_par_ligne, lignes_max)))
        t += dt
    return out


def mots_entre(mots, t0, t1):
    """Mots compris entre t0 et t1, horaires ramenés à t0."""
    return [{**w, "start": round(w["start"] - t0, 3), "end": round(w["end"] - t0, 3)}
            for w in mots if w["start"] >= t0 - 0.05 and w["end"] <= t1 + 0.05]


# --------------------------------------------------------------------------- découpage en sous-titres
def couper_lignes(texte, car_par_ligne, lignes_max):
    """Coupe un texte en lignes équilibrées (au plus `lignes_max`)."""
    mots = texte.split()
    if len(texte) <= car_par_ligne or lignes_max == 1:
        return texte
    meilleur, cle = texte, (10 ** 9, 0)
    for i in range(1, len(mots)):                       # coupure qui rend la ligne la plus longue la plus courte possible
        a, b = " ".join(mots[:i]), " ".join(mots[i:])
        k = (max(len(a), len(b)), len(b) < len(a))       # à égalité : 2e ligne plus longue (forme en pyramide)
        if k < cle:
            meilleur, cle = a + "\n" + b, k
    return meilleur


def joindre(mots):
    """Recolle les mots de Whisper : « qu » + « 'on » → « qu'on », pas d'espace avant , . ; mais une avant ? ! : (typo française)."""
    texte = ""
    for m in mots:
        if not texte or m[0] in "'’,.)…-" or texte.endswith(("'", "’", "(", "-")):
            texte += m
        elif m[0] in "?!:;":
            texte += "\u00a0" + m
        else:
            texte += " " + m
    return texte


def decouper(mots, car_par_ligne=42, lignes_max=2, duree_max=6.0, pause=0.8):
    """Regroupe les mots en sous-titres : [(début, fin, texte sur 1 ou 2 lignes)]."""
    maxi = car_par_ligne * lignes_max
    cues, cour = [], []

    def fermer():
        if cour:
            cues.append([cour[0]["start"], cour[-1]["end"], joindre([w["mot"] for w in cour])])

    for w in mots:
        if cour:
            texte = joindre([x["mot"] for x in cour + [w]])
            trop_long = (len(texte) > maxi - 4 or w["end"] - cour[0]["start"] > duree_max
                         or max(map(len, couper_lignes(texte, car_par_ligne, lignes_max).split("\n"))) > car_par_ligne)
            silence = w["start"] - cour[-1]["end"] > pause
            fin_phrase = re.search(r"[.?!…]$", cour[-1]["mot"]) and len(joindre([x["mot"] for x in cour])) > 18
            if trop_long or silence or fin_phrase:
                fermer()
                cour = []
        cour.append(w)
    fermer()
    for i, c in enumerate(cues):                       # tient un peu après le dernier mot, sans chevaucher le suivant
        suivant = cues[i + 1][0] if i + 1 < len(cues) else c[1] + 1
        c[1] = round(min(max(c[1] + 0.35, c[0] + 0.9), suivant - 0.04), 3)
        c[2] = couper_lignes(c[2], car_par_ligne, lignes_max)
    return [tuple(c) for c in cues]


FR = set("le la les des un une et est que qui dans pour pas ne nous vous il elle ils je tu de du au aux ce cette sur avec "
         "mais ou donc son sa ses leur notre votre mon ma mes dieu seigneur esprit oui amen c'est j'ai".split())
EN = set("the and is are that which in for not we you he she they i to of an this with but or so his her their our "
         "your my god lord spirit yes it be have has was were will what there people do don't can if when all".split())


def langue(texte):
    """« fr », « en » ou « ? » selon les petits mots les plus fréquents du sous-titre."""
    mots = re.findall(r"[a-zàâçéèêëîïôûùüÿœ']+", texte.lower())
    fr, en = sum(m in FR for m in mots), sum(m in EN for m in mots)
    return "fr" if fr > en else "en" if en > fr else "?"


def etiqueter(mots, fenetre=3):
    """Langue de chaque mot (« fr » / « en »), d'après les petits mots voisins (± `fenetre`)."""
    brut = []
    for w in mots:
        m = re.sub(r"[^a-zàâçéèêëîïôûùüÿœ']", "", w["mot"].lower())
        brut.append(1 if m in FR else -1 if m in EN else 0)
    etiquettes = []
    for i in range(len(mots)):
        v = sum(brut[max(0, i - fenetre):i + fenetre + 1])
        etiquettes.append("fr" if v > 0 else "en" if v < 0 else None)
    for i, e in enumerate(etiquettes):                    # mots sans indice : langue du voisin le plus proche
        if e is None:
            j = next((k for k in range(1, len(mots)) for k in (i - k, i + k) if 0 <= k < len(mots) and etiquettes[k]), None)
            etiquettes[i] = etiquettes[j] if j is not None else "fr"
    return etiquettes


def filtrer_mots(mots, langues):
    """Garde les mots prononcés dans les langues voulues (prédication bilingue : ex. seulement l'interprétation française)."""
    if not langues:
        return mots
    return [w for w, e in zip(mots, etiqueter(mots)) if e in langues]


def _hms(t, sep=","):
    t = max(0.0, t)
    h, m, s = int(t // 3600), int(t // 60 % 60), t % 60
    return f"{h:02d}:{m:02d}:{int(s):02d}{sep}{int(round((s % 1) * 1000)) % 1000:03d}"


def ecrire_srt(cues, path):
    blocs = [f"{i}\n{_hms(a)} --> {_hms(b)}\n{t}\n" for i, (a, b, t) in enumerate(cues, 1)]
    Path(path).write_text("\n".join(blocs), encoding="utf-8")


def lire_srt(path):
    cues = []
    for bloc in re.split(r"\n\s*\n", Path(path).read_text(encoding="utf-8").strip()):
        lignes = bloc.strip().splitlines()
        m = re.match(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)", lignes[1] if len(lignes) > 1 else "")
        if not m:
            continue
        g = [int(x) for x in m.groups()]
        a = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000
        b = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000
        cues.append((a, b, "\n".join(lignes[2:])))
    return cues


def srt_vers_ass(srt, ass, police="Montserrat SemiBold", taille=54, marge_bas=70, contour=3.2, cues=None):
    """Style lisible sur fond clair ou sombre : blanc, contour noir épais, ombre douce."""
    def ass_t(t):
        return _hms(t, ".")[1:-1]          # H:MM:SS.cc
    entete = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{police},{taille},&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,{contour},1.5,2,160,160,{marge_bas},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lignes = [f"Dialogue: 0,{ass_t(a)},{ass_t(b)},Default,,0,0,0,,{t.replace(chr(10), r'\N')}" for a, b, t in (cues if cues is not None else lire_srt(srt))]
    Path(ass).write_text(entete + "\n".join(lignes) + "\n", encoding="utf-8")
    return ass


def preparer_sous_titres(mots, debut, fin, dossier, reglages, force=False, version=""):
    """`sous_titres.srt` de l'enseignement [debut, fin] (secondes absolues), horaires depuis `debut`.

    Le .srt n'est jamais perdu : s'il a été corrigé à la main et que les bornes changent, ses horaires sont décalés.
    `version` : empreinte des corrections de la transcription (montage/correction.py) ; si elle change, le .srt est
    refait, sauf s'il a été corrigé à la main.
    """
    dossier = Path(dossier)
    srt, meta = dossier / "sous_titres.srt", dossier / "sous_titres.json"
    ancien = json.loads(meta.read_text()) if meta.exists() else None
    retouche = srt.exists() and ancien and abs(srt.stat().st_mtime - ancien.get("mtime", 0)) > 1
    if srt.exists() and ancien and not force:
        if abs(ancien["debut"] - debut) < 0.01 and abs(ancien["fin"] - fin) < 0.01 \
                and (ancien.get("version", "") == version or retouche):
            return srt
        if retouche:                                   # corrigé à la main : on décale au lieu de régénérer
            dec = ancien["debut"] - debut
            cues = [(a + dec, b + dec, t) for a, b, t in lire_srt(srt) if 0 <= a + dec < fin - debut]
            ecrire_srt(cues, srt)
            meta.write_text(json.dumps({"debut": debut, "fin": fin, "mtime": srt.stat().st_mtime,
                                        "version": ancien.get("version", "")}))
            return srt
    m = filtrer_mots(mots_entre(mots, debut, fin), reglages.get("langues", ["fr"]))
    ecrire_srt(decouper(m, reglages.get("car_par_ligne", 42), reglages.get("lignes_max", 2),
                        reglages.get("duree_max", 6.0)), srt)
    meta.write_text(json.dumps({"debut": debut, "fin": fin, "mtime": srt.stat().st_mtime, "version": version}))
    return srt
