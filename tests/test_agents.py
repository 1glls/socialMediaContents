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

    def faux_appel(exe, prompt, modele):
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
                      appel=lambda *a: {"is_error": True, "result": "limite d'usage atteinte"})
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
