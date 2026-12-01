"""Corrections manuelles (interface/serveur/corrections.py) et rapport partiel (montage/controle.py), sans LLM."""
import json

import yaml

from agents.lexique import Lexique
from interface.serveur import corrections as C
from montage import controle, sous_titres as ST, textes as T

TEXTES = '''# en-tête
video:
  evenement: "CPJ 2026"

chapitres:
  5:
    # thème · 10 min
    publier: true
    titre: "Ton nom de missionnaire"
    youtube_titre: "Missionnaire : ta vie trahit-elle ton appel ?"
    miniature_texte: "Félochip exige l'international"
    chapitres_youtube: |
      00:30 Le sens du fellowship
    youtube_description: |
      Une question.

  6:
    titre: "Autre"
    youtube_description: |
      Rien.
'''


def projet(tmp_path):
    m = tmp_path / "montage"
    (m / "05").mkdir(parents=True)
    (m / "textes.yaml").write_text(TEXTES, encoding="utf-8")
    ST.ecrire_srt([(0.0, 2.0, "Félochip signifie avec d'autres."), (2.0, 4.0, "Amen.")], m / "05" / "sous_titres.srt")
    return tmp_path


def test_remplacer_champs_garde_le_reste():
    n = T.remplacer_champs(TEXTES, 5, {"miniature_texte": "Avec les autres", "youtube_description": "Ligne 1\nLigne 2"})
    d = yaml.safe_load(n)
    assert d["chapitres"][5]["miniature_texte"] == "Avec les autres"
    assert d["chapitres"][5]["youtube_description"] == "Ligne 1\nLigne 2\n"
    assert d["chapitres"][6] == yaml.safe_load(TEXTES)["chapitres"][6] and "# thème · 10 min" in n
    assert T.remplacer_champs(n, 5, {"miniature_texte": "Félochip exige l'international",
                                     "youtube_description": "Une question."}) == TEXTES


def test_enregistrer_textes_sous_titres_et_marque_manuelle(tmp_path):
    d = projet(tmp_path)
    r = C.enregistrer(d, 5, {"miniature_texte": "Avec les autres", "titre": "Ton nom de missionnaire"},
                      {"0": "Fellowship signifie avec d'autres."})
    assert r == {"modifies": ["miniature_texte", "sous_titres"], "refaire": "film"}
    assert T.charger(d / "montage/textes.yaml")["chapitres"][5]["miniature_texte"] == "Avec les autres"
    assert ST.lire_srt(d / "montage/05/sous_titres.srt")[0][2] == "Fellowship signifie avec d'autres."
    assert json.loads((d / "montage/relecture.json").read_text())["5"]["manuel"] == "Avec les autres"
    assert C.enregistrer(d, 5, {"youtube_titre": "Un autre titre YouTube pour ce chapitre"})["refaire"] == "textes"
    assert C.enregistrer(d, 5, {"miniature_texte": "Avec les autres"})["refaire"] is None


def test_problemes_et_mots_douteux():
    rap = {"textes": ["chapitre 5 · miniature_texte : mot(s) douteux « Félochip »", "chapitre 6 · titre vide"],
           "chapitres": {5: "volume de l'enseignement -16.7 LUFS (visé -14); miniature « X » à revoir : texte peu lisible"}}
    p = C.problemes(5, rap, {"5": {"texte": "Y", "relu": True, "ok": False, "problemes": ["texte lu « Y »"]}})
    assert [x["champ"] for x in p] == ["miniature_texte", None, "miniature_texte", "miniature_texte"]
    assert p[1]["type"] == "technique"
    lex = Lexique(lambda m: m.lower() in {"exige", "l'international", "avec", "les", "autres"})
    assert C.douteux({"miniature_texte": "Félochip exige l'international", "titre": "Avec les autres"}, lex) == \
        {"miniature_texte": ["Félochip"]}


def test_ajouter_glossaire(tmp_path):
    g = tmp_path / "glossaire.yaml"
    g.write_text("# commentaire\nmots_admis:\n  - CMCI\n\ncorrections:\n  Félochip: fellowship\n", encoding="utf-8")
    assert C.ajouter_glossaire("Andoseh", g)["ajoute"]
    assert not C.ajouter_glossaire("andoseh", g)["ajoute"]
    d = yaml.safe_load(g.read_text())
    assert d["mots_admis"] == ["CMCI", "Andoseh"] and d["corrections"] == {"Félochip": "fellowship"}
    assert "# commentaire" in g.read_text()


def test_commande_refaire():
    plan_, est = C.commande_refaire("jour-3", [5], "miniature")
    argv = plan_["commandes"][0]["argv"]
    assert argv[-4:] == ["--sections", "5", "--etapes", "exports,relecture,controle"] and est["chapitres_estimes"] == 1


def test_rapport_partiel_garde_les_autres_chapitres(tmp_path):
    p = tmp_path / "rapport.md"
    controle.ecrire_rapport(p, "v", {3: [], 5: ["volume bas"], 6: ["image figée vers 3.0 s"]},
                            ["chapitre 5 · titre vide", "chapitre 6 · titre vide"], {6: ["redacteur"]})
    par, txt = controle.fusionner_rapport(p, {5: []}, [])
    assert par == {3: [], 5: [], 6: ["image figée vers 3.0 s"]} and txt == ["chapitre 6 · titre vide"]
