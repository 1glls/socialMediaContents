"""Opening et ending : copie d'un gabarit HyperFrames, variables du chapitre, rendu MP4 (refait seulement si une entrée change)."""
import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path


def empreinte(fichiers, variables):
    h = hashlib.sha1(json.dumps(variables, sort_keys=True, ensure_ascii=False).encode())
    for f in sorted(map(str, fichiers)):
        p = Path(f)
        h.update(f"{p.name}:{p.stat().st_size}:{int(p.stat().st_mtime)}".encode())
    return h.hexdigest()[:16]


def inscrire_variables(html, variables):
    """Écrit les valeurs du chapitre comme valeurs par défaut de `data-composition-variables`
    (ainsi l'aperçu `hyperframes snapshot`, qui n'accepte pas de variables, montre les vrais textes)."""
    m = re.search(r"data-composition-variables='(.*?)'", html, re.S)
    if not m:
        return html
    decl = json.loads(m.group(1).replace("&apos;", "'"))
    for d in decl:
        if d["id"] in variables:
            d["default"] = variables[d["id"]]
    texte = json.dumps(decl, ensure_ascii=False, indent=1).replace("'", "&apos;")
    return html[:m.start(1)] + texte + html[m.end(1):]


def preparer_projet(studio, gabarit, dossier, medias, variables):
    """dossier/ = index.html du gabarit (variables inscrites) + assets/vendor, assets/fonts + assets/section/<médias du chapitre>."""
    studio, dossier = Path(studio), Path(dossier)
    (dossier / "assets" / "section").mkdir(parents=True, exist_ok=True)
    html = (studio / "gabarits" / gabarit / "index.html").read_text(encoding="utf-8")
    (dossier / "index.html").write_text(inscrire_variables(html, variables), encoding="utf-8")
    for sous in ("vendor", "fonts"):
        cible = dossier / "assets" / sous
        if not cible.exists():
            shutil.copytree(studio / "assets" / sous, cible, ignore=shutil.ignore_patterns("statiques"))
    for nom, src in medias.items():
        dst = dossier / "assets" / "section" / nom
        if Path(src).resolve() != dst.resolve():
            shutil.copy2(src, dst)
    return dossier


def rendre(cfg, gabarit, dossier, medias, variables, sortie, force=False):
    """Rend `sortie` (MP4 10 s) depuis le gabarit ; ne refait rien si gabarit, médias et variables sont inchangés."""
    dossier, sortie = Path(dossier), Path(sortie)
    studio = Path(cfg.STUDIO_DIR)
    entree = [studio / "gabarits" / gabarit / "index.html", *medias.values()]
    cle = empreinte(entree, variables)
    marque = dossier / ".empreinte"
    if sortie.exists() and marque.exists() and marque.read_text() == cle and not force:
        print(f"   {sortie.name} : à jour")
        return sortie
    preparer_projet(studio, gabarit, dossier, medias, variables)
    (dossier / "variables.json").write_text(json.dumps(variables, ensure_ascii=False, indent=2), encoding="utf-8")
    cmd = ["npx", "--yes", cfg.HYPERFRAMES, "render", "--quiet", "--variables-file", "variables.json",
           "-o", str(sortie.resolve())]
    r = subprocess.run(cmd, cwd=dossier, capture_output=True, text=True)
    if r.returncode != 0 or not sortie.exists():
        raise RuntimeError(f"Rendu HyperFrames échoué ({gabarit}) :\n{(r.stderr or r.stdout)[-2000:]}")
    marque.write_text(cle)
    print(f"   {sortie.name} : rendu")
    return sortie


def apercu(cfg, dossier, instants, sortie):
    """Planche d'images (HyperFrames snapshot) pour relire un opening ou un ending sans le rendre."""
    cmd = ["npx", "--yes", cfg.HYPERFRAMES, "snapshot", "--at", ",".join(str(t) for t in instants)]
    r = subprocess.run(cmd, cwd=dossier, capture_output=True, text=True)
    planches = re.findall(r"(/\S*contact-sheet[^\s]*\.jpg)", r.stdout)
    if planches:
        shutil.copy2(planches[0], sortie)
        return Path(sortie)
    return None
