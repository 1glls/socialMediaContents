"""Mots douteux (agents/lexique.py) et relecture des miniatures (montage/relecture.py), sans dictionnaire ni LLM."""
import json

from agents import roles
from agents.lexique import Lexique, decouper
from montage import controle, relecture

FRANCAIS = {"exige", "l'international", "international", "avec", "les", "autres", "ton", "nom", "de", "missionnaire",
            "cache", "t", "il", "un", "cœur", "local", "trahit", "elle", "ta", "vie", "appel", "moisson", "arrive",
            "semer", "dans", "larmes", "quand", "dieu", "change", "saison", "une", "après", "tes", "préparent"}


def lex():
    return Lexique(lambda m: m.lower() in FRANCAIS, admis=["Andoseh", "Timothée"], corrections={"Félochip": "fellowship"})


def test_decouper_garde_elisions_et_traits_d_union():
    assert decouper("Félochip exige l’international, cache-t-il ?") == ["Félochip", "exige", "l'international", "cache-t-il"]


def test_lexique_refuse_les_mots_inconnus():
    L = lex()
    assert L.inconnus("Félochip exige l'international") == ["Félochip"]
    assert L.inconnus("Ton nom de missionnaire cache-t-il un cœur local ?") == []
    assert L.inconnus("CMCI 2026 : Andoseh, 1 Timothée 4:16") == []          # sigle, nombres, glossaire
    assert L.inconnus("Fellowship avec les autres") == []                    # forme correcte du glossaire
    assert "écris « fellowship »" in L.message("miniature_texte", ["Félochip"])
    assert Lexique(None).inconnus("Félochip") == []                          # sans dictionnaire : inactif


def test_valider_redacteur_refuse_un_mot_douteux():
    d = {"titre": "Ton nom de missionnaire", "youtube_titre": "Missionnaire : ta vie trahit-elle ton appel ? Quand Dieu change",
         "miniature_texte": "Félochip exige l'international", "accroche": "Ton nom", "mot_fort": "nom",
         "verset_ref": "", "youtube_description": "Une vie. Un appel."}
    ctx = {"refs": [], "evenement": "", "serie": False, "lexique": lex()}
    e = roles.valider_redacteur(d, ctx)
    assert any("miniature_texte" in x and "Félochip" in x for x in e)
    assert roles.valider_redacteur(d | {"miniature_texte": "Avec les autres"}, ctx) == []
    assert not any("Félochip" in x for x in roles.valider_redacteur(d, ctx | {"lexique": None}))


def test_valider_miniature():
    ctx = {"youtube_titre": "Missionnaire : ta vie trahit-elle ton appel ?", "refuses": ["Félochip exige l'international"],
           "lexique": lex()}
    assert roles.valider_miniature({"miniature_texte": "Avec les autres"}, ctx) == []
    assert any("refusé" in x for x in roles.valider_miniature({"miniature_texte": "Félochip exige l'international"}, ctx))
    assert any("4 mots" in x for x in roles.valider_miniature({"miniature_texte": "Avec les autres missionnaire"}, ctx))
    assert any("tutoie" in x for x in roles.valider_miniature({"miniature_texte": "Votre appel"}, ctx))


def relu(**k):
    return {"textes": ["LIVE FROM KOUME DAY3", "CPJ 2026", "FÉLOCHIP EXIGE L'INTERNATIONAL"],
            "mots_douteux": ["FÉLOCHIP"], "sens_clair": False, "lisible": True, "probleme": "mot inconnu"} | k


def test_verdict_refuse_mot_douteux_et_sens():
    pb = relecture.verdict(relu(), "Félochip exige l'international", lex())
    assert any("Félochip" in x or "FÉLOCHIP" in x for x in pb) and any("sens peu clair" in x for x in pb)


def test_verdict_ignore_le_bandeau_de_la_source_et_les_mots_connus():
    d = relu(textes=["LIVE FROM KOUME DAY3", "CPJ 2026", "AVEC LES AUTRES"], mots_douteux=["KOUME", "AUTRES"],
             sens_clair=True, probleme="")
    assert relecture.verdict(d, "Avec les autres", lex()) == []


def test_verdict_texte_coupe():
    d = relu(textes=["AVEC LES"], mots_douteux=[], sens_clair=True, probleme="")
    assert any("coupé" in x for x in relecture.verdict(d, "Avec les autres", lex()))
    assert relecture.ressemblance_lue("L'Éternel t'appelle", ["L ETERNEL", "T'APPELLE !"]) == 1.0


def test_alertes_relecture(tmp_path):
    p = tmp_path / "relecture.json"
    p.write_text(json.dumps({
        "5": {"texte": "Avec les autres", "relu": True, "problemes": [], "ok": True,
              "corrige": {"avant": "Félochip exige", "apres": "Avec les autres", "problemes_avant": ["mot(s) douteux"]}},
        "6": {"texte": "Bon texte", "relu": True, "problemes": [], "ok": True},
        "7": {"texte": "Texte", "relu": True, "problemes": ["texte peu lisible"], "ok": False},
        "8": {"texte": "Texte", "relu": False, "problemes": [], "ok": False}}))
    a = controle.alertes_relecture(p)
    assert set(a) == {5, 7, 8} and "corrigée" in a[5][0] and "à revoir" in a[7][0] and "non relue" in a[8][0]
    assert set(controle.alertes_relecture(p, {5, 6})) == {5}


def test_sens_peu_clair_seul_est_signale_sans_reecriture():
    d = relu(textes=["CPJ 2026", "FAUX FRÈRE HYPOCRITE"], mots_douteux=[], sens_clair=False, probleme="pas clair")
    pb = relecture.verdict(d, "Faux frère hypocrite", Lexique(None))
    assert pb and not relecture.a_corriger(pb)
    pb = relecture.verdict(relu(), "Félochip exige l'international", lex())
    assert relecture.a_corriger(pb) and sum("douteux" in p for p in pb) == 1 and pb[0].lower().count("lochip") == 1
