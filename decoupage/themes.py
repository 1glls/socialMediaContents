"""Thèmes, titres courts et descriptions des sections (agent Analyste ou résumé extractif), fusion des suites, plan texte.

L'Analyste (agents/roles.py) est un agent à rôle fixe, comme le Rédacteur du montage : consignes, réponse JSON imposée,
validation par le code (longueurs, titre distinct des précédents, mots connus du lexique, suite_de cohérent), jusqu'à
3 essais avec les erreurs renvoyées ; s'il échoue, la section reçoit le résumé extractif (sans LLM).
"""
import math
import re

import numpy as np

from agents import lexique as L
from agents import limites as LIMITES
from agents import roles
from agents.base import sauver_journal

from . import progression as prog
from .boundaries import embed_texts, initial_sections
from .llm import LLMClient
from .project import for_each
from .utils import empecher_veille, fmt_clock, fmt_time, load_json, save_json, to_roman


def clean_text(s):
    s = re.sub(r"\s+", " ", str(s or "")).strip().strip('"«» ')
    return (s[:1].upper() + s[1:]) if s else s


def section_text(units, sec, cfg):
    text = " ".join(u["text"] for u in units[sec["a"]:sec["b"]])
    if len(text) > cfg.LLM_MAX_CHARS:
        h = int(cfg.LLM_MAX_CHARS * 0.5)
        text = text[:h] + "\n[...]\n" + text[-(cfg.LLM_MAX_CHARS - h):]
    return text


# ------------------------- repli extractif (sans LLM) ------------------------
def extractive_describe(units, sec, cfg, env):
    full = " ".join(u["text"] for u in units[sec["a"]:sec["b"]])
    sents = [s.strip() for s in re.split(r"(?<=[.!?…])\s+", full) if 6 <= len(s.split()) <= 45]
    if not sents:
        sents = [u["text"] for u in units[sec["a"]:sec["b"]] if u["text"].strip()] or [full[:200]]
    if len(sents) > 300:
        sents = sents[:: math.ceil(len(sents) / 300)]
    E = embed_texts(sents, cfg, env)
    score = E @ E.mean(0)
    theme = sents[int(np.argmax(score))]
    words = theme.split()
    if len(words) > 24:
        theme = " ".join(words[:24]) + "…"
    top = sorted(np.argsort(-score)[:4])
    return {"theme": clean_text(theme), "short_title": "", "description": " ".join(sents[i] for i in top),
            "suite_de": None, "method": "extractif"}


def analyste(cfg, llm):
    """Agent Analyste branché sur le moteur du découpage : Ollama natif (schéma JSON imposé) avec le modèle et le
    contexte de la config, sinon le LLMClient déjà chargé (transformers, autre serveur). None sans LLM."""
    if llm.mode == "none":
        return None
    agent = roles.analyste(client=None if getattr(llm, "ollama", None) else llm)
    agent.r.update(modele=cfg.LLM_MODEL, repli="", num_ctx=getattr(cfg, "LLM_NUM_CTX", 12288))
    lex = L.charger()
    agent.lexique = lex if lex.actif else None
    return agent


def describe_section(units, sec, ctx_titles, k, n, cfg, env, agent, short_titles=()):
    """Thème, titre court, description, suite_de (numéro de la section précédente ou None) d'une section."""
    if agent is not None:
        texte = section_text(units, sec, cfg)
        demande = roles.demande_analyste(texte, ctx_titles, k, n, round((sec["end"] - sec["start"]) / 60),
                                         cfg.OUTPUT_LANGUAGE, None, cfg.GLOSSARY, L.notes_pour(texte))
        ctx = {"p": len(ctx_titles), "titres": list(short_titles), "titre_max": None,
               "lexique": agent.lexique}
        d = agent.executer(demande, ctx, cle=f"section {k}")
        if d:
            sd = d.get("suite_de")
            return {"theme": clean_text(d["theme"]), "short_title": clean_text(d.get("titre_court")).rstrip(". "),
                    "description": clean_text(d["description"]), "suite_de": sd if isinstance(sd, int) and sd > 0 else None,
                    "method": "llm"}
        print(f"  (Analyste) section {k} hors règles après {agent.essais} essais : repli extractif.")
    return extractive_describe(units, sec, cfg, env)


# ------------------------- assemblage des sections ---------------------------
def assemble_sections(units, raw, cfg, env, agent):
    results = []
    prog.etape("themes", n=len(raw))
    for idx, s in enumerate(raw, 1):
        prog.avance(idx - 1, len(raw), f"section {idx}/{len(raw)}", force=True)
        themes = [r["theme"] for r in results]
        titres = [r["short_title"] for r in results if r.get("short_title")]
        d = describe_section(units, s, themes, idx, len(raw), cfg, env, agent, titres)
        prev = results[-1] if results else None
        continues = prev is not None and d["suite_de"] == len(results)      # suite directe de la section précédente uniquement
        if prev is not None and not continues:                               # garde-fou : thèmes quasi identiques
            sim = float(np.dot(*embed_texts([prev["theme"], d["theme"]], cfg, env)))
            if sim >= cfg.THEME_SIM_CONTINUE:
                continues = True
                print(f"  section {idx} : thème quasi identique au précédent (similarité {sim:.2f}) -> suite")
        if cfg.MERGE_CONTINUING and continues and s["end"] - prev["start"] <= cfg.MAX_SECTION_SEC:
            merged = {**prev, "end": s["end"], "b": s["b"]}                # même thème : on fusionne puis on rédige à nouveau
            d2 = describe_section(units, merged, themes[:-1], len(results), len(raw), cfg, env, agent, titres[:-1])
            n_prev = len(results) - 1                                      # sections avant la section fusionnée
            merged.update(theme=d2["theme"], short_title=d2["short_title"], description=d2["description"], method=d2["method"],
                          part_of=(n_prev - 1) if n_prev and d2["suite_de"] == n_prev else prev.get("part_of"))
            results[-1] = merged
            print(f"  section {idx}/{len(raw)} fusionnée avec la précédente")
        else:
            results.append({**s, "theme": d["theme"], "short_title": d["short_title"], "description": d["description"],
                            "method": d["method"], "part_of": len(results) - 1 if continues else None})
            print(f"  section {idx}/{len(raw)} : {fmt_time(s['start'])}-{fmt_time(s['end'])}")
    return finalize_titles(results, cfg)


def short_title_of(r, cfg):
    t = clean_text(r.get("short_title")) or r["theme"]
    maxi = max(cfg.CHAPTER_TITLE_MAX, LIMITES.charger()["analyste.titre_court_car_max"])   # data/limites.yaml
    if len(t) > maxi:                                                      # coupe au dernier mot entier
        t = t[:maxi - 1].rsplit(" ", 1)[0].rstrip(",;:-–— ") + "…"
    return t


def finalize_titles(sections, cfg):
    """Titres affichés. Chaque section garde SON thème ; « partie k/m » seulement pour une suite de sections
    consécutives sur le même sujet (part_of = section immédiatement précédente)."""
    chains = []
    for i, r in enumerate(sections):
        if chains and r.get("part_of") == i - 1:
            chains[-1].append(i)
        else:
            chains.append([i])
    for chain in chains:
        m = len(chain)
        for rank, i in enumerate(chain, 1):
            r = sections[i]
            r["id"] = i + 1
            r["theme_display"] = r["theme"] + (f" (partie {rank}/{m})" if m > 1 else "")
            r["chapter_title"] = short_title_of(r, cfg) + (f" ({rank}/{m})" if m > 1 else "")
    return sections


def build_plan(sections, long_fmt):
    lines = []
    for r in sections:
        lines += [f"{to_roman(r['id'])}. Thème : {r['theme_display']}",
                  f"Section : [{fmt_clock(r['start'], long_fmt)} - {fmt_clock(r['end'], long_fmt)}]",
                  f"Description : {r['description']}", ""]
    return "\n".join(lines)


# ------------------------- étape 5 : sections d'un projet -------------------------
def build_sections(cfg, env, projects):
    """Étape 5 : frontières, thèmes, descriptions, plan texte ; remplit `project.sections`.

    Le LLM n'est chargé qu'une fois (à la première vidéo qui en a besoin) et libéré à la fin.
    """
    llm = LLMClient(cfg, env)
    loaded = []

    def one(project):
        units = project.units
        sections = []
        if cfg.RUN_THEMES and not (project.sections_json.exists() and "themes" not in cfg.FORCE):
            prog.etape("vecteurs")
            prog.info(vecteurs=cfg.EMBED_MODEL)
            raw = initial_sections(units, cfg, env)
            prog.fin_etape(sections=len(raw))
            print(f"{len(raw)} sections initiales (durées : {[round((s['end'] - s['start']) / 60, 1) for s in raw]} min)")
            if not loaded:
                llm.init()
                loaded.append(True)
            prog.info(modele=cfg.LLM_MODEL if llm.mode == "openai" else llm.mode, contexte=getattr(cfg, "LLM_NUM_CTX", None))
            agent = analyste(cfg, llm)
            try:
                sections = assemble_sections(units, raw, cfg, env, agent)
            finally:
                if agent is not None and agent.journal:
                    sauver_journal(project.dir / "agents_journal.json", agent.journal)
            prog.fin_etape(sections=len(sections))
            tokens = sum((e.get("tokens_entree") or 0) + (e.get("tokens_sortie") or 0) for e in getattr(agent, "journal", []))
            save_json(project.sections_json, {"source": project.source.name, "duration": project.duration,
                                              "params": {"min": cfg.MIN_SECTION_SEC, "target": cfg.TARGET_SECTION_SEC,
                                                         "max": cfg.MAX_SECTION_SEC, "embed_model": cfg.EMBED_MODEL,
                                                         "llm": llm.mode,
                                                         "llm_modele": cfg.LLM_MODEL if llm.mode == "openai" else "",
                                                         "agent": "analyste" if agent is not None else "",
                                                         "llm_tokens": tokens or getattr(llm, "tokens_total", 0)},
                                              "sections": [{k: v for k, v in r.items()} for r in sections]})
            project.plan_txt.write_text(build_plan(sections, project.long_fmt), encoding="utf-8")
        elif project.sections_json.exists():
            sections = finalize_titles(load_json(project.sections_json)["sections"], cfg)
            project.plan_txt.write_text(build_plan(sections, project.long_fmt), encoding="utf-8")
            print("Sections déjà présentes : réutilisées (FORCE = {'themes'} pour les refaire).")
        project.sections = sections
        if sections:
            print("\n" + build_plan(sections, project.long_fmt))
            print(f"Plan enregistré : {project.plan_txt}")

    try:
        with empecher_veille("sections et thèmes"):
            for_each(projects, "sections et thèmes", one)
    finally:
        if loaded:
            llm.free()
