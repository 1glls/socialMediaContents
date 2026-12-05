"""Tests des agents locaux sans LLM : validation des réponses, cycle d'essais (faux client), versets, fusion."""
import json
from types import SimpleNamespace

from agents import roles
from agents.base import Agent, extraire_json
from montage import bible, textes

PH = [(0.0, 3.0, "Alléluia, asseyez-vous."), (3.5, 9.0, "Dieu prépare une saison pour toi."),
      (9.5, 14.0, "Celui qui sème dans les larmes moissonne dans la joie."), (14.5, 30.0, "Le jeûne ouvre la porte."),
      (31.0, 50.0, "Ensuite vient la récolte."), (51.0, 70.0, "Garde ce que Dieu t'a donné.")]


def bonne_structure():
    return {"debut": 2, "extrait": [2, 3], "chapitres": [{"n": 2, "titre": "Une saison préparée par Dieu"},
                                                          {"n": 4, "titre": "Le jeûne ouvre la porte"},
                                                          {"n": 6, "titre": "Garder ce que Dieu donne"}]}


def test_valider_monteur_accepte_une_bonne_reponse():
    assert roles.valider_monteur(bonne_structure(), PH) == []


def test_valider_monteur_refuse_numeros_et_durees():
    d = bonne_structure() | {"extrait": [1, 6]}
    e = roles.valider_monteur(d, PH)
    assert any("consécutives" in x for x in e) and any("après le début" in x for x in e)
    d = bonne_structure() | {"chapitres": [{"n": 9, "titre": "Hors du chapitre ici"}]}
    e = roles.valider_monteur(d, PH)
    assert any("3 à 6" in x for x in e) and any("entre 1 et 6" in x for x in e)


def test_convertir_structure_en_secondes():
    st = textes.convertir_structure(bonne_structure(), PH)
    assert st["coupe_debut"] == 3.5
    assert st["extrait"] == (3.4, 14.3)
    assert [t for t, _ in st["chapitres"]] == [3.5, 51.0]          # sous-parties à moins de 30 s fusionnées


def bonne_redaction():
    return {"titre": "Une saison de moisson après les larmes", "youtube_titre": "Semer dans les larmes : quand Dieu change ta saison",
            "miniature_texte": "Ta moisson arrive", "accroche": "Tes larmes préparent ta moisson", "mot_fort": "moisson",
            "verset_ref": "Psaume 126:5", "youtube_description": "Dieu change les saisons de ceux qui lui restent fidèles. Un message d'espérance."}


def test_valider_redacteur():
    ctx = {"refs": ["Psaume 126:5"], "evenement": "CPJ 2026", "serie": False}
    assert roles.valider_redacteur(bonne_redaction(), ctx) == []
    d = bonne_redaction() | {"youtube_titre": "CPJ : la saison de la moisson pour toute ta famille", "verset_ref": "Jean 3:16",
                             "miniature_texte": "la moisson", "mot_fort": "victoire"}
    e = roles.valider_redacteur(d, ctx)
    assert any("CPJ" in x for x in e) and any("pas dans la liste" in x for x in e)
    assert any("répète" in x for x in e) and not any("mot_fort" in x for x in e)   # mot_fort absent : toléré
    liste = roles.valider_redacteur(bonne_redaction() | {"miniature_texte": "Repentance sincère Christ rafraîchissement"}, ctx)
    assert any("miniature_texte : 4 mots" in x for x in liste)


def test_schema_redacteur_limite_les_references():
    sch = roles.schema_redacteur(["Luc 4:19"], avec_serie=True)
    assert sch["properties"]["verset_ref"]["enum"] == ["Luc 4:19", ""]
    assert "titre_court_serie" in sch["required"]


class FauxClient:
    """Répond d'abord une réponse invalide, puis une valide : l'agent doit renvoyer l'erreur et réessayer."""
    def __init__(self, reponses):
        self.reponses, self.prompts = list(reponses), []

    def call(self, prompt, max_tokens=700):
        self.prompts.append(prompt)
        return self.reponses.pop(0)


def test_agent_reessaie_avec_l_erreur_de_validation():
    client = FauxClient(["pas de json", json.dumps(bonne_structure() | {"extrait": [1, 6]}), "```json\n" + json.dumps(bonne_structure()) + "\n```"])
    ag = roles.monteur(client)
    d = ag.executer("phrases", PH, cle="chapitre 1")
    assert d == bonne_structure()
    assert [j["ok"] for j in ag.journal] == [False, False, True]
    assert "consécutives" in client.prompts[2]                        # l'erreur est renvoyée au modèle


def test_agent_renvoie_none_apres_les_essais():
    ag = roles.monteur(FauxClient(["{}"] * 3))
    ag.r["repli"] = ""                                                # sans modèle de repli
    assert ag.executer("phrases", PH) is None and len(ag.journal) == 3


def test_extraire_json_ignore_la_reflexion():
    assert extraire_json('<think>{"x": 0}</think> Voici : {"a": 1}') == {"a": 1}


# --------------------------------------------------------------------------- Bible (petit fichier de test)
def petite_bible(tmp_path):
    p = tmp_path / "lsg.json"
    p.write_text(json.dumps({"livres": {"Actes des Apôtres": {"3": {"19": "Repentez-vous donc et convertissez-vous, pour que vos péchés soient effacés,",
                                                                    "20": "afin que des temps de rafraîchissement viennent de la part du Seigneur,"}},
                                        "Psaumes": {"126": {"5": "Ceux qui sèment avec larmes Moissonneront avec chants d’allégresse."}}}}),
                 encoding="utf-8")
    bible.livres.cache_clear()
    return str(p)


def test_bible_texte_alias_et_suite(tmp_path):
    f = petite_bible(tmp_path)
    assert bible.texte("Psaume 126:5", f).startswith("Ceux qui sèment")
    assert bible.texte("Actes 3:19-20", f).endswith("de la part du Seigneur,")
    assert bible.texte("Actes 3:21", f) == "" and bible.texte("n'importe quoi", f) == ""


def test_bible_verifier_verset(tmp_path):
    f = petite_bible(tmp_path)
    assert bible.verifier_verset("ceux qui sèment avec larmes moissonneront avec chants d'allégresse", "Psaume 126:5", f)[0]
    assert bible.verifier_verset("Repentez-vous donc et convertissez-vous", "Actes 3:19", f)[0]             # extrait
    assert not bible.verifier_verset("Repentez-vous donc et convertissez-vous, pour que vos péchés soient effacés, "
                                     "afin que des temps de rafraîchissement viennent", "Actes 3:19", f)[0]   # déborde sur 3:20
    bible.livres.cache_clear()


# --------------------------------------------------------------------------- fusion des propositions de secours
def test_fusion_ne_remplace_pas_un_champ_rempli(tmp_path, monkeypatch):
    cfg = SimpleNamespace(montage_dir=tmp_path)
    (tmp_path / "03").mkdir()
    (tmp_path / "03" / "textes_proposes.yaml").write_text(
        "titre: Nouveau titre\nyoutube_titre: Un titre YouTube proposé par le secours\nverset_ref: ''\n"
        "debut: 2\nextrait: [2, 3]\nchapitres: [{n: 2, titre: Une saison préparée}, {n: 4, titre: Le jeûne ouvre}, {n: 6, titre: Garder le don}]\n",
        encoding="utf-8")
    doc = {"chapitres": {3: {"titre": "Titre corrigé à la main", "youtube_titre": ""}}}
    sec = {"id": 3, "_debut": 100.0, "_fin": 200.0}
    monkeypatch.setattr(textes, "phrases_francaises", lambda *a, **k: PH)
    assert textes.fusionner_propositions(cfg, doc, [sec], {3: []}) == [3]
    c = doc["chapitres"][3]
    assert c["titre"] == "Titre corrigé à la main"
    assert c["youtube_titre"] == "Un titre YouTube proposé par le secours"
    assert c["extrait"] == "00:03.4 - 00:14.3" and c["coupe_debut"] == 3.5


def test_fusion_remplace_un_brouillon_marque_a_reprendre(tmp_path, monkeypatch):
    cfg = SimpleNamespace(montage_dir=tmp_path)
    (tmp_path / "05").mkdir()
    (tmp_path / "05" / "textes_proposes.yaml").write_text("titre: Titre du secours\nyoutube_titre: Titre YouTube du secours\n",
                                                          encoding="utf-8")
    doc = {"chapitres": {5: {"titre": "Brouillon simple", "youtube_titre": "Brouillon", "a_reprendre": "redaction,structure"}}}
    textes.fusionner_propositions(cfg, doc, [{"id": 5, "_debut": 0.0, "_fin": 60.0}], {})
    c = doc["chapitres"][5]
    assert c["titre"] == "Titre du secours" and c["youtube_titre"] == "Titre YouTube du secours"
    assert c["a_reprendre"] == "structure"


def test_valider_redacteur_refuse_vouvoiement_hashtag_et_liste():
    ctx = {"refs": [], "evenement": "", "serie": False}
    d = bonne_redaction() | {"verset_ref": "", "youtube_titre": "Découvrez la joie du service #réveil spirituel",
                             "miniature_texte": "Réveil, joie"}
    e = roles.valider_redacteur(d, ctx)
    assert any("tutoie" in x for x in e) and any("hashtag" in x for x in e) and any("liste" in x for x in e)


# --------------------------------------------------------------------------- rédaction par Claude (sans appel réel)
def _dossiers(tmp_path, ids):
    for sid in ids:
        d = tmp_path / f"{sid:02d}"
        d.mkdir()
        (d / "dossier_redaction.md").write_text(f"# Dossier\n\nconsignes\n\n## Chapitre\nChapitre {sid}.\n\n## Phrases\n1. a\n",
                                                encoding="utf-8")


def test_lire_reponse_claude_accepte_plusieurs_formes_de_cles():
    from montage.redaction_claude import lire_reponse
    texte = "Voici :\n```yaml\n3:\n  titre: \"Un titre : oui\"\nchapitre 7:\n  titre: b\n\"09\":\n  titre: c\n```\n"
    assert {k: v["titre"] for k, v in lire_reponse(texte).items()} == {3: "Un titre : oui", 7: "b", 9: "c"}


def test_partie_chapitre_et_demande_avec_erreurs(tmp_path):
    from montage.redaction_claude import demande, partie_chapitre
    _dossiers(tmp_path, [4])
    partie = partie_chapitre(tmp_path / "04" / "dossier_redaction.md")
    assert partie.startswith("## Chapitre") and "consignes" not in partie
    m = demande({4: partie}, {4: {"titre": "x"}}, {4: ["titre trop court"]})
    assert "# Chapitre 4" in m and "### Phrases" in m and "- titre trop court" in m and "titre: x" in m


def test_rediger_claude_renvoie_les_erreurs_une_fois_puis_ecrit(tmp_path):
    import yaml
    from montage import redaction_claude as R
    _dossiers(tmp_path, [1, 2])
    demandes = []

    def faux_appel(exe, prompt, modele, **_):
        demandes.append(prompt)
        if len(demandes) == 1:
            return {"result": "```yaml\n1:\n  titre: bon\n2:\n  titre: court\n```", "modelUsage": {"s": {"inputTokens": 10}}}
        return {"result": "```yaml\n2:\n  titre: corrigé\n```"}

    journal = []
    faits = R.rediger(tmp_path, [1, 2], valider=lambda sid, d: [] if d["titre"] != "court" else ["trop court"],
                      exe="claude", journal=journal, appel=faux_appel)
    assert sorted(faits) == [1, 2] and len(demandes) == 2
    assert "# Chapitre 2" in demandes[1] and "# Chapitre 1" not in demandes[1]
    assert yaml.safe_load((tmp_path / "02" / "textes_proposes.yaml").read_text(encoding="utf-8"))["titre"] == "corrigé"
    assert {(e["cle"], e["ok"]) for e in journal if e["cle"].startswith("chapitre")} >= {("chapitre 1", True), ("chapitre 2", True)}


def test_rediger_claude_indisponible_laisse_la_main_aux_agents_locaux(tmp_path):
    from montage import redaction_claude as R
    from montage.controle import echecs_agents
    _dossiers(tmp_path, [1, 2])
    journal = []
    faits = R.rediger(tmp_path, [1, 2], valider=lambda sid, d: [], exe="claude", journal=journal,
                      appel=lambda *a, **k: {"is_error": True, "result": "limite d'usage atteinte"})
    assert faits == [] and not (tmp_path / "01" / "textes_proposes.yaml").exists()
    import json
    (tmp_path / "j.json").write_text(json.dumps(journal), encoding="utf-8")
    assert echecs_agents(tmp_path / "j.json") == {1: ["claude"], 2: ["claude"]}


def test_agent_ignore_un_modele_absent_d_ollama(monkeypatch):
    from agents.base import Agent
    a = Agent("redacteur", "s", {}, None)
    a.r.update(modele="qwen3:14b", repli="qwen2.5-7b-12k")
    monkeypatch.setattr(a, "installes", lambda: ["qwen2.5-7b-12k:latest", "qwen2.5-7b-12k"])
    assert a.modeles() == ["qwen2.5-7b-12k"]
    monkeypatch.setattr(a, "installes", lambda: None)              # serveur éteint : on garde la liste
    assert a.modeles() == ["qwen3:14b", "qwen2.5-7b-12k"]


def test_echec_local_repris_par_claude_n_est_plus_signale(tmp_path):
    import json
    from montage.controle import echecs_agents
    j = [{"role": "redacteur", "cle": "chapitre 4", "ok": False}, {"role": "claude", "cle": "chapitre 4", "ok": True},
         {"role": "monteur", "cle": "chapitre 5", "ok": False}, {"role": "claude", "cle": "lot [4]", "ok": True}]
    (tmp_path / "j.json").write_text(json.dumps(j), encoding="utf-8")
    assert echecs_agents(tmp_path / "j.json") == {5: ["monteur"]}


def test_empecher_veille_sans_systemd(monkeypatch):
    """Sans systemd-inhibit (Colab, Windows...), le bloc tourne normalement."""
    import shutil
    from decoupage.utils import empecher_veille
    monkeypatch.setattr(shutil, "which", lambda _: None)
    with empecher_veille("essai") as v:
        assert v.proc is None


def test_lire_reponse_repare_les_chapitres_en_accolades():
    from montage import redaction_claude as R
    texte = ("```yaml\n3:\n  titre: \"T\"\n  chapitres:\n    - {n: 14, titre: Dieu a-t-il besoin de toi ?}\n"
             "    - {n: 20, titre: \"Soumission, pas ambition : le choix\"}\n```")
    d = R.lire_reponse(texte)
    assert d[3]["chapitres"] == [{"n": 14, "titre": "Dieu a-t-il besoin de toi ?"},
                                 {"n": 20, "titre": "Soumission, pas ambition : le choix"}]


def test_echec_rattrape_plus_signale(tmp_path):
    from montage.controle import echecs_agents
    j = [{"role": "claude", "cle": "chapitre 7", "ok": False}, {"role": "monteur", "cle": "chapitre 7", "ok": True},
         {"role": "claude", "cle": "chapitre 8", "ok": False}]
    (tmp_path / "j.json").write_text(json.dumps(j))
    assert echecs_agents(tmp_path / "j.json", {7: "", 8: "structure"}) == {8: ["claude"]}


# --------------------------------------------------------------------------- Analyste et Correcteur
def _lexique(mots=(), corrections=None):
    from agents import lexique as L
    connus = set("dieu appelle chacun à une vie qui le la les de et est un une ce il nous parle du sang alliance "
                 "fellowship communion avec frère aujourd'hui aujourd hui vrai titre section foi thème sa son "
                 "élie élisée prophète".split()) | set(mots)
    return L.Lexique(lambda m: m.lower() in connus, (), corrections or {})


def test_valider_analyste():
    ok = {"theme": "Dieu appelle chacun à une vie qui correspond vraiment à son appel particulier",
          "titre_court": "Un appel, une vie", "description": "Phrase une ici. Phrase deux ici. Phrase trois ici.",
          "suite_de": 0}
    ctx = {"p": 2, "titres": ["Autre titre"], "titre_max": 45}
    assert roles.valider_analyste(ok, ctx) == []
    assert roles.valider_analyste({**ok, "suite_de": 2}, ctx) == []
    e = roles.valider_analyste({**ok, "suite_de": 1, "titre_court": "**1. Autre titre**", "theme": "Foi",
                                "description": "Court."}, ctx)
    assert any("suite_de" in x for x in e) and any("Markdown" in x for x in e)
    assert any("theme : 1 mots" in x for x in e) and any("description" in x for x in e)
    assert any("déjà pris" in x for x in roles.valider_analyste({**ok, "titre_court": "autre TITRE"}, ctx))
    assert any("suite_de : 0" in x for x in roles.valider_analyste({**ok, "suite_de": 1}, {"p": 0}))
    lx = _lexique()
    e = roles.valider_analyste({**ok, "titre_court": "Le Félochip"}, {**ctx, "lexique": lx})
    assert any("Félochip" in x for x in e)


def test_valider_correcteur():
    lx = _lexique()
    ctx = {"mots": ["Félochip", "Elie"], "lexique": lx}
    assert roles.valider_correcteur({"corrections": [{"n": 1, "decision": "corriger", "remplacement": "fellowship"},
                                                     {"n": 2, "decision": "garder", "remplacement": ""}]}, ctx) == []
    e = roles.valider_correcteur({"corrections": [{"n": 1, "decision": "corriger", "remplacement": "Félochipe"}]}, ctx)
    assert any("pas un mot connu" in x for x in e) and any("passages 2" in x for x in e)
    e = roles.valider_correcteur({"corrections": [{"n": 1, "decision": "corriger", "remplacement": "un deux trois quatre cinq"},
                                                  {"n": 3, "decision": "garder", "remplacement": ""}]}, ctx)
    assert any("5 mots" in x for x in e) and any("n entre 1 et 2" in x for x in e)


def _mots(*textes):
    return [{"start": float(i), "end": i + 0.8, "mot": t} for i, t in enumerate(textes)]


def test_correction_glossaire_groupes_et_application():
    from montage import correction as C
    lx = _lexique(corrections={"Félochip": "fellowship", "Frézac": "Frère Zach"})
    m = _mots("Nous", "parle", "du", "Félochip.", "aujourd", "'hui", "avec", "Frézac,", "et", "Bwanga")
    assert C.groupes(m)[4] == (4, 6)                         # « aujourd » + « 'hui » : un seul mot écrit
    assert [t for _, _, t in C.douteux(m, lx)] == ["Félochip.", "Frézac,", "Bwanga"]
    r = C.corriger(m, lx, agent=None)
    assert [(c["avant"], c["apres"], c["origine"]) for c in C.appliquees(r)] == \
        [("Félochip.", "fellowship.", "glossaire"), ("Frézac,", "Frère Zach,", "glossaire")]
    assert [(e["avant"], e["origine"]) for e in r["elements"] if not e["apres"]] == [("Bwanga", "sans_reponse")]
    out = C.appliquer(m, r)
    assert [w["mot"] for w in out][3] == "fellowship." and out[7]["mot"] == "Frère Zach,"
    assert C.appliquer(m[:-1], r) == m[:-1]                  # mots.json changé : corrections ignorées
    assert C.version(r) and C.version({"corrections": []}) == ""
    assert "2 mot(s) corrigé(s) par le glossaire" in C.resume(r) and "Bwanga" in C.resume(r)


def test_correction_par_agent():
    from montage import correction as C
    lx = _lexique()
    m = _mots("Le", "prophète", "Élie", "et", "Elisé,", "et", "Bwanga")

    class Faux:
        def __init__(self): self.demandes = []
        def executer(self, demande, ctx, cle=""):
            self.demandes.append((demande, ctx))
            return {"corrections": [{"n": 1, "decision": "corriger", "remplacement": "Élisée"},
                                    {"n": 2, "decision": "garder", "remplacement": ""}]}
    a = Faux()
    r = C.corriger(m, lx, a, theme="Les prophètes")
    assert "[[Elisé]]" in a.demandes[0][0] and a.demandes[0][1]["mots"] == ["Elisé", "Bwanga"]
    assert C.appliquees(r)[0]["apres"] == "Élisée," and C.compter(r) == {"correcteur": 1, "gardes": 1}


def test_sous_titres_refaits_si_corrections_changent(tmp_path):
    from montage import sous_titres as S
    m = _mots("Dieu", "nous", "parle.")
    reg = {"langues": []}
    S.preparer_sous_titres(m, 0, 3, tmp_path, reg, version="")
    m2 = [*m[:2], {**m[2], "mot": "appelle."}]
    S.preparer_sous_titres(m2, 0, 3, tmp_path, reg, version="")      # même version : srt gardé
    assert "parle." in (tmp_path / "sous_titres.srt").read_text()
    S.preparer_sous_titres(m2, 0, 3, tmp_path, reg, version="abc")   # corrections nouvelles : srt refait
    assert "appelle." in (tmp_path / "sous_titres.srt").read_text()


def test_correcteur_garde_fous():
    from agents import lexique as L
    from montage import correction as C
    lx = _lexique(mots=["plaît", "rabbi", "crapaud"])
    assert C.circonflexe("plait", lx) == "plaît" and C.circonflexe("Bwanga", lx) is None
    assert L.ressemblance("crabeau", "crapaud") > roles.RESSEMBLANCE_MIN > L.ressemblance("Rabaka", "Rabbi")
    ctx = {"mots": ["Rabaka", "crabeau"], "lexique": lx}
    e = roles.valider_correcteur({"corrections": [{"n": 1, "decision": "corriger", "remplacement": "Rabbi"},
                                                  {"n": 2, "decision": "corriger", "remplacement": "crapaud"}]}, ctx)
    assert len(e) == 1 and "ne sonne pas" in e[0] and "n°1" in e[0]
    r = C.corriger(_mots("s'il", "te", "plait,", "voix", "de", "crabeau"), lx, agent=None)
    assert [(c["apres"], c["origine"]) for c in C.appliquees(r)] == [("plaît,", "orthographe")]


def test_correcteur_mot_repete_garde():
    """« Rabaka Rabaka » (parler en langues) : jamais envoyé au modèle ; corrections de l'agent « à vérifier »."""
    from montage import correction as C
    lx = _lexique()

    class Faux:
        def __init__(self): self.mots = []
        def executer(self, demande, ctx, cle=""):
            self.mots += ctx["mots"]
            return {"corrections": [{"n": 1, "decision": "corriger", "remplacement": "Élisée"}]}
    a = Faux()
    r = C.corriger(_mots("Rabaka,", "Rabaka.", "le", "prophète", "Elisé"), lx, a)
    assert a.mots == ["Elisé"] and [e["origine"] for e in r["elements"]][:2] == ["repete", "repete"]
    assert "Correcteur ou à la main : « Elisé » → « Élisée »" in C.resume(r) and "Rabaka" in C.resume(r)



# --------------------------------------------------------------------------- validation manuelle avant le rendu
def _video_a_valider(tmp_path):
    """Dossier de vidéo minimal : sections.json, un chapitre avec mots.json et corrections.json."""
    from montage import correction as C
    m = _mots("Le", "prophète", "Elisé", "et", "Félochip.", "Bwanga")
    lx = _lexique(corrections={"Félochip": "fellowship"})
    r = C.corriger(m, lx, agent=None)
    d = tmp_path / "outputs" / "v"
    (d / "montage" / "01").mkdir(parents=True)
    (d / "montage" / "01" / "mots.json").write_text(json.dumps({"mots": m}))
    C.ecrire(d / "montage" / "01" / "corrections.json", r)
    sec = {"source": "v.mp4", "duration": 120, "sections": [
        {"id": 1, "start": 0, "end": 60, "a": 0, "b": 1, "theme": "Un thème", "short_title": "Titre", "description": "D.",
         "part_of": None, "method": "llm"},
        {"id": 2, "start": 60, "end": 120, "a": 1, "b": 2, "theme": "Deux", "short_title": "Autre", "description": "E.",
         "part_of": None, "method": "extractif"}]}
    (d / "sections.json").write_text(json.dumps(sec))
    return d, m


def test_validation_page_et_decisions(tmp_path):
    from montage import correction as C, validation as V
    d, m = _video_a_valider(tmp_path)
    assert V.demander(d, [1, 2]) == [1, 2] and V.restants(d) == [1, 2]
    p = V.page(d)
    el = {e["mot"]: e for e in p["chapitres"][0]["elements"]}
    assert set(el) == {"Elisé", "Félochip", "Bwanga"}
    assert el["Félochip"]["propose"] == "fellowship" and el["Félochip"]["gauche"] == "Le prophète Elisé et"
    assert el["Bwanga"]["propose"] is None and el["Elisé"]["debut"] == 2.0
    assert p["chapitres"][1]["correction_faite"] is False and p["a_traiter"] == []     # 1 et 2 demandés
    V.ecrire(d, {"demandes": [1]})
    assert V.page(d, requise=True)["a_traiter"] == [2] and V.page(d, requise=False)["a_traiter"] == [2]
    V.demander(d, [1, 2])
    r, (admis, fautes, notes) = V.valider_chapitre(d, 1, {"theme": "Thème revu", "short_title": "Titre revu", "description": "D."}, {
        2: {"decision": "manuel", "texte": "Élisée", "retenir": True},          # mot inconnu corrigé à la main
        4: {"decision": "refuse"},                                              # correction du glossaire refusée
        5: {"decision": "accepte", "retenir": True,                             # « Bwanga » est juste, avec une note
            "note": "  village de l'orateur,\n à ne pas traduire "}})
    assert r == {"restants": [2], "theme_modifie": True}
    assert fautes == {"Elisé": "Élisée"} and admis == ["Bwanga"]
    assert notes == {"Bwanga": "village de l'orateur, à ne pas traduire"}
    res = C.lire(d / "montage" / "01" / "corrections.json")
    assert [e.get("note") for e in res["elements"]] == [None, None, "village de l'orateur, à ne pas traduire"]
    assert V.page(d)["chapitres"][0]["elements"][2]["note"] == "village de l'orateur, à ne pas traduire"
    assert [w["mot"] for w in C.appliquer(m, res)] == ["Le", "prophète", "Élisée", "et", "Félochip.", "Bwanga"]
    s1 = json.loads((d / "sections.json").read_text())["sections"][0]
    assert s1["theme"] == "Thème revu" and s1["chapter_title"] == "Titre revu" and s1["modifie_a_la_main"]
    try:                                                        # chapitre 2 : pas encore corrigé → refusé
        V.valider_chapitre(d, 2, requise=True)
        assert False
    except ValueError as e:
        assert "pas encore tourné" in str(e)
    assert V.valider_chapitre(d, 2, requise=False)[0]["restants"] == [] and V.demander(d, [1, 2]) == []
    try:
        V.valider_chapitre(d, 1, decisions={2: {"decision": "manuel", "texte": ""}})
        assert False
    except ValueError:
        pass


def test_validation_arrete_le_montage(tmp_path):
    """Étape validation : arrêt (AttenteValidation) tant qu'un chapitre n'est pas validé ; désactivable."""
    from types import SimpleNamespace
    import pytest
    from montage import pipeline as P, validation as V
    d, _ = _video_a_valider(tmp_path)
    ctx = SimpleNamespace(cfg=SimpleNamespace(video_dir=d, SECTIONS=[1]), sections=[{"id": 1}],
                          doc={"chapitres": {}}, chaine={})
    with pytest.raises(V.AttenteValidation):
        P.etape_validation(ctx)
    V.valider_chapitre(d, 1, requise=True)
    P.etape_validation(ctx)                                  # validé : continue
    ctx.cfg.SECTIONS = [2]
    ctx.chaine = {"validation": {"actif": False}}
    P.etape_validation(ctx)                                  # désactivé : continue sans demander


def test_glossaire_correction_retenue(tmp_path):
    from interface.serveur import corrections as K
    g = tmp_path / "glossaire.yaml"
    g.write_text("mots_admis:\n  - Zach\n\ncorrections:\n  Félochip: fellowship\n")
    assert K.ajouter_correction_glossaire("Elisé", "Élisée", g)["ajoute"]
    assert not K.ajouter_correction_glossaire("félochip", "autre", g)["ajoute"]    # déjà là : gardé
    import yaml
    assert yaml.safe_load(g.read_text())["corrections"] == {"Félochip": "fellowship", "Elisé": "Élisée"}



def test_notes_du_glossaire(tmp_path):
    """Une note retenue va au glossaire (remplacée si elle existe), puis aux agents quand le mot apparaît."""
    import yaml
    from agents import lexique as L
    from interface.serveur import corrections as K
    g = tmp_path / "glossaire.yaml"
    g.write_text("mots_admis:\n  - Zach\n\ncorrections:\n  Félochip: fellowship\n\nnotes:\n")
    K.ajouter_note_glossaire("Rabaka", "parler en langues", g)
    K.ajouter_note_glossaire("rabaka", 'parler en langues : "garder"', g)              # remplace, guillemets échappés
    K.ajouter_note_glossaire("Koumé", "lieu de la convention", g)
    assert yaml.safe_load(g.read_text())["notes"] == {"Rabaka": 'parler en langues : "garder"', "Koumé": "lieu de la convention"}
    assert L.note("RABAKA", g) == 'parler en langues : "garder"' and L.note("autre", g) == ""
    bloc = L.notes_pour("Prions. Rabaka, rabaka. Amen.", g)
    assert "- Rabaka : parler en langues" in bloc and "Koumé" not in bloc and L.notes_pour("rien", g) == ""
    assert bloc in roles.demande_correcteur("T", ["a [[Rabaka]] b"], notes=bloc)
    assert bloc in roles.demande_analyste("x", [], 1, 2, 5, notes=bloc)
    assert bloc in roles.demande_redacteur("T", "D", "x", [], notes=bloc)
    try:
        K.ajouter_note_glossaire("Rabaka", "x" * 301, g)
        assert False
    except ValueError:
        pass



# --------------------------------------------------------------------------- limites réglables (data/limites.yaml)
def test_limites_lecture_ecriture(tmp_path):
    import pytest
    from agents import limites as LIM
    f = tmp_path / "limites.yaml"
    assert LIM.charger(f) == LIM.defauts()                               # fichier absent : défauts
    LIM.ecrire({"redacteur.titre_car_max": 70, "monteur.extrait_s": [8, 20], "correcteur.ressemblance_min": 0.7}, f)
    v = LIM.charger(f)
    assert v["redacteur.titre_car_max"] == 70 and v["monteur.extrait_s"] == [8, 20] and v["correcteur.ressemblance_min"] == 0.7
    assert "titre_car_max: 70" in f.read_text() and "# Titre : caractères au plus (défaut 60)" in f.read_text()
    for faux in ({"redacteur.titre_car_max": 5}, {"monteur.extrait_s": [20, 8]}, {"inconnue": 1}):
        with pytest.raises(ValueError):
            LIM.ecrire(faux, f)
    f.write_text("redacteur:\n  titre_car_max: beaucoup\n")              # valeur illisible : défaut
    assert LIM.charger(f)["redacteur.titre_car_max"] == 60
    assert [d["cle"] for d in LIM.description(f)] == [x[0] for x in LIM.SCHEMA]
    assert LIM.intervalle(2, 3, "mots") == "2 ou 3 mots" and LIM.intervalle(3, 6, "phrases") == "3 à 6 phrases"


def test_limites_suivies_par_les_agents(tmp_path, monkeypatch):
    """Une limite changée est demandée à l'agent, contrôlée par le code et vérifiée dans le rapport."""
    from agents import limites as LIM
    from montage import textes
    monkeypatch.setattr(LIM, "FICHIER", tmp_path / "limites.yaml")
    LIM.ecrire({"redacteur.titre_car_max": 40, "redacteur.miniature_mots": [1, 4], "analyste.titre_court_car_max": 30,
                "monteur.sous_parties": [2, 4], "correcteur.remplacement_mots_max": 2})
    assert "40 caractères au plus" in roles.regles_redacteur() and "1 à 4 mots très forts" in roles.regles_redacteur()
    assert "2 à 4 sous-parties" in roles.systeme_monteur() and roles.schema_monteur()["properties"]["chapitres"]["maxItems"] == 4
    assert "1 à 2 mots" in roles.systeme_correcteur()
    assert '"titre_court" : 30 caractères' in roles.demande_analyste("x", [], 1, 2, 5)
    e = roles.valider_redacteur({"titre": "x" * 45, "youtube_titre": "y" * 50, "miniature_texte": "Un deux trois quatre",
                                 "accroche": "Dieu relève", "youtube_description": "Une phrase."}, {})
    assert any("titre : 45 caractères (40 au plus)" in x for x in e) and not any("miniature" in x for x in e)
    assert textes.limites_rapport()["titre"] == ("car", 40)
    ctx = {"mots": ["Félochip"], "lexique": None}
    e = roles.valider_correcteur({"corrections": [{"n": 1, "decision": "corriger", "remplacement": "fellow ship ok"}]}, ctx)
    assert any("3 mots (2 au plus)" in x for x in e)


def test_brouillon_de_validation(tmp_path):
    """Sauvegarde progressive : le brouillon revient avec la page, et disparaît à la validation du chapitre."""
    from montage import validation as V
    d, _ = _video_a_valider(tmp_path)
    V.demander(d, [1])
    b = {"theme": "Thème en cours", "choix": {"2": {"decision": "manuel", "texte": "Élisée", "note": "prophète"}}}
    assert V.sauver_brouillon(d, 1, b) > 0
    c = V.page(d)["chapitres"][0]
    assert c["brouillon"]["theme"] == "Thème en cours" and c["brouillon"]["choix"]["2"]["texte"] == "Élisée"
    assert V.page(d)["chapitres"][1]["brouillon"] is None
    V.valider_chapitre(d, 1, requise=True)
    assert V.page(d)["chapitres"][0]["brouillon"] is None and V.lire(d)["brouillons"] == {}
    import pytest
    with pytest.raises(ValueError):
        V.sauver_brouillon(d, 1, "pas un objet")


def test_passage_corrige_a_la_main():
    """Passage réécrit par l'utilisateur → seuls les mots changés, rattachés aux mots de Whisper (horaires gardés)."""
    from montage import correction as C
    m = _mots("Il", "a", "dit", "qu", "'on", "verra", "le", "salue", ".")
    assert [t for t, _, _ in C.jetons(m, 0, len(m))] == ["Il", "a", "dit", "qu'on", "verra", "le", "salue."]
    assert C.modifications(m, 0, len(m), "Il a dit qu'on verra le salue.") == []
    r = C.modifications(m, 0, len(m), "Il a dit qu'on verra le salut.")
    assert r == [{"i": 7, "n": 2, "avant": "salue.", "apres": "salut."}]
    r = C.modifications(m, 0, len(m), "Il a dit qu'ont verra le salue.")   # « qu » + « 'on » : 2 mots de Whisper
    assert r == [{"i": 3, "n": 2, "avant": "qu'on", "apres": "qu'ont"}]
    r = C.modifications(m, 0, len(m), "Il dit qu'on verra le salue.")      # mot effacé : rattaché à son voisin
    assert r == [{"i": 0, "n": 2, "avant": "Il a", "apres": "Il"}]
    r = C.modifications(m, 0, 3, "Alors il a dit")                       # mot ajouté au début
    assert r == [{"i": 0, "n": 1, "avant": "Il", "apres": "Alors il"}]
    res = {"signature": C.signature(m), "elements": [{**x, "origine": "main", "decision": "accepte"}
                                                     for x in C.modifications(m, 0, len(m), "Il a dit qu'on verra le salut.")]}
    assert [w["mot"] for w in C.appliquer(m, res)][-1] == "salut."
    import pytest
    with pytest.raises(ValueError):
        C.modifications(m, 0, len(m), "")


def test_validation_avec_passage_corrige(tmp_path):
    from montage import correction as C, validation as V
    d, m = _video_a_valider(tmp_path)            # « Le prophète Elisé et Félochip. Bwanga » ; douteux : 2, 4, 5
    V.demander(d, [1])
    import pytest
    with pytest.raises(ValueError, match="sa propre carte"):          # mot douteux d'une autre carte
        V.valider_chapitre(d, 1, contextes={2: {"droite": "et Fellowship. Bwanga"}})
    with pytest.raises(ValueError, match="deux façons"):
        V.valider_chapitre(d, 1, contextes={2: {"gauche": "La prophète"}, 4: {"gauche": "Les prophète Elisé et"}})
    V.valider_chapitre(d, 1, contextes={2: {"gauche": "Le prophètes"}, 4: {"gauche": "Le prophètes Elisé et"}})
    res = C.lire(d / "montage" / "01" / "corrections.json")
    main = [e for e in res["elements"] if e["origine"] == "main"]
    assert main == [{"i": 1, "n": 1, "avant": "prophète", "apres": "prophètes", "origine": "main", "decision": "accepte"}]
    assert [w["mot"] for w in C.appliquer(m, res)][:2] == ["Le", "prophètes"]
    assert any(e["origine"] == "main" for e in V.page(d)["chapitres"][0]["elements"])
