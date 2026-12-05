"""Étapes du pipeline 2, appelées une par une par le notebook `montage_video.ipynb`.

    ctx = charger(cfg)          # sections, bornes, réglages de la chaîne, registre des séries
    etape_transcription(ctx)    # mots horodatés de chaque chapitre (Whisper, mis en cache)
    etape_correction(ctx)       # fautes de reconnaissance vocale : glossaire puis agent Correcteur (NN/corrections.json)
    etape_validation(ctx)       # ARRÊT tant que thèmes et corrections ne sont pas validés dans l'interface
    etape_series(ctx)           # data/series.yaml (thèmes qui reviennent), à partir des thèmes validés
    etape_textes(ctx)           # textes.yaml : titres, extrait d'ouverture, début réel, chapitres YouTube (LLM)
    relire(ctx)                 # après TA relecture de textes.yaml
    etape_medias(ctx)           # chants, logo, plan de l'orateur, fonds de l'ending
    etape_apercus(ctx)          # planches d'images de l'intro et de l'ending, sans rendu vidéo
    etape_sous_titres(ctx)      # sous_titres.srt de l'enseignement calé sur des phrases complètes (corrigeable)
    etape_animation(ctx)        # intro.mp4 et ending.mp4 (HyperFrames)
    etape_assemblage(ctx)       # NN_titre.mp4
    etape_exports(ctx)          # miniature, texte YouTube (avec chapitres), .srt pour YouTube, manifest
    etape_relecture(ctx)        # le modèle local relit chaque miniature ; texte refusé → réécrit, miniature refaite
    etape_controle(ctx)         # contrôle technique des films + rapport.md (ce qu'il faut regarder à la publication)

Tous les fichiers d'un chapitre sont dans outputs/<video>/montage/NN/ ; les films finaux dans outputs/<video>/montage/.
"""
import json
import time
from pathlib import Path
from types import SimpleNamespace

import yaml

from decoupage import progression as prog
from decoupage.utils import load_json, run, save_json, slugify
from decoupage.video import video_bounds

from . import (animation, assemblage, controle, correction, graphismes, medias, publication, relecture, series,
               sous_titres, textes, validation)

POLICE_VARIABLE = "studio/assets/fonts/Montserrat.ttf"
DOSSIER_POLICES = "studio/assets/fonts/statiques"
DUREE_INTRO_COURTE = 4.0
DUREE_OPENING_LONG = 10.0


# --------------------------------------------------------------------------- contexte
def charger(cfg):
    d = load_json(cfg.video_dir / "sections.json")
    sections = d["sections"]
    source = Path(cfg.SOURCE) if cfg.SOURCE else Path("data") / d["source"]
    if not source.exists():
        raise FileNotFoundError(f"Vidéo source introuvable : {source} (renseigne SOURCE)")
    chaine = yaml.safe_load(Path(cfg.CHAINE_YAML).read_text(encoding="utf-8"))
    bornes = dict(zip([s["id"] for s in sections], video_bounds(sections, d["duration"])))
    for s in sections:
        s["_debut"], s["_fin"] = bornes[s["id"]]
    polices = {p: sous_titres.police_statique(POLICE_VARIABLE, p, DOSSIER_POLICES)[0] for p in (600, 700, 800, 900)}
    cfg.montage_dir.mkdir(parents=True, exist_ok=True)
    ctx = SimpleNamespace(cfg=cfg, sections=sections, par_id={s["id"]: s for s in sections}, source=source,
                          duree=d["duration"], bornes=bornes, chaine=chaine, polices=polices,
                          reg=series.charger(cfg.SERIES_YAML), doc=textes.charger(cfg.montage_dir / "textes.yaml"))
    print(f"{cfg.video_id} : {len(sections)} chapitres, source {source} · ouverture : {ouverture(ctx)}")
    return ctx


def ouverture(ctx):
    """"extrait" (phrase forte de l'orateur + intro de marque de 4 s) ou "opening" (opening animé de 10 s)."""
    return ctx.chaine.get("ouverture", "extrait")


def chapitres(ctx):
    """Chapitres à traiter : SECTIONS si renseigné, sinon tous ceux marqués `publier: true`."""
    ids = ctx.cfg.SECTIONS or [s["id"] for s in ctx.sections]
    return [i for i in ids if ctx.doc["chapitres"].get(i, {}).get("publier", True) is not False]


def dossier(ctx, sid):
    return ctx.cfg.montage_dir / f"{sid:02d}"


def chant(ctx, cle, usage):
    cle = cle or ctx.chaine[f"chant_{usage}_defaut"]
    if cle not in ctx.chaine["chants"]:
        raise KeyError(f"Chant « {cle} » absent de {ctx.cfg.CHAINE_YAML} (rubrique chants)")
    return cle, ctx.chaine["chants"][cle]


def mots(ctx, sid):
    """Mots horodatés (secondes absolues) du chapitre ± 45 s, corrigés par l'étape `correction` si elle a tourné."""
    return correction.appliquer(mots_bruts(ctx, sid), correction.lire(dossier(ctx, sid) / "corrections.json"))


def mots_bruts(ctx, sid):
    """Mots tels que transcrits : repris du transcript.json du pipeline 1 s'il a l'heure de chaque mot, sinon
    transcrits par Whisper (NN/mots.json, jamais modifié)."""
    a, b = ctx.bornes[sid]
    dossier(ctx, sid).mkdir(parents=True, exist_ok=True)
    return sous_titres.transcrire_mots(ctx.cfg.video_dir / "audio.wav", a, b, dossier(ctx, sid) / "mots.json",
                                       ctx.chaine["sous_titres"].get("modele_whisper", "small"),
                                       transcript=ctx.cfg.video_dir / "transcript.json")


def bornes_calees(ctx, sid):
    """(début, fin) absolus de l'enseignement : coupe_debut de textes.yaml, puis calage sur des phrases complètes."""
    a, b = ctx.bornes[sid]
    c = ctx.doc["chapitres"].get(sid, {})
    return sous_titres.caler(mots(ctx, sid), a, b, textes.secondes(c.get("coupe_debut")) or 0.0,
                             coupe_fin=textes.secondes(c.get("coupe_fin")))


def extrait_absolu(ctx, sid):
    """(début, fin) absolus de l'extrait d'ouverture, ou None."""
    if ouverture(ctx) != "extrait":
        return None
    iv = textes.intervalle(ctx.doc["chapitres"].get(sid, {}).get("extrait"))
    a = ctx.bornes[sid][0]
    return (round(a + iv[0], 2), round(a + iv[1], 2)) if iv else None


def titre_de(ctx, video_id, sid):
    """Titre d'un chapitre (textes.yaml de sa vidéo si rédigé, sinon thème de sections.json)."""
    vdir = ctx.cfg.video_dir.parent / video_id
    t = textes.charger(vdir / "montage" / "textes.yaml")["chapitres"].get(int(sid), {}).get("titre")
    if t:
        return t
    try:
        secs = {s["id"]: s for s in load_json(vdir / "sections.json")["sections"]}
        return textes.theme_sans_partie(secs[int(sid)]["theme"])
    except (FileNotFoundError, KeyError):
        return ""


def infos(ctx, sid):
    """Textes et variables calculés d'un chapitre (série, partie, à suivre, crédits)."""
    c = ctx.doc["chapitres"].get(sid, {})
    v = ctx.doc["video"]
    cle, k, n = series.position(ctx.reg, ctx.cfg.video_id, sid)
    serie = ctx.reg["series"].get(cle) if cle else None
    en_serie = bool(serie and n > 1)
    titre = c.get("titre") or textes.theme_sans_partie(ctx.par_id[sid]["theme"])
    if c.get("surtitre"):
        surtitre = c["surtitre"]
    elif en_serie:                         # « Saisons spirituelles · Partie 3 », ou l'événement si le titre est déjà le nom de la série
        nom = serie["titre_court"] if series.ressemblance(titre, serie["titre_court"]) < 0.8 else v.get("evenement", "")
        surtitre = f"{nom} · Partie {k}".strip(" ·")
    else:
        surtitre = v.get("evenement", "")
    nxt = series.suivant(ctx.reg, cle, k) if en_serie else None
    co, chant_o = chant(ctx, c.get("chant_opening"), "opening")
    ce, chant_e = chant(ctx, c.get("chant_ending"), "ending")
    credits = f"Musiques : {chant_o['titre']} ({chant_o['artiste']}), {chant_e['titre']} ({chant_e['artiste']})"
    if v.get("orateur"):
        credits = f"{v['orateur']}  ·  " + credits
    return SimpleNamespace(c=c, titre=titre, surtitre=surtitre, serie=serie, cle=cle, partie=k, en_serie=en_serie,
                           suivant=nxt, suivant_titre=titre_de(ctx, nxt["video"], nxt["section"]) if nxt else "",
                           chant_o=(co, chant_o), chant_e=(ce, chant_e), credits=credits)


# --------------------------------------------------------------------------- étapes
def suivre(ids, quoi="chapitre"):
    """Parcourt les chapitres en écrivant l'avancement (k/n) pour l'interface."""
    ids = list(ids)
    for k, sid in enumerate(ids):
        prog.avance(k, len(ids), f"{quoi} {sid}", force=True)
        yield sid
    prog.avance(len(ids), len(ids), "", force=True)


def etape_series(ctx):
    ctx.reg = series.mettre_a_jour(ctx.cfg.SERIES_YAML, ctx.cfg.video_id, ctx.sections, ctx.cfg.SIMILARITE_SERIE,
                                   force="series" in ctx.cfg.FORCE)
    for cle, s in ctx.reg["series"].items():
        eps = [e for e in s["episodes"] if e["video"] == ctx.cfg.video_id]
        if eps:
            autres = len(s["episodes"]) - len(eps)
            print(f"  {s['titre_court']:<45} chapitres {', '.join(str(e['section']) for e in eps)}"
                  + (f"  (+{autres} dans d'autres vidéos)" if autres else ""))


def etape_transcription(ctx):
    """Mots horodatés de chaque chapitre choisi, mis en cache dans NN/mots.json : instantané si le transcript.json du
    pipeline 1 a l'heure de chaque mot, sinon Whisper (≈ 3 min pour 20 min de chapitre)."""
    for sid in suivre(chapitres(ctx)):
        t0 = time.time()
        m = mots(ctx, sid)
        print(f"Chapitre {sid} : {len(m)} mots ({time.time() - t0:.0f} s)")


def etape_correction(ctx):
    """Fautes de reconnaissance vocale de chaque chapitre (montage/correction.py) : glossaire, puis agent Correcteur.
    Refait seulement si mots.json a changé ou avec --force correction."""
    mode = ctx.chaine.get("sous_titres", {}).get("correction", "local")
    if mode == "non":
        print("Correction de la transcription désactivée (sous_titres.correction: non).")
        return
    from agents import roles
    from agents.base import sauver_journal
    lex = textes.lexique_de(ctx.cfg)
    if not lex.actif:
        print("Dictionnaire français absent (spylls / hunspell) : correction impossible, étape sautée.")
        return
    langues = ctx.chaine["sous_titres"].get("langues", ["fr"])
    agent = roles.correcteur() if mode == "local" else None
    try:
        for sid in suivre(chapitres(ctx)):
            brut, chemin = mots_bruts(ctx, sid), dossier(ctx, sid) / "corrections.json"
            ancien = correction.lire(chemin)
            deja_valide = ancien and any(e.get("decision") for e in ancien.get("elements", []))
            if ancien and ancien.get("signature") == correction.signature(brut) and "elements" in ancien and (
                    deja_valide or ("correction" not in ctx.cfg.FORCE and (agent is None or ancien.get("mode") == "local"))):
                print(f"Chapitre {sid} : corrections déjà faites {correction.compter(ancien)}"
                      + (" (validées : gardées même avec --force)" if deja_valide else "") + ".")
                continue
            t0 = time.time()
            theme = textes.theme_sans_partie(ctx.par_id[sid].get("theme", ""))
            r = correction.corriger(brut, lex, agent, theme, langues, cle=f"chapitre {sid}")
            correction.ecrire(chemin, {**r, "mode": mode})
            print(f"Chapitre {sid} : {correction.compter(r)} ({time.time() - t0:.0f} s)", flush=True)
            for c in correction.appliquees(r)[:12]:
                print(f"   {c['origine']:<11} « {c['avant']} » → « {c['apres']} »")
    finally:
        if agent is not None and agent.journal:
            sauver_journal(ctx.cfg.montage_dir / "agents_journal.json", agent.journal)


def etape_validation(ctx):
    """Arrêt avant les textes et le rendu tant que les thèmes (Analyste) et les mots douteux (Correcteur) des chapitres
    à monter ne sont pas validés par l'utilisateur (montage/validation.py, page Validation de l'interface)."""
    if not ctx.chaine.get("validation", {}).get("actif", True):
        print("Validation manuelle désactivée (validation.actif: false).")
        return
    ids = chapitres(ctx)
    reste = validation.demander(ctx.cfg.video_dir, ids)
    if reste:
        raise validation.AttenteValidation(
            f"{len(reste)} chapitre(s) à valider ({', '.join(map(str, reste))}) : thèmes et corrections de la "
            "transcription, dans l'interface (fiche vidéo → Valider). Le montage reprend ensuite.")
    print(f"Thèmes et corrections validés pour les chapitres {', '.join(map(str, ids))}.")


def etape_textes(ctx):
    ids = chapitres(ctx)
    mots_par_id = {sid: mots(ctx, sid) for sid in ids}
    ctx.doc = textes.preparer_textes(ctx.cfg, ctx.sections, ctx.reg, mots_par_id,
                                     ctx.chaine["sous_titres"].get("langues", ["fr"]))
    ctx.reg = series.charger(ctx.cfg.SERIES_YAML)            # titres courts éventuellement proposés par le LLM
    relire(ctx)


def relire(ctx):
    """Relit textes.yaml et series.yaml après tes corrections, et montre le découpage retenu."""
    ctx.doc = textes.charger(ctx.cfg.montage_dir / "textes.yaml")
    ctx.reg = series.charger(ctx.cfg.SERIES_YAML)
    textes.verifier(ctx.doc, ctx.cfg.SECTIONS)
    for sid in chapitres(ctx):
        if not (dossier(ctx, sid) / "mots.json").exists():
            continue
        a, b = ctx.bornes[sid]
        d, f = bornes_calees(ctx, sid)
        ex = extrait_absolu(ctx, sid)
        print(f"Chapitre {sid} : enseignement {textes.mmss(d - a)} → {textes.mmss(f - a)} ({(f - d) / 60:.1f} min)"
              + (f" · extrait {textes.mmss(ex[0] - a)} → {textes.mmss(ex[1] - a)} : « {texte_extrait(ctx, sid)} »" if ex else ""))


def texte_extrait(ctx, sid):
    ex = extrait_absolu(ctx, sid)
    if not ex:
        return ""
    m = [w for w in mots(ctx, sid) if ex[0] - 0.05 <= w["start"] and w["end"] <= ex[1] + 0.05]
    return sous_titres.joindre([w["mot"] for w in m])


def etape_medias(ctx):
    cfg, son = ctx.cfg, ctx.chaine["son"]
    duree_end = float(ctx.chaine.get("gabarits", {}).get("ending_duree", 20))
    duree_intro = DUREE_INTRO_COURTE if ouverture(ctx) == "extrait" else DUREE_OPENING_LONG
    ref = medias.cadrage_orateur(ctx.source, ctx.duree, cfg.montage_dir / "cadrage_orateur.npy")
    for sid in suivre(chapitres(ctx)):
        d, inf = dossier(ctx, sid), infos(ctx, sid)
        a, b = ctx.bornes[sid]
        print(f"Chapitre {sid} :")
        force = "medias" in cfg.FORCE
        for usage, (cle, ch), duree, fondu in (("opening", inf.chant_o, duree_intro, 0.6 if duree_intro < 6 else 0.8),
                                                ("ending", inf.chant_e, duree_end, 1.5)):
            out = d / f"musique_{usage}.m4a"
            marque = d / f".musique_{usage}"
            sig = f"{cle}:{ch['debut']}:{son['musique_lufs']}:{duree}"
            if force or not out.exists() or not marque.exists() or marque.read_text() != sig:
                medias.extrait_chant(ch, out, son["musique_lufs"], duree=duree, fondu_fin=fondu)
                marque.write_text(sig)
        medias.logo_recadre(ctx.chaine["chaine"].get("logo"), d / "logo.png")
        plan_json = d / "plan_orateur.json"
        voulu = textes.secondes(inf.c.get("plan_orateur"))
        plan = load_json(plan_json) if plan_json.exists() and not force else None
        if voulu is not None:
            if not plan or plan.get("t") != voulu:
                plan = {"t": voulu, "cx": 0.5, "score": None, "manuel": True}
        elif not plan or plan.get("manuel"):
            plan = medias.choisir_plan_orateur(ctx.source, a, b, ref)
        plan["duree"] = duree_end
        if not (d / "fond_net.mp4").exists() or not plan_json.exists() or load_json(plan_json) != plan or force:
            medias.fonds_ending(ctx.source, a + plan["t"], plan["cx"], d, duree=duree_end)
            medias.planche_plan(ctx.source, a + plan["t"], d / "plan_orateur.jpg")
            save_json(plan_json, plan)
        print(f"   plan de l'orateur à {textes.mmss(plan['t'])} du début du chapitre ({d / 'plan_orateur.jpg'})")


def variables_intro(ctx, inf):
    ch = ctx.chaine["chaine"]
    v = {"titre": inf.titre, "surtitre": inf.surtitre, "avec_logo": bool(ch.get("logo")), "accent": ch.get("accent", "#F2C46D")}
    if ouverture(ctx) != "extrait":
        c = inf.c
        v.update({"accroche": c.get("accroche", ""), "mot_fort": c.get("mot_fort", ""), "verset": c.get("verset", ""),
                  "verset_ref": c.get("verset_ref", "")})
    return v


def variables_ending(ctx, inf):
    ch = ctx.chaine["chaine"]
    return {"suivant": inf.suivant_titre, "suivant_num": f"Partie {inf.partie + 1}" if inf.suivant else "",
            "reseaux": ch.get("reseaux", ""), "pseudo": ch.get("pseudo", ""), "credits": inf.credits,
            "avec_logo": bool(ch.get("logo")), "accent": ch.get("accent", "#F2C46D")}


def projets(ctx, sid):
    """(gabarit, dossier, médias, variables, sortie) de l'intro et de l'ending d'un chapitre."""
    d, inf = dossier(ctx, sid), infos(ctx, sid)
    g = ctx.chaine["gabarits"]
    fond = d / "fond_opening.mp4"
    if not fond.exists():
        run(["ffmpeg", "-v", "error", "-y", "-i", g["fond_opening"], "-an", "-c:v", "copy", fond])
    gab_intro = g.get("intro_courte", "opening_court") if ouverture(ctx) == "extrait" else g["opening"]
    op = (gab_intro, d / "intro", {"fond.mp4": fond, "musique.m4a": d / "musique_opening.m4a", "logo.png": d / "logo.png"},
          variables_intro(ctx, inf), d / "intro.mp4")
    en = (g["ending"], d / "ending", {"fond_net.mp4": d / "fond_net.mp4", "fond_flou.mp4": d / "fond_flou.mp4",
                                      "musique.m4a": d / "musique_ending.m4a", "logo.png": d / "logo.png"},
          variables_ending(ctx, inf), d / "ending.mp4")
    return op, en


def etape_apercus(ctx, intro=(0.3, 1.0, 2.5, 3.8), ending=(0.2, 1.8, 4.3, 5.6, 9.0, 18.5)):
    """Planches d'images (sans rendu vidéo) : montage/NN/apercu_intro.jpg et apercu_ending.jpg."""
    if ouverture(ctx) != "extrait":
        intro = (0.4, 1.8, 3.6, 5.2, 6.8, 8.6)
    for sid in suivre(chapitres(ctx)):
        for (gab, dos, med, var, _), instants, nom in zip(projets(ctx, sid), (intro, ending), ("intro", "ending")):
            animation.preparer_projet(ctx.cfg.STUDIO_DIR, gab, dos, med, var)
            out = animation.apercu(ctx.cfg, dos, instants, dossier(ctx, sid) / f"apercu_{nom}.jpg")
            print(f"Chapitre {sid} · aperçu {nom} : {out}")


def etape_sous_titres(ctx):
    reg = ctx.chaine["sous_titres"]
    if not reg.get("actifs", True):
        print("Sous-titres désactivés (data/montage_chaine.yaml).")
        return
    for sid in suivre(chapitres(ctx)):
        d, f = bornes_calees(ctx, sid)
        srt = sous_titres.preparer_sous_titres(mots(ctx, sid), d, f, dossier(ctx, sid), reg,
                                               force="sous_titres" in ctx.cfg.FORCE,
                                               version=correction.version(correction.lire(dossier(ctx, sid) / "corrections.json")))
        print(f"Chapitre {sid} : {srt}")


def etape_animation(ctx):
    for sid in suivre(chapitres(ctx)):
        print(f"Chapitre {sid} :")
        for gab, dos, med, var, sortie in projets(ctx, sid):
            animation.rendre(ctx.cfg, gab, dos, med, var, sortie, force="animation" in ctx.cfg.FORCE)


def nom_film(ctx, sid):
    return ctx.cfg.montage_dir / f"{sid:02d}_{slugify(infos(ctx, sid).titre, 50)}.mp4"


def ass_extrait(ctx, sid, out):
    """Sous-titres en grand de l'extrait d'ouverture (au centre bas, police épaisse)."""
    ex = extrait_absolu(ctx, sid)
    cues = cues_extrait(ctx, sid, 30)
    return sous_titres.srt_vers_ass(None, out, police="Montserrat ExtraBold", taille=76, marge_bas=200, contour=4.5, cues=cues)


def cues_extrait(ctx, sid, car_par_ligne=42):
    """Sous-titres de l'extrait : texte corrigé (extrait_texte) s'il existe, sinon mots de Whisper."""
    ex = extrait_absolu(ctx, sid)
    texte = (ctx.doc["chapitres"].get(sid, {}).get("extrait_texte") or "").strip()
    if texte:
        return sous_titres.cues_texte(texte, ex[1] - ex[0] - 0.3, car_par_ligne)
    reg = ctx.chaine["sous_titres"]
    m = sous_titres.filtrer_mots(sous_titres.mots_entre(mots(ctx, sid), ex[0], ex[1]), reg.get("langues", ["fr"]))
    return sous_titres.decouper(m, car_par_ligne=car_par_ligne, lignes_max=2, duree_max=5.0)


def etape_assemblage(ctx):
    """Films finaux ; `cfg.JOBS` chapitres en même temps (chaque ffmpeg utilise déjà plusieurs cœurs)."""
    ids = chapitres(ctx)
    prog.info(encodeur=f"{ctx.cfg.ENCODEUR} qp/CRF {ctx.cfg.CRF}")
    jobs = max(1, int(getattr(ctx.cfg, "JOBS", 1) or 1))
    if jobs == 1 or len(ids) < 2:
        for sid in suivre(ids):
            assembler_chapitre(ctx, sid)
        return
    from concurrent.futures import ThreadPoolExecutor, as_completed
    echecs = []
    with ThreadPoolExecutor(max_workers=jobs) as pool:          # threads : le travail est fait par ffmpeg
        futurs = {pool.submit(assembler_chapitre, ctx, sid): sid for sid in ids}
        prog.avance(0, len(ids), f"{jobs} films en parallèle", force=True)
        for k, f in enumerate(as_completed(futurs), 1):
            prog.avance(k, len(ids), f"chapitre {futurs[f]} terminé", force=True)
            try:
                f.result()
            except Exception as e:
                echecs.append(futurs[f])
                print(f"Chapitre {futurs[f]} : ÉCHEC de l'assemblage : {str(e)[:300]}")
    if echecs:
        raise RuntimeError(f"Assemblage en échec pour les chapitres {sorted(echecs)}")


def assembler_chapitre(ctx, sid):
    cfg, hab = ctx.cfg, ctx.chaine["habillage"]
    d, inf = dossier(ctx, sid), infos(ctx, sid)
    debut, fin = bornes_calees(ctx, sid)
    ex = extrait_absolu(ctx, sid)
    sortie = nom_film(ctx, sid)
    entrees = [d / "intro.mp4", d / "ending.mp4", d / "sous_titres.srt", ctx.cfg.montage_dir / "textes.yaml"]
    if sortie.exists() and "assemblage" not in cfg.FORCE and all(
            p.stat().st_mtime < sortie.stat().st_mtime for p in entrees if p.exists()):
        print(f"Chapitre {sid} : {sortie.name} à jour")
        return sortie
    for ancien in ctx.cfg.montage_dir.glob(f"{sid:02d}_*.mp4"):   # titre changé : l'ancien film n'est plus à jour
        if ancien != sortie:
            print(f"Chapitre {sid} : ancien film {ancien.name} supprimé (titre changé)")
            ancien.unlink(missing_ok=True)
    orateur = ctx.doc["video"].get("orateur", "")
    sous = " · ".join(x for x in (orateur, inf.surtitre) if x)
    bandeau = graphismes.bandeau(inf.c.get("bandeau") or inf.titre, sous, ctx.polices, d / "bandeau.png",
                                 ctx.chaine["chaine"].get("accent", "#F2C46D"), y=hab.get("bandeau_y", 640))
    fil = graphismes.filigrane(d / "logo.png", d / "filigrane.png", opacite=hab.get("filigrane_opacite", 0.55)) \
        if hab.get("filigrane") and ctx.chaine["chaine"].get("logo") else None
    st = ctx.chaine["sous_titres"]
    ass = d / "sous_titres.ass" if st.get("actifs", True) and (d / "sous_titres.srt").exists() else None
    if ass:
        sous_titres.srt_vers_ass(d / "sous_titres.srt", ass, taille=st.get("taille", 54), marge_bas=st.get("marge_bas", 170))
    t0 = time.time()
    print(f"Chapitre {sid} : assemblage de {(fin - debut) / 60:.1f} min ...", flush=True)
    partiel = d / "film.partiel.mp4"              # renommé à la fin : un film interrompu n'est jamais pris pour « à jour »
    assemblage.assembler(d / "intro.mp4", ctx.source, debut, fin, d / "ending.mp4", partiel,
                         extrait=ex, ass_extrait=ass_extrait(ctx, sid, d / "extrait.ass") if ex else None,
                         ass=ass, dossier_polices=DOSSIER_POLICES, bandeau=bandeau,
                         bandeau_debut=hab["bandeau_debut"], bandeau_duree=hab["bandeau_duree"], filigrane=fil,
                         voix_lufs=ctx.chaine["son"]["voix_lufs"], crf=cfg.CRF, preset=cfg.PRESET,
                         tune=cfg.TUNE or None, encodeur=cfg.ENCODEUR)
    for vieux in cfg.montage_dir.glob(f"{sid:02d}_*.mp4"):
        if vieux != sortie:
            vieux.unlink()
    partiel.replace(sortie)
    print(f"   {sortie} ({time.time() - t0:.0f} s)", flush=True)
    return sortie


# --------------------------------------------------------------------------- exports
def decalage(ctx, sid):
    """(durée avant l'enseignement dans le film final, début absolu de l'enseignement)."""
    d = dossier(ctx, sid)
    ex = extrait_absolu(ctx, sid)
    intro = assemblage.duree(d / "intro.mp4") if (d / "intro.mp4").exists() else DUREE_INTRO_COURTE
    debut, _ = bornes_calees(ctx, sid)
    return (ex[1] - ex[0] if ex else 0.0) + intro, debut


def hms(t):
    t = int(round(t))
    return f"{t // 3600}:{t // 60 % 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60}:{t % 60:02d}"


def chapitres_finaux(ctx, sid):
    """Lignes « M:SS Titre » à l'heure du film final (règles YouTube : 0:00 en premier, 3 au moins, 10 s d'écart)."""
    pre, debut = decalage(ctx, sid)
    a = ctx.bornes[sid][0]
    lignes = [(0.0, "Introduction")]
    for t, titre in textes.lignes_chapitres(ctx.doc["chapitres"].get(sid, {}).get("chapitres_youtube")):
        tf = max(pre, pre + (a + t - debut))
        if tf - lignes[-1][0] >= 10:
            lignes.append((tf, titre))
        elif len(lignes) > 1:
            lignes[-1] = (lignes[-1][0], titre)
    if len(lignes) < 3:
        return []
    return [f"{hms(t)} {titre}" for t, titre in lignes]


def lien_de(ctx, video_id, sid):
    """Lien YouTube d'un chapitre déjà publié (champ youtube_lien de son textes.yaml), sinon ""."""
    doc = textes.charger(ctx.cfg.video_dir.parent / video_id / "montage" / "textes.yaml")
    return (doc["chapitres"].get(int(sid), {}).get("youtube_lien") or "").strip()


def texte_youtube(ctx, sid, inf):
    """Titre puis description prête à coller dans YouTube Studio (sans emplacement vide)."""
    titre, description = titre_description(ctx, sid, inf)
    return "TITRE (à coller)\n" + titre + "\n\nDESCRIPTION (à coller)\n" + description + "\n"


def titre_description(ctx, sid, inf):
    """(titre YouTube, description) d'un chapitre : utilisés pour NN_youtube.txt et pour l'envoi automatique."""
    c, v = inf.c, ctx.doc["video"]
    desc = [(c.get("youtube_description") or "").strip(), ""]
    if inf.en_serie:
        desc.append(f"Série « {inf.serie['titre_court']} » · partie {inf.partie}.")
        if inf.suivant:
            lien = lien_de(ctx, inf.suivant["video"], inf.suivant["section"])
            desc.append(f"À suivre : partie {inf.partie + 1}, « {inf.suivant_titre} »" + (f" : {lien}" if lien else "."))
        if inf.partie > 1:
            prec = ctx.reg["series"][inf.cle]["episodes"][inf.partie - 2]
            lien = lien_de(ctx, prec["video"], prec["section"])
            if lien:
                desc.append(f"Partie précédente : {lien}")
        if inf.serie.get("playlist"):
            desc.append(f"Toute la série : {inf.serie['playlist']}")
        desc.append("")
    chap = chapitres_finaux(ctx, sid)
    if chap:
        desc += ["Chapitres :", *chap, ""]
    if c.get("verset"):
        desc += [f"« {c['verset']} » ({c.get('verset_ref', '')})", ""]
    contexte = " · ".join(x for x in (v.get("evenement"), v.get("jour"), v.get("orateur")) if x)
    if contexte:
        desc.append(contexte)
    site = ctx.chaine["chaine"].get("site", "")
    if site:
        nom = ctx.chaine["chaine"].get("pseudo", "").strip()
        desc += ["", f"Site de l'assemblée{f' {nom}' if nom else ''} : {site}"]
    co, ce = inf.chant_o[1], inf.chant_e[1]
    desc += [f"Musiques : {co['titre']} ({co['artiste']}), {ce['titre']} ({ce['artiste']})", "",
             ctx.chaine["chaine"].get("hashtags", "")]
    return titre_avec_serie(c.get("youtube_titre") or inf.titre, inf, ctx.chaine["chaine"].get("prefixe_serie", "")), \
        "\n".join(desc).strip()


def titre_avec_serie(titre, inf, modele):
    """« Saisons spirituelles part 3 : titre » pour un chapitre de série (modèle « {serie} part {n} : », "" = aucun).
    Rien n'est ajouté si le titre commence déjà par le nom de la série (titre repris de YouTube Studio)."""
    if not modele or not inf.en_serie:
        return titre
    serie = inf.serie["titre_court"]
    if titre.lower().startswith(serie.lower()):
        return titre
    complet = modele.format(serie=serie, n=inf.partie) + titre
    if len(complet) > 100:                                    # limite YouTube : coupe au dernier mot entier
        complet = complet[:100].rsplit(" ", 1)[0].rstrip(" ,;:–-")
    return complet


def srt_youtube(ctx, sid, out):
    """Sous-titres du film complet (extrait + enseignement), à téléverser comme sous-titres YouTube."""
    d = dossier(ctx, sid)
    pre, _ = decalage(ctx, sid)
    cues = []
    if extrait_absolu(ctx, sid):
        cues += cues_extrait(ctx, sid)
    if (d / "sous_titres.srt").exists():
        cues += [(a + pre, b + pre, t) for a, b, t in sous_titres.lire_srt(d / "sous_titres.srt")]
    sous_titres.ecrire_srt(cues, out)
    return out


def images_miniature(ctx, sid):
    """Images candidates pour la miniature : `miniature_image` (MM:SS) si donné, sinon 6 images de l'extrait
    (l'orateur au moment le plus fort) et 4 du plan de l'orateur, en pleine résolution 1920×1080."""
    d = dossier(ctx, sid)
    a = ctx.bornes[sid][0]
    c = ctx.doc["chapitres"].get(sid, {})
    voulu = textes.secondes(c.get("miniature_image"))
    instants = []
    if voulu is not None:
        instants = [a + voulu]
    else:
        ex = extrait_absolu(ctx, sid)
        if ex:
            instants += [ex[0] + (ex[1] - ex[0]) * k / 7 for k in range(1, 7)]
        plan = load_json(d / "plan_orateur.json") if (d / "plan_orateur.json").exists() else None
        if plan:
            instants += [a + plan["t"] + k for k in (0.5, 1.8, 3.1, 4.4)]
    out = []
    for i, t in enumerate(instants or [a + 60]):
        p = d / f"miniature_{i}.jpg"
        run(["ffmpeg", "-v", "error", "-y", "-ss", round(t, 2), "-i", ctx.source, "-frames:v", 1,
             "-vf", "scale=1920:1080:flags=lanczos", p])
        out.append(p)
    return out


def textes_miniature(inf):
    """(gros texte, petite ligne au-dessus, badge) de la miniature d'un chapitre."""
    return (inf.c.get("miniature_texte") or inf.titre, inf.serie["titre_court"] if inf.en_serie else inf.surtitre,
            f"Partie {inf.partie}" if inf.en_serie else "")


def rendre_miniature(ctx, sid, inf=None):
    """NN_miniature.jpg (1280×720) d'après textes.yaml : gros texte, surtitre, badge de partie, logo."""
    d, inf = dossier(ctx, sid), inf or infos(ctx, sid)
    texte, surtitre, badge = textes_miniature(inf)
    return graphismes.miniature(images_miniature(ctx, sid), texte, surtitre, d / "logo.png", ctx.polices,
                                ctx.cfg.montage_dir / f"{sid:02d}_miniature.jpg",
                                ctx.chaine["chaine"].get("accent", "#F2C46D"), badge=badge)


def etape_exports(ctx):
    manifest = {}
    for sid in suivre(chapitres(ctx)):
        inf = infos(ctx, sid)
        film = nom_film(ctx, sid)
        mini = rendre_miniature(ctx, sid, inf)
        yt = ctx.cfg.montage_dir / f"{sid:02d}_youtube.txt"
        yt.write_text(texte_youtube(ctx, sid, inf), encoding="utf-8")
        srt = srt_youtube(ctx, sid, ctx.cfg.montage_dir / f"{sid:02d}_sous_titres_youtube.srt")
        manifest[sid] = {"film": film.name if film.exists() else None, "miniature": mini.name, "youtube": yt.name,
                         "sous_titres": srt.name, "serie": inf.cle, "partie": inf.partie,
                         "debut": ctx.bornes[sid][0], "fin": ctx.bornes[sid][1]}
        print(f"Chapitre {sid} : {mini.name}, {yt.name}, {srt.name}")
    path = ctx.cfg.montage_dir / "manifest.json"
    ancien = json.loads(path.read_text()) if path.exists() else {}
    ancien.update({str(k): v for k, v in manifest.items()})
    save_json(path, ancien)


# --------------------------------------------------------------------------- relecture des miniatures
def etape_relecture(ctx):
    """Le modèle local (vision) relit chaque miniature ; texte refusé → réécrit, miniature refaite (montage/relecture.py)."""
    relecture.etape(ctx)


# --------------------------------------------------------------------------- contrôle
def raccords(ctx, sid):
    """(durée attendue du film, instants des raccords) ; les deux derniers raccords encadrent l'enseignement."""
    d = dossier(ctx, sid)
    ex = extrait_absolu(ctx, sid)
    debut, fin = bornes_calees(ctx, sid)
    e = round(ex[1] - ex[0], 3) if ex else 0.0
    intro, ending = assemblage.duree(d / "intro.mp4"), assemblage.duree(d / "ending.mp4")
    corps = round(fin - debut, 3)
    instants = ([e] if ex else []) + [e + intro, e + intro + corps - assemblage.FONDU_ENDING]
    return e + intro + corps + ending - assemblage.FONDU_ENDING, instants


def etape_controle(ctx):
    par_chapitre = {}
    for sid in suivre(chapitres(ctx)):
        film = nom_film(ctx, sid)
        if not film.exists():
            par_chapitre[sid] = ["film absent"]
            continue
        attendu, instants = raccords(ctx, sid)
        par_chapitre[sid] = controle.controler_film(film, attendu, instants, ctx.chaine["son"]["voix_lufs"])
        print(f"Chapitre {sid} : " + ("; ".join(par_chapitre[sid]) or "ok"), flush=True)
    alertes = textes.verifier(ctx.doc, ctx.cfg.SECTIONS)
    for sid, msgs in controle.alertes_relecture(ctx.cfg.montage_dir / "relecture.json", par_chapitre).items():
        par_chapitre[sid] = par_chapitre.get(sid, []) + msgs
    for sid in list(par_chapitre):
        msg = correction.resume(correction.lire(dossier(ctx, sid) / "corrections.json"))
        if msg:
            par_chapitre[sid].append(msg)
    ko = controle.echecs_agents(ctx.cfg.montage_dir / "agents_journal.json",
                                {sid: c.get("a_reprendre") for sid, c in ctx.doc["chapitres"].items()})
    chemin = ctx.cfg.montage_dir / "rapport.md"
    if ctx.cfg.SECTIONS:                                  # quelques chapitres : les autres gardent leur ligne
        par_chapitre, alertes = controle.fusionner_rapport(chemin, par_chapitre, alertes)
    out = controle.ecrire_rapport(chemin, ctx.cfg.video_id, par_chapitre, alertes, ko)
    print(f"Rapport : {out}")


# --------------------------------------------------------------------------- publication YouTube
def etape_publication(ctx):
    """Envoi en privé avec sortie planifiée (montage/publication.py) ; relecture ensuite dans YouTube Studio."""
    publication.etape_publication(ctx)


def etape_synchroniser(ctx):
    """Reprend dans textes.yaml et manifest.json ce que tu as changé dans YouTube Studio."""
    publication.synchroniser(ctx)
