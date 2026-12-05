"""Archivage des gros fichiers sur le disque SAVE (plus de place que le disque système).

    python -m montage.archive outputs/cpj2026-day1              # films, rendus, audio → SAVE
    python -m montage.archive outputs/cpj2026-day1 --source     # + la vidéo source de data/
    python -m montage.archive outputs/cpj2026-day1 --restaurer  # tout remettre à sa place (pour remonter un film)
    python -m montage.archive --monter                          # remonter SAVE s'il est démonté (après un redémarrage)

Restent sur le PC : les fichiers légers (textes.yaml, JSON, miniatures, sous-titres, rapport) qui font marcher le
tableau de bord et la publication des textes. outputs/<vidéo>/archive.json liste ce qui est parti et où.
Réglages : bloc `archive` de data/montage_chaine.yaml (dossier, étiquette du disque).
"""
import getpass
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import yaml

DEFAUTS = {"dossier": "/run/media/guillias/SAVE/socialMediaContents", "etiquette": "SAVE", "apres_publication": False}
LISEZMOI = """# socialMediaContents · archives

Fichiers lourds des vidéos traitées par le projet socialMediaContents (PC : ~/Bureau/socialMediaContents),
déplacés ici pour libérer le disque système. Un dossier par vidéo, avec la même organisation que outputs/<vidéo>/ :

- `montage/NN_titre.mp4` : films finaux (déjà publiés ou prêts à l'être) ;
- `montage/NN/` : fichiers de rendu de chaque chapitre (intro, ending, fonds), régénérables ;
- `audio.wav`, `*_chapitres.mp4`, `sections_video/` : fichiers du découpage ;
- `_source/` : la vidéo d'origine (si archivée avec --source).

Les fichiers légers (textes, JSON, miniatures, sous-titres, rapport) restent sur le PC ; `outputs/<vidéo>/archive.json`
y liste ce qui a été déplacé.

## Le disque SAVE n'est pas monté ?

Après un redémarrage, cette partition (NTFS, étiquette SAVE) n'est parfois pas montée. Pour la remonter :

    udisksctl mount -b /dev/disk/by-label/SAVE        # ou : python -m montage.archive --monter

Si le montage échoue avec « wrong fs type » (volume « dirty ») : sudo ntfsfix -d /dev/disk/by-label/SAVE

ou cliquer sur « SAVE » dans le gestionnaire de fichiers. Si Linux refuse (« volume dirty »), démarrer Windows,
l'arrêter complètement (désactiver le démarrage rapide), puis réessayer.

## Remettre une vidéo sur le PC

    python -m montage.archive outputs/<vidéo> --restaurer

(ou le bouton « Restaurer » dans la fiche vidéo de l'interface : python -m interface).
"""


def reglages(chaine_yaml="data/montage_chaine.yaml"):
    try:
        d = yaml.safe_load(Path(chaine_yaml).read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        d = {}
    return {**DEFAUTS, **(d.get("archive") or {})}


def point_de_montage(dossier):
    """Racine du disque qui doit contenir `dossier` (ex. /run/media/guillias/SAVE)."""
    p = Path(dossier)
    for parent in [p, *p.parents]:
        if parent.parent.name == getpass.getuser() or parent.parent == Path("/media"):
            return parent
    return p.parent


def monte(reg=None):
    """Vrai si le disque d'archive est monté (sa racine est un point de montage)."""
    reg = reg or reglages()
    racine = point_de_montage(reg["dossier"])
    return racine.exists() and os.path.ismount(racine)


def monter(reg=None):
    """Monte SAVE par udisksctl (sans mot de passe pour une partition interne de l'utilisateur). Renvoie (ok, message)."""
    reg = reg or reglages()
    if monte(reg):
        return True, "déjà monté"
    dev = Path("/dev/disk/by-label") / reg["etiquette"]
    if not dev.exists():
        return False, f"aucun disque nommé « {reg['etiquette']} »"
    if not shutil.which("udisksctl"):
        return False, "udisksctl introuvable"
    r = subprocess.run(["udisksctl", "mount", "-b", str(dev), "--no-user-interaction"], capture_output=True, text=True,
                       timeout=60)
    if r.returncode == 0 and monte(reg):
        return True, r.stdout.strip()
    if sale(dev):
        return False, (f"le disque {reg['etiquette']} est marqué « à vérifier » (dirty) : Windows ne s'est pas arrêté "
                       f"proprement. Réparer : sudo ntfsfix -d {dev.resolve()} (ou chkdsk /f sous Windows), puis réessayer.")
    return False, (r.stderr or r.stdout).strip()[:300] or "montage impossible"


def sale(dev):
    """Vrai si le noyau vient de refuser cette partition NTFS parce qu'elle est marquée « dirty »."""
    nom = Path(dev).resolve().name
    try:
        r = subprocess.run(["journalctl", "-k", "--since", "-10 min", "--no-pager", "-q"], capture_output=True, text=True,
                           timeout=10)
    except (OSError, subprocess.SubprocessError):
        return False
    return any(nom in l and "dirty" in l for l in r.stdout.splitlines())


def etat(reg=None):
    reg = reg or reglages()
    ok = monte(reg)
    out = {"monte": ok, "dossier": reg["dossier"], "etiquette": reg["etiquette"]}
    if ok:
        u = shutil.disk_usage(point_de_montage(reg["dossier"]))
        out.update(libre_go=round(u.free / 1e9, 1), total_go=round(u.total / 1e9, 1))
    return out


def preparer(reg):
    """Dossier d'archive + README (créés au premier usage)."""
    d = Path(reg["dossier"])
    d.mkdir(parents=True, exist_ok=True)
    lisez = d / "README.md"
    if not lisez.exists():
        lisez.write_text(LISEZMOI, encoding="utf-8")
    return d


def lourds(video_dir, source=False):
    """Chemins (relatifs à video_dir, ou absolus pour la source) des gros fichiers à archiver."""
    v = Path(video_dir)
    m = v / "montage"
    out = []
    if m.exists():
        out += sorted(p for p in m.glob("[0-9][0-9]_*.mp4"))
        out += sorted(p for p in m.glob("[0-9][0-9]") if p.is_dir())
    out += [p for p in (v / "audio.wav", v / "sections_video") if p.exists()]
    out += sorted(v.glob("*_chapitres.mp4"))
    rel = [str(p.relative_to(v)) for p in out]
    if source:
        try:
            src = Path("data") / json.loads((v / "sections.json").read_text(encoding="utf-8"))["source"]
            if src.exists():
                rel.append(str(src.resolve()))
        except (OSError, ValueError, KeyError):
            pass
    return rel


def taille(p):
    p = Path(p)
    if p.is_file():
        return p.stat().st_size
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())


def sur_pc(video_dir):
    """Place des gros fichiers encore sur le PC : {"go": films/rendus/audio, "films": n, "source_go": vidéo source}."""
    v = Path(video_dir)
    rel = lourds(v)
    src = [e for e in lourds(v, source=True) if os.path.isabs(e)]
    return {"go": round(sum(taille(v / e) for e in rel) / 1e9, 2),
            "films": sum(1 for e in rel if e.startswith("montage/") and e.endswith(".mp4")),
            "source_go": round(sum(taille(e) for e in src) / 1e9, 2)}


def _journal(video_dir):
    try:
        return json.loads((Path(video_dir) / "archive.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"fichiers": []}


def archiver(video_dir, source=False, reg=None):
    from decoupage import progression as prog
    reg = reg or reglages()
    ok, msg = monter(reg)
    if not ok:
        raise RuntimeError(f"disque d'archive non monté : {msg}")
    v = Path(video_dir)
    dest = preparer(reg) / v.name
    elements = lourds(v, source)
    journal = _journal(v)
    deja = {f["chemin"] for f in journal["fichiers"]}
    total = sum(taille(Path(e) if os.path.isabs(e) else v / e) for e in elements)
    libre = shutil.disk_usage(point_de_montage(reg["dossier"])).free
    if total > libre - 1e9:
        raise RuntimeError(f"pas assez de place sur {reg['etiquette']} ({total / 1e9:.1f} Go à déplacer)")
    prog.etape("archive", n=len(elements))
    for k, e in enumerate(elements):
        absolu = os.path.isabs(e)
        src = Path(e) if absolu else v / e
        cible = dest / "_source" / src.name if absolu else dest / e
        prog.avance(k, len(elements), f"{src.name} → {reg['etiquette']}", force=True)
        cible.parent.mkdir(parents=True, exist_ok=True)
        t = taille(src)
        if cible.exists() and cible.is_dir() and src.is_dir():      # dossier déjà en partie archivé : fusion
            shutil.copytree(src, cible, dirs_exist_ok=True)
            shutil.rmtree(src)
        else:
            shutil.move(str(src), str(cible))
        if e not in deja:
            journal["fichiers"].append({"chemin": e, "archive": str(cible), "taille": t})
        print(f"{e} → {cible} ({t / 1e6:.0f} Mo)", flush=True)
    journal.update(dossier=str(dest), date=time.strftime("%Y-%m-%d %H:%M"))
    (v / "archive.json").write_text(json.dumps(journal, ensure_ascii=False, indent=1), encoding="utf-8")
    prog.fin_etape()
    print(f"Archivé : {len(elements)} éléments, {total / 1e9:.2f} Go libérés sur le PC → {dest}")
    return total


def restaurer(video_dir, reg=None):
    from decoupage import progression as prog
    reg = reg or reglages()
    ok, msg = monter(reg)
    if not ok:
        raise RuntimeError(f"disque d'archive non monté : {msg}")
    v = Path(video_dir)
    journal = _journal(v)
    fichiers = journal["fichiers"]
    prog.etape("restauration", n=len(fichiers))
    restants = []
    for k, f in enumerate(fichiers):
        src = Path(f["archive"])
        cible = Path(f["chemin"]) if os.path.isabs(f["chemin"]) else v / f["chemin"]
        prog.avance(k, len(fichiers), f"{src.name} → PC", force=True)
        if not src.exists():
            restants.append(f)
            print(f"introuvable sur {reg['etiquette']} : {src}")
            continue
        if shutil.disk_usage(".").free < taille(src) + 1e9:
            restants.append(f)
            print(f"place insuffisante sur le PC pour {src.name}")
            continue
        cible.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(cible))
        print(f"{src} → {cible}", flush=True)
    journal["fichiers"] = restants
    if restants:
        (v / "archive.json").write_text(json.dumps(journal, ensure_ascii=False, indent=1), encoding="utf-8")
    else:
        (v / "archive.json").unlink(missing_ok=True)
    prog.fin_etape()


if __name__ == "__main__":
    import argparse
    from decoupage import progression as prog
    ap = argparse.ArgumentParser(prog="python -m montage.archive", description="Archivage des gros fichiers sur SAVE.")
    ap.add_argument("video_dir", nargs="?", help="dossier de la vidéo, ex. outputs/cpj2026-day1")
    ap.add_argument("--source", action="store_true", help="archiver aussi la vidéo source (data/)")
    ap.add_argument("--restaurer", action="store_true", help="remettre les fichiers archivés sur le PC")
    ap.add_argument("--monter", action="store_true", help="seulement remonter le disque d'archive")
    a = ap.parse_args()
    if a.monter or not a.video_dir:
        ok, msg = monter()
        print(("Monté : " if ok else "Échec : ") + msg)
        raise SystemExit(0 if ok else 1)
    prog.dossier(a.video_dir)
    prog.debut("archive", ["restauration" if a.restaurer else "archive"])
    try:
        restaurer(a.video_dir) if a.restaurer else archiver(a.video_dir, a.source)
    except BaseException as e:
        prog.erreur(str(e))
        raise
    prog.fin()
