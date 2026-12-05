"""Relecture des miniatures (étape « relecture », entre exports et contrôle) : le modèle local lit l'image rendue.

Pour chaque chapitre, l'agent Relecteur (ministral-3:14b voit les images ; ~2 min par miniature sur ce PC) recopie
les textes de NN_miniature.jpg et dit si le gros texte a des mots douteux, un sens clair, s'il est lisible.
Le code tranche (`verdict`) : texte lu différent du texte prévu (coupé, mal rendu), mot douteux aussi inconnu du
lexique (agents/lexique.py : dictionnaire, glossaire, Bible), sens peu clair, texte peu lisible. Les textes propres
à la vidéo source (bandeau de la retransmission) ne sont pas jugés.

RELECTURE (montage/config.py, option de l'interface) :
  "corriger" (défaut) : texte refusé pour une raison vérifiable (mot inconnu du lexique, texte coupé ou illisible)
                        → le Rédacteur en propose un autre (Claude en repli, sauf REDACTION="local"),
                        textes.yaml est mis à jour, la miniature refaite puis relue une fois ; un « sens peu clair »
                        seul (jugement du modèle, parfois à tort) est seulement signalé ;
  "signaler"          : seulement noté dans rapport.md ;
  "non"               : étape sautée.
Un texte que tu as corrigé dans l'interface (« manuel » dans relecture.json) n'est jamais réécrit : seulement signalé.
Résultats : montage/relecture.json ; une miniature déjà relue et inchangée n'est pas relue (sauf --force relecture).
Ce qui reste refusé est signalé dans rapport.md (étape controle).
"""
import base64
import hashlib
import io
import json
import re
import time
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

from agents import lexique as L, roles, sauver_journal
from agents.base import extraire_json

from . import apprentissage, redaction_claude, textes

SENS = "sens peu clair"
SEUIL_LECTURE = 0.8            # ressemblance minimale entre le texte prévu et le texte lu sur l'image
LARGEUR_LUE = 1024             # image réduite avant envoi au modèle : le gros texte reste net, la lecture va plus vite


def comparable(t):
    """« L'ÉTERNEL  t'appelle ! » → « l eternel t appelle » (sans casse, accents ni ponctuation)."""
    t = unicodedata.normalize("NFD", str(t or "").lower())
    t = "".join(ch for ch in t if unicodedata.category(ch) != "Mn")
    return " ".join(re.findall(r"[a-z0-9]+", t))


def ressemblance_lue(attendu, lus):
    """Ressemblance (0 à 1) entre le texte prévu et le meilleur des textes lus (seul ou tous réunis)."""
    cible = comparable(attendu)
    if not cible:
        return 1.0
    candidats = [comparable(t) for t in lus] + [comparable(" ".join(lus))]
    if any(cible in c for c in candidats):
        return 1.0
    return max((SequenceMatcher(None, cible, c).ratio() for c in candidats if c), default=0.0)


def verdict(d, attendu, lexique=None):
    """Problèmes retenus d'une relecture `d` (réponse du Relecteur) pour le gros texte `attendu` ; [] = miniature acceptée."""
    pb = []
    lus = [str(t) for t in d.get("textes") or []]
    if ressemblance_lue(attendu, lus) < SEUIL_LECTURE:
        pb.append(f"texte lu « {' / '.join(lus)} » au lieu de « {attendu} » (coupé ou mal rendu ?)")
    prevus = {L.normaliser(m) for m in L.decouper(attendu)}
    douteux = []
    for m in d.get("mots_douteux") or []:
        for mot in L.decouper(str(m)):
            if L.normaliser(mot) in prevus and (lexique is None or not lexique.connu(mot)):
                douteux.append(mot)                       # mot du texte ajouté (pas du bandeau de la source)
    if lexique is not None:
        douteux += lexique.inconnus(attendu)
    vus = set()
    douteux = [m for m in douteux if not (L.normaliser(m) in vus or vus.add(L.normaliser(m)))]
    if douteux:
        pb.append("mot(s) douteux " + ", ".join(f"« {m} »" for m in douteux))
    probleme = str(d.get("probleme") or "").strip()
    if d.get("sens_clair") is False:
        pb.append(SENS + (f" : {probleme}" if probleme else ""))
    if d.get("lisible") is False:
        pb.append("texte peu lisible" + (f" : {probleme}" if probleme and d.get("sens_clair") is not False else ""))
    return pb


def a_corriger(problemes):
    """Vrai si un problème vérifiable justifie de réécrire le texte (le « sens peu clair » seul est seulement signalé)."""
    return any(not p.startswith(SENS) for p in problemes)


def image_base64(path, largeur=LARGEUR_LUE):
    from PIL import Image
    with Image.open(path) as im:
        im = im.convert("RGB")
        if im.width > largeur:
            im = im.resize((largeur, round(im.height * largeur / im.width)), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=92)
    return base64.b64encode(buf.getvalue()).decode()


def empreinte(path, texte):
    return hashlib.sha1(Path(path).read_bytes() + str(texte).encode()).hexdigest()[:16]


def relire(agent, mini, texte, surtitre, youtube_titre, lexique, cle):
    """(réponse du Relecteur, problèmes retenus) ; réponse None si le modèle n'a pas répondu dans les règles."""
    d = agent.executer(roles.demande_relecteur(texte, surtitre, youtube_titre), cle=cle, images=[image_base64(mini)])
    if d is None:
        return None, []
    return d, verdict(d, texte, lexique)


def par_agent_local(demande, vctx, systeme, sid, journal):
    agent = roles.redacteur_miniature(systeme)
    d = agent.executer(demande, vctx, cle=f"miniature {sid}")
    journal.extend(agent.journal)
    return str(d["miniature_texte"]).strip() if d else None


def par_claude(cfg, demande, vctx, systeme, sid, journal):
    """`claude -p` (abonnement, sans outils), un nouvel essai avec les erreurs ; None si indisponible ou hors règles."""
    exe = redaction_claude.trouver_claude(cfg.CLAUDE_CLI)
    if not exe:
        return None
    prompt = demande
    for essai in (1, 2):
        t0 = time.time()
        rep = redaction_claude.appeler(exe, prompt, cfg.REDACTION_MODELE, delai=300, systeme=systeme,
                                       tache="miniature (repli Claude)", detail=f"miniature {sid} · essai {essai}")
        d = None if rep.get("is_error") else extraire_json(rep.get("result", ""))
        e = ["réponse illisible : " + str(rep.get("result", ""))[:120]] if d is None else roles.valider_miniature(d, vctx)
        entree, sortie = redaction_claude.tokens(rep)
        redaction_claude._noter(journal, f"miniature {sid}", cfg.REDACTION_MODELE, essai, time.time() - t0, e, entree, sortie)
        if not e:
            return str(d["miniature_texte"]).strip()
        if rep.get("is_error"):
            return None                                   # Claude indisponible (limite, délai) : inutile d'insister
        prompt = demande + "\n\nTa réponse précédente a ces erreurs :\n- " + "\n- ".join(e)
    return None


def nouveau_texte(ctx, sid, refuse, problemes, lexique, journal):
    """Nouveau miniature_texte validé, dans l'ordre de REDACTION (agent local et Claude) ; None sinon."""
    md = ctx.cfg.montage_dir / f"{sid:02d}" / "dossier_redaction.md"
    if not md.exists():
        return None
    yt = ctx.doc["chapitres"].get(sid, {}).get("youtube_titre") or ""
    vctx = {"youtube_titre": yt, "refuses": [refuse], "lexique": lexique}
    demande = roles.demande_miniature(redaction_claude.partie_chapitre(md), yt, refuse, "; ".join(problemes))
    systeme = roles.systeme_redacteur(apprentissage.texte_regles())
    ordre = {"claude": ("claude", "local"), "local": ("local",)}.get(ctx.cfg.REDACTION, ("local", "claude"))
    for qui in ordre:
        texte = par_agent_local(demande, vctx, systeme, sid, journal) if qui == "local" else \
            par_claude(ctx.cfg, demande, vctx, systeme, sid, journal)
        if texte:
            return texte
    return None


def changer_texte(ctx, sid, texte):
    """Écrit miniature_texte dans textes.yaml (relu juste avant : tes modifications en cours sont gardées)."""
    path = ctx.cfg.montage_dir / "textes.yaml"
    ctx.doc = textes.charger(path)
    ctx.doc["chapitres"].setdefault(sid, {})["miniature_texte"] = texte
    textes.sauver(path, ctx.cfg, ctx.doc, ctx.sections, ctx.reg)


def etape(ctx):
    from . import pipeline as P
    mode = getattr(ctx.cfg, "RELECTURE", "corriger")
    if mode == "non":
        print("Relecture des miniatures désactivée (RELECTURE = \"non\").")
        return
    path = ctx.cfg.montage_dir / "relecture.json"
    etat = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    lex = textes.lexique_de(ctx.cfg)
    agent = roles.relecteur()
    journal = []
    try:
        for sid in P.suivre(P.chapitres(ctx)):
            mini = ctx.cfg.montage_dir / f"{sid:02d}_miniature.jpg"
            if not mini.exists():
                print(f"Chapitre {sid} : pas de miniature (étape exports)")
                continue
            inf = P.infos(ctx, sid)
            texte, surtitre, _ = P.textes_miniature(inf)
            ancien = etat.get(str(sid)) or {}
            if ancien.get("empreinte") == empreinte(mini, texte) and "relecture" not in ctx.cfg.FORCE:
                print(f"Chapitre {sid} : « {texte} » déjà relue" + ("" if ancien.get("ok") else " (à revoir)"))
                continue
            yt = inf.c.get("youtube_titre") or ""
            d, pb = relire(agent, mini, texte, surtitre, yt, lex, f"miniature {sid}")
            entree = {"texte": texte, "lu": (d or {}).get("textes"), "problemes": pb,
                      "relu": d is not None, "date": time.strftime("%Y-%m-%d %H:%M")}
            print(f"Chapitre {sid} : « {texte} » → " + ("relecture impossible" if d is None else "; ".join(pb) or "ok"),
                  flush=True)
            manuel = ancien.get("manuel") == texte          # corrigé à la main dans l'interface : on ne le réécrit pas
            if manuel:
                entree["manuel"] = texte
            if a_corriger(pb) and mode == "corriger" and not manuel:
                nouveau = nouveau_texte(ctx, sid, texte, pb, lex, journal)
                if nouveau:
                    changer_texte(ctx, sid, nouveau)
                    inf = P.infos(ctx, sid)
                    P.rendre_miniature(ctx, sid, inf)
                    d2, pb2 = relire(agent, mini, nouveau, surtitre, yt, lex, f"miniature {sid}")
                    entree.update({"corrige": {"avant": texte, "apres": nouveau, "problemes_avant": pb},
                                   "texte": nouveau, "lu": (d2 or {}).get("textes"), "problemes": pb2,
                                   "relu": d2 is not None})
                    texte = nouveau
                    print(f"   corrigée : « {nouveau} » → " + ("; ".join(pb2) or "ok"), flush=True)
                else:
                    entree["correction"] = "aucun nouveau texte valide"
                    print("   aucun nouveau texte valide : signalée dans le rapport", flush=True)
            entree["ok"] = entree["relu"] and not entree["problemes"]
            entree["empreinte"] = empreinte(mini, texte)
            etat[str(sid)] = entree
            path.write_text(json.dumps(etat, ensure_ascii=False, indent=1), encoding="utf-8")
    finally:
        agent.decharger()                                   # libère la RAM avant le contrôle (ffmpeg)
        journal += agent.journal
        if journal:
            sauver_journal(ctx.cfg.montage_dir / "agents_journal.json", journal)
