"""Rédaction des chapitres par Claude, sans surveillance, avec l'abonnement Claude Code (pas de clé API).

`claude -p` reçoit, par lots de LOT chapitres, la partie « Chapitre » de chaque NN/dossier_redaction.md (thème,
références citées, phrases numérotées). Les consignes du Rédacteur et du Monteur ne sont envoyées qu'une fois, en
prompt système. Claude répond par un seul bloc YAML. Le code valide chaque chapitre avec les mêmes règles que les
agents locaux (agents/roles.py), renvoie une fois les erreurs, puis écrit NN/textes_proposes.yaml ;
textes.fusionner_propositions les range ensuite dans textes.yaml.

Économie de tokens : ni outils, ni CLAUDE.md, ni MCP, ni historique de session (~6k tokens par chapitre).
Si Claude n'est pas disponible (introuvable, limite d'usage atteinte, délai dépassé), le reste des chapitres passe
aux agents locaux (agents/modeles.yaml).
"""
import glob
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import yaml

from agents import roles
from decoupage import progression as prog

LOT = 5                       # chapitres par appel : assez pour partager les consignes, assez peu pour un contexte court
DELAI = 900                   # secondes par appel
CLES = ("titre", "youtube_titre", "miniature_texte", "accroche", "mot_fort", "verset_ref", "youtube_description",
        "debut", "extrait", "chapitres")
ENV_RETIRES = ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_SSE_PORT")   # lancé depuis une session Claude Code

def construire_systeme(regles_apprises=""):
    """Consignes envoyées une fois par appel : Rédacteur (+ règles apprises), Monteur, format de réponse."""
    return ("Tu prépares la publication YouTube de chapitres d'une prédication. Pour chaque chapitre, tu tiens deux rôles.\n\n"
            "## Rédacteur\n" + roles.systeme_redacteur(regles_apprises) + "\n\n## Monteur\n" + roles.systeme_monteur()
            + "\n\n" + _SUITE)


_SUITE = ("## Réponse\n"
           "Un seul bloc ```yaml, une entrée par numéro de chapitre (ex. `3:`), avec exactement les clés "
           + ", ".join(CLES) + ".\n"
           "debut : numéro de phrase ; extrait : [premier, dernier] ; chapitres : une liste en style bloc, chaque élément sur "
           "deux lignes « - n: 12 » puis « titre: \"…\" » (jamais d'accolades { }).\n"
           "N'écris aucun texte de verset : le code le prend dans la Segond 1910. Mets entre guillemets tout texte qui "
           "contient « : » ou « # ». N'écris rien d'autre que le bloc YAML.")
SYSTEME = construire_systeme()


def _regles():
    from .apprentissage import texte_regles
    return texte_regles()


def trouver_claude(chemin=""):
    """Exécutable `claude` : chemin donné, sinon PATH, sinon le plus récent de l'extension VS Code ; None si absent."""
    if chemin:
        return chemin if Path(chemin).exists() else None
    exe = shutil.which("claude")
    if exe:
        return exe
    cands = glob.glob(str(Path.home() / ".vscode/extensions/anthropic.claude-code-*/resources/native-binary/claude"))
    return max(cands, key=os.path.getmtime) if cands else None


def partie_chapitre(dossier_md):
    """Le dossier sans son en-tête ni les consignes (déjà dans le prompt système)."""
    t = Path(dossier_md).read_text(encoding="utf-8")
    i = t.find("## Chapitre")
    return t[i:] if i >= 0 else t


def demande(parties, precedent=None, erreurs=None):
    """Message utilisateur : les chapitres, et pour un nouvel essai la réponse précédente avec ses erreurs."""
    lignes = []
    for sid, texte in parties.items():
        lignes += [f"# Chapitre {sid}", texte.replace("\n## ", "\n### "), ""]
        if erreurs and erreurs.get(sid):
            lignes += ["Ta réponse précédente pour ce chapitre :", "```yaml",
                       yaml.safe_dump((precedent or {}).get(sid) or {}, allow_unicode=True, sort_keys=False).strip(), "```",
                       "Erreurs à corriger (renvoie le chapitre complet) :"] + [f"- {e}" for e in erreurs[sid]] + [""]
    return "\n".join(lignes)


RE_FLUX = re.compile(r"^(\s*)- \{\s*n:\s*(\d+)\s*,\s*titre:\s*(.*?)\s*\}\s*$", re.M)


def reparer_flux(bloc):
    """« - {n: 14, titre: Dieu a-t-il besoin de toi ?} » (YAML invalide si le titre contient « : » ou « , »)
    → style bloc avec le titre entre guillemets."""
    def bloc_de(m):
        titre = m.group(3).strip()
        if len(titre) >= 2 and titre[0] == titre[-1] and titre[0] in "\"'":
            titre = titre[1:-1]
        return f"{m.group(1)}- n: {m.group(2)}\n{m.group(1)}  titre: {json.dumps(titre, ensure_ascii=False)}"
    return RE_FLUX.sub(bloc_de, bloc)


def lire_reponse(texte):
    """{numéro de chapitre: dict} depuis le bloc YAML de la réponse (clés `3`, `chapitre 3`, `"03"`...)."""
    m = re.search(r"```(?:ya?ml)?[ \t]*\n(.*?)```", texte or "", re.S)
    bloc = m.group(1) if m else (texte or "")
    try:
        d = yaml.safe_load(bloc)
    except yaml.YAMLError:
        d = yaml.safe_load(reparer_flux(bloc))        # nouvelle erreur : remontée à l'appelant
    if not isinstance(d, dict):
        raise ValueError("la réponse n'est pas un dictionnaire YAML")
    out = {}
    for k, v in d.items():
        n = re.search(r"\d+", str(k))
        if n and isinstance(v, dict):
            out[int(n.group())] = v
    return out


def tokens(rep):
    """(entrée, sortie) tous modèles confondus, cache compris."""
    entree = sortie = 0
    for u in (rep.get("modelUsage") or {}).values():
        entree += (u.get("inputTokens") or 0) + (u.get("cacheReadInputTokens") or 0) + (u.get("cacheCreationInputTokens") or 0)
        sortie += u.get("outputTokens") or 0
    return entree, sortie


def appeler(exe, prompt, modele="sonnet", delai=DELAI, systeme=None, tache=None, detail=""):
    """Un appel `claude -p` sans outil ; renvoie le JSON de résultat (`is_error`, `result`, `modelUsage`...).
    Les tokens de chaque appel, réussi ou non, vont au compteur unique (decoupage.consommation), avec `tache`."""
    from decoupage import consommation
    t0 = time.time()
    env = {k: v for k, v in os.environ.items() if k not in ENV_RETIRES}
    cmd = [exe, "-p", "--model", modele, "--output-format", "json", "--tools", "", "--system-prompt", systeme or construire_systeme(_regles()),
           "--no-session-persistence", "--strict-mcp-config", "--disable-slash-commands"]
    with tempfile.TemporaryDirectory() as vide:          # dossier vide : aucun CLAUDE.md à découvrir
        try:
            r = subprocess.run(cmd, input=prompt, cwd=vide, env=env, capture_output=True, text=True, timeout=delai)
        except subprocess.TimeoutExpired:
            return {"is_error": True, "result": f"délai de {delai} s dépassé"}
    try:
        rep = json.loads(r.stdout)
    except json.JSONDecodeError:
        return {"is_error": True, "result": (r.stderr or r.stdout or f"code {r.returncode}").strip()[-300:]}
    entree, sortie = tokens(rep)
    if entree or sortie:
        consommation.noter("claude", modele, entree, sortie, tache=tache, detail=detail, secondes=time.time() - t0)
    return rep


def _noter(journal, cle, modele, essai, duree, erreurs, entree=None, sortie=None):
    journal.append({"role": "claude", "cle": cle, "modele": modele, "essai": essai, "secondes": round(duree, 1),
                    "ok": not erreurs, "erreurs": erreurs, "tokens_entree": entree, "tokens_sortie": sortie})


def rediger(montage_dir, ids, valider, modele="sonnet", exe=None, lot=LOT, journal=None, appel=appeler):
    """Fait rédiger les chapitres `ids` ; renvoie ceux dont NN/textes_proposes.yaml a été écrit.

    `valider(sid, d)` -> liste d'erreurs. Après un nouvel essai, une réponse encore imparfaite est quand même écrite
    (elle reste meilleure qu'un brouillon local) et ses erreurs sont notées dans le journal, donc dans rapport.md.
    """
    journal = [] if journal is None else journal
    _total = [0]
    exe = exe or trouver_claude()
    if not exe:
        print("Claude Code introuvable : rédaction par les agents locaux.")
        return []
    parties = {sid: partie_chapitre(montage_dir / f"{sid:02d}" / "dossier_redaction.md") for sid in ids
               if (montage_dir / f"{sid:02d}" / "dossier_redaction.md").exists()}
    ecrits, liste = [], list(parties.items())
    for i in range(0, len(liste), lot):
        paquet = dict(liste[i:i + lot])
        props, erreurs = {}, {}
        for essai in (1, 2):
            a_faire = {s: t for s, t in paquet.items() if essai == 1 or s in erreurs}
            print(f"Claude ({modele}) · chapitres {list(a_faire)} · essai {essai} ...", flush=True)
            prog.avance(None, None, f"Claude ({modele}) · chapitres {list(a_faire)} · essai {essai}", force=True)
            t0 = time.time()
            rep = appel(exe, demande(a_faire, props, erreurs), modele, tache="rédaction (repli Claude)",
                        detail=f"chapitres {list(a_faire)} · essai {essai}")
            duree, (entree, sortie) = time.time() - t0, tokens(rep)
            _total[0] += (entree or 0) + (sortie or 0)
            prog.info(claude_chapitres=len(ids), claude_tokens=_total[0], claude_modele=modele)
            if rep.get("is_error"):
                msg = f"Claude indisponible : {str(rep.get('result'))[:200]}"
                print("   " + msg)
                _noter(journal, f"lot {list(a_faire)}", modele, essai, duree, [msg], entree, sortie)
                for sid, _ in liste[i:]:
                    if sid not in ecrits and sid not in props:
                        _noter(journal, f"chapitre {sid}", modele, essai, 0, [msg])
                ecrire(montage_dir, {s: props[s] for s in paquet if s in props and s not in ecrits}, ecrits)
                return ecrits                     # la suite ira aux agents locaux
            illisible = ""
            try:
                nouvelles = lire_reponse(rep.get("result"))
            except (ValueError, yaml.YAMLError) as e:
                nouvelles, illisible = {}, " ".join(str(e).split())[:300]
                print(f"   réponse illisible : {illisible[:160]}")
            _noter(journal, f"lot {list(a_faire)}", modele, essai, duree, [], entree, sortie)
            erreurs = {}
            for sid in a_faire:
                d = nouvelles.get(sid)
                if d is not None:
                    props[sid] = d
                if d is None:
                    e = [f"ta réponse n'était pas du YAML valide ({illisible}) : renvoie un seul bloc YAML correct"
                         if illisible else "chapitre absent de la réponse"]
                else:
                    e = list(valider(sid, d))
                _noter(journal, f"chapitre {sid}", modele, essai, 0, e)
                print(f"   chapitre {sid} : " + ("ok" if not e else "; ".join(e)[:160]), flush=True)
                if e:
                    erreurs[sid] = e
            if not erreurs:
                break
        ecrire(montage_dir, {s: props[s] for s in paquet if s in props}, ecrits)
    return ecrits


def ecrire(montage_dir, propositions, ecrits):
    for sid, d in propositions.items():
        out = montage_dir / f"{sid:02d}" / "textes_proposes.yaml"
        out.write_text("# Proposé par Claude (montage/redaction_claude.py)\n"
                       + yaml.safe_dump({k: d.get(k) for k in CLES if k in d}, allow_unicode=True, sort_keys=False),
                       encoding="utf-8")
        ecrits.append(sid)
