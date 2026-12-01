"""Graphismes fixes (Pillow) : bandeau titre / orateur, filigrane du logo, miniature YouTube."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

OR = (242, 196, 109)


def couleur(hexa):
    h = hexa.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def police(polices, poids, taille):
    return ImageFont.truetype(str(polices[poids]), taille)


def ajuster(draw, texte, polices, poids, taille, largeur_max, taille_min=26):
    """Plus grande taille (≤ taille) pour que `texte` tienne dans `largeur_max` px."""
    while taille > taille_min and draw.textlength(texte, font=police(polices, poids, taille)) > largeur_max:
        taille -= 2
    return police(polices, poids, taille)


def bandeau(titre, sous_titre, polices, out, accent="#F2C46D", y=640):
    """Bandeau bas gauche (1920×1080 transparent) : filet doré, titre du chapitre, ligne orateur / série."""
    acc = couleur(accent)
    im = Image.new("RGBA", (1920, 1080), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    x = 110
    sous_titre = (sous_titre or "").upper()
    f_titre = ajuster(d, titre, polices, 800, 50, 1150)
    f_sous = police(polices, 600, 30)
    lt = d.textlength(titre, font=f_titre)
    ls = d.textlength(sous_titre, font=f_sous) if sous_titre else 0
    w = int(max(lt, ls) + 80)
    h = 150 if sous_titre else 100
    fond = Image.new("RGBA", (1920, 1080), (0, 0, 0, 0))
    fd = ImageDraw.Draw(fond)
    fd.rounded_rectangle((x - 30, y - 22, x - 30 + w, y - 22 + h), radius=14, fill=(10, 8, 18, 200))
    fond = fond.filter(ImageFilter.GaussianBlur(0.6))
    im.alpha_composite(fond)
    d = ImageDraw.Draw(im)
    d.rectangle((x - 30, y - 22, x - 22, y - 22 + h), fill=acc + (255,))
    d.text((x, y - 6), titre, font=f_titre, fill=(255, 255, 255, 255))
    if sous_titre:
        d.text((x, y + 66), sous_titre, font=f_sous, fill=acc + (255,))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    im.save(out)
    return out


def filigrane(logo, out, hauteur=110, opacite=0.55):
    """Logo réduit et semi-transparent, posé en bas à droite pendant l'enseignement."""
    im = Image.open(logo).convert("RGBA")
    im = im.resize((max(1, int(im.width * hauteur / im.height)), hauteur), Image.LANCZOS)
    a = im.getchannel("A").point(lambda v: int(v * opacite))
    im.putalpha(a)
    im.save(out)
    return out


def visages(image_rgb):
    """Visages de face plausibles [(x, y, w, h, netteté)] : dans les 60 % du haut, assez grands."""
    import cv2
    import numpy as np
    gris = cv2.cvtColor(np.asarray(image_rgb), cv2.COLOR_RGB2GRAY)
    H = gris.shape[0]
    det = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    out = []
    for x, y, w, h in det.detectMultiScale(gris, scaleFactor=1.1, minNeighbors=7, minSize=(H // 11, H // 11)):
        if y + h / 2 < 0.6 * H:
            nette = float(cv2.Laplacian(gris[y:y + h, x:x + w], cv2.CV_64F).var())
            out.append((int(x), int(y), int(w), int(h), nette))
    return out


def meilleure_image(images):
    """Parmi des images candidates, celle qui montre le plus grand visage net : (image, visage ou None)."""
    meilleur, score_max = (Image.open(images[0]).convert("RGB"), None), -1.0
    for p in images:
        im = Image.open(p).convert("RGB")
        for v in visages(im):
            score = v[2] * v[3] * min(v[4], 400) ** 0.5
            if v[0] + v[2] / 2 > 0.55 * im.width:     # visage à droite : il serait caché par le texte de la miniature
                score *= 0.15
            if score > score_max:
                meilleur, score_max = (im, v), score
    return meilleur


def gros_plan(im, visage, largeur=1280, hauteur=720):
    """Recadre sur le visage (≈ 25 % de la hauteur), placé dans le tiers gauche ; sans visage : image entière."""
    if not visage:
        return im.resize((largeur, hauteur), Image.LANCZOS)
    x, y, w, h, _ = visage
    ch = min(im.height, int(h * 4.0))
    cw = min(im.width, int(ch * largeur / hauteur))
    ch = int(cw * hauteur / largeur)
    cx = x + w / 2 + cw * 0.20
    left = int(min(max(cx - cw / 2, 0), im.width - cw))
    top = int(min(max(y + h / 2 - ch * 0.40, 0), im.height - ch))
    return im.crop((left, top, left + cw, top + ch)).resize((largeur, hauteur), Image.LANCZOS)


def miniature(images, texte, surtitre, logo, polices, out, accent="#F2C46D", badge=""):
    """Miniature 1280×720 : gros plan du visage le plus net des `images` candidates, 2-3 mots en très gros à droite,
    badge « PARTIE N », logo."""
    acc = couleur(accent)
    fond = gros_plan(*meilleure_image(images)).filter(ImageFilter.UnsharpMask(radius=2, percent=80))
    voile = Image.new("RGBA", (1280, 720))
    vd = ImageDraw.Draw(voile)
    for x in range(1280):                                         # dégradé : sombre à droite pour le texte
        a = int(30 + 200 * max(0, (x - 420) / 760))
        vd.line([(x, 0), (x, 720)], fill=(8, 6, 16, min(a, 230)))
    im = fond.convert("RGBA")
    im.alpha_composite(voile)
    d = ImageDraw.Draw(im)
    zone_x, zone_w = 600, 640
    taille = 130
    while True:                                                   # le plus gros possible, 3 lignes au plus
        f = police(polices, 900, taille)
        lignes, cour = [], ""
        for m in texte.upper().split():
            essai = (cour + " " + m).strip()
            if d.textlength(essai, font=f) > zone_w and cour:
                lignes.append(cour)
                cour = m
            else:
                cour = essai
        lignes.append(cour)
        trop_large = any(d.textlength(l, font=f) > zone_w for l in lignes)
        if (len(lignes) <= 3 and not trop_large) or taille <= 50:
            break
        taille -= 6
    pas = int(taille * 1.08)
    y = 380 - (len(lignes) * pas) // 2
    if surtitre:
        d.text((zone_x, y - 60), surtitre.upper(), font=police(polices, 700, 32), fill=acc + (255,))
    for i, l in enumerate(lignes):
        coul = acc if i == len(lignes) - 1 and len(lignes) > 1 else (255, 255, 255)
        d.text((zone_x + 4, y + 5), l, font=f, fill=(0, 0, 0, 170))
        d.text((zone_x, y), l, font=f, fill=coul + (255,))
        y += pas
    if badge:
        fb = police(polices, 800, 34)
        lb = int(d.textlength(badge.upper(), font=fb))
        d.rounded_rectangle((zone_x, y + 18, zone_x + lb + 44, y + 78), radius=30, fill=acc + (255,))
        d.text((zone_x + 22, y + 26), badge.upper(), font=fb, fill=(26, 18, 6, 255))
    if logo and Path(logo).exists():
        lg = Image.open(logo).convert("RGBA")
        lg = lg.resize((int(lg.width * 110 / lg.height), 110), Image.LANCZOS)
        im.alpha_composite(lg, (1280 - lg.width - 26, 22))
    im.convert("RGB").save(out, quality=92)
    return out
