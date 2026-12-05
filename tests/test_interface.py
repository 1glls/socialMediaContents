"""Interface (python -m interface) : journal d'avancement, plans de traitement, catalogue, accès — sans vidéo ni LLM."""
import json

import pytest

from decoupage import progression as prog
from decoupage.config import Config
from decoupage.utils import reglages_cli
from interface.serveur import catalogue, options, progres, sorties, sources
from montage.config import MontageConfig


@pytest.fixture
def journal(tmp_path, monkeypatch):
    """Journal de progression vierge dans un dossier temporaire."""
    monkeypatch.delenv("SMC_PROGRESSION", raising=False)
    monkeypatch.setattr(prog, "_etat", {"dossiers": [], "pipeline": "", "etape": "", "dernier": 0.0, "tampon": []})
    return tmp_path


def test_progression_ecrit_et_se_relit(journal):
    prog.debut("montage", ["textes", "assemblage"])
    prog.dossier(journal)                                     # dossier connu après le début : « debut » recopié
    prog.etape("textes", n=4)
    prog.avance(2, 4, "chapitre 3 · Rédacteur", force=True)
    prog.info(modele="ministral-3:14b")
    r = progres.derniere(journal / "progression.jsonl")
    assert [e["nom"] for e in r["etapes"]] == ["textes", "assemblage"]
    assert r["etapes"][0]["etat"] == "en_cours" and r["etapes"][0]["fraction"] == 0.5
    assert r["detail"] == "chapitre 3 · Rédacteur" and r["infos"]["modele"] == "ministral-3:14b"
    assert 0 < r["pourcentage"] < 100 and r["actif"]
    prog.fin_etape()
    prog.etape("assemblage", n=2)
    prog.fin_etape()
    prog.fin()
    r = progres.derniere(journal / "progression.jsonl")
    assert r["termine"] and r["pourcentage"] == 100 and not r["actif"]


def test_progression_detail_sans_compteur(journal):
    prog.dossier(journal)
    prog.debut("montage", ["textes"])
    prog.etape("textes", n=10)
    prog.avance(4, 10, "chapitre 5", force=True)
    prog.avance(None, None, "chapitre 5 · essai 2", force=True)   # détail seul : le compteur reste à 4
    s = progres.derniere(journal / "progression.jsonl")["etapes"][0]
    assert s["i"] == 4 and s["detail"] == "chapitre 5 · essai 2"


def test_progression_erreur(journal):
    prog.dossier(journal)
    prog.debut("decoupage", ["audio", "transcription"])
    prog.etape("transcription", n=100)
    prog.erreur("disque plein")
    r = progres.derniere(journal / "progression.jsonl")
    assert r["erreur"] == "disque plein" and r["etapes"][1]["etat"] == "echec" and not r["actif"]


def test_reglages_cli_types():
    d = reglages_cli(Config, ["WHISPER_MODEL=small", "TARGET_SECTION_SEC=600", "MERGE_CONTINUING=false",
                              "THEME_SIM_CONTINUE=0.9", "FORCE=themes,video"])
    assert d == {"WHISPER_MODEL": "small", "TARGET_SECTION_SEC": 600, "MERGE_CONTINUING": False,
                 "THEME_SIM_CONTINUE": 0.9, "FORCE": {"themes", "video"}}
    assert reglages_cli(MontageConfig, ["SECTIONS=1-3,7", "CRF=22"]) == {"SECTIONS": [1, 2, 3, 7], "CRF": 22}
    with pytest.raises(ValueError):
        reglages_cli(Config, ["INCONNU=1"])


def test_options_vers_arguments():
    args = options.arguments({"WHISPER_MODEL": "small", "CRF": 22, "publication.mode": "delai", "publication.delai_heures": 48}, "montage")
    assert args == ["--reglage", "CRF=22", "--chaine", "publication.mode=delai", "--chaine", "publication.delai_heures=48"]
    assert options.arguments({"WHISPER_MODEL": "small", "CRF": 22}, "decoupage") == ["--reglage", "WHISPER_MODEL=small"]


def test_catalogue_options_lit_les_valeurs_par_defaut():
    cat = options.catalogue()
    par_id = {o["id"]: o for o in cat["options"]}
    assert par_id["TARGET_SECTION_SEC"]["defaut"] == Config().TARGET_SECTION_SEC
    assert par_id["ENCODEUR"]["defaut"] == MontageConfig().ENCODEUR
    assert all(o["groupe"] in cat["groupes"] for o in cat["options"])


def test_plan_fermeture_et_commandes_nouvelle_source():
    pl = sorties.plan({"source": "data/CPJ2026-day3.mp4", "sorties": ["films"], "options": {"CRF": 22}})
    assert pl["sorties"] == ["transcription", "themes", "textes", "sous_titres", "films"]
    dec, mon = pl["commandes"]
    assert dec["argv"][2:6] == ["decoupage", "data/CPJ2026-day3.mp4", "--sorties", "transcription,themes"]
    assert mon["argv"][2:5] == ["montage", "outputs/cpj2026-day3", "--tout"] and "CRF=22" in mon["argv"]


def test_plan_playlist_et_video_existante():
    pl = sorties.plan({"source": "https://www.youtube.com/playlist?list=PLx", "sorties": ["textes"], "playlist_items": "1,3"})
    assert "--playlist-items" in pl["commandes"][0]["argv"] and pl["commandes"][1]["pour_chaque_projet"]
    fiche = {"id": "cpj2026-day2", "source": "CPJ2026-day2.mp4",
             "sorties": {"transcription": True, "themes": True, "textes": 12, "films": 0}}
    pl = sorties.plan({"source": "outputs/cpj2026-day2", "sorties": ["films", "publication"]}, fiche)
    assert [c["pipeline"] for c in pl["commandes"]] == ["montage", "publication"]          # rien à redécouper
    assert [e["reutilise"] for e in pl["etapes"]][:3] == [True, True, True]
    pl = sorties.plan({"source": "outputs/cpj2026-day2", "sorties": ["themes"], "forcer": ["themes"]}, fiche)
    assert pl["commandes"][0]["argv"][-2:] == ["--force", "themes"] and "data/CPJ2026-day2.mp4" in pl["commandes"][0]["argv"]


def test_refaire_les_textes_refait_la_suite():
    fiche = {"id": "d2", "source": "d2.mp4", "sorties": {"transcription": True, "themes": True, "textes": 12, "sous_titres": 12, "films": 12}}
    pl = sorties.plan({"source": "outputs/d2", "sorties": ["films"], "forcer": ["textes"], "options": {"SECTIONS": "1,3"}}, fiche)
    argv = pl["commandes"][0]["argv"]
    assert argv[argv.index("--force") + 1] == "textes,sous_titres,medias,animation,assemblage"
    assert "SECTIONS=1,3" in argv and [e["reutilise"] for e in pl["etapes"]] == [True, True, False, False, False]


def test_publication_seule_quand_les_films_sont_prets():
    fiche = {"id": "d2", "source": "d2.mp4", "sorties": {"transcription": True, "themes": True, "textes": 12, "sous_titres": 12, "films": 12}}
    pl = sorties.plan({"source": "outputs/d2", "sorties": ["publication"], "options": {"SECTIONS": "2,5"}}, fiche)
    assert [c["pipeline"] for c in pl["commandes"]] == ["publication"]
    assert pl["commandes"][0]["argv"][-2:] == ["--reglage", "SECTIONS=2,5"]


def test_estimation_ne_compte_pas_le_reutilise():
    fiche = {"id": "x", "sorties": {"transcription": True, "themes": True}}
    e = sorties.estimer(sorties.plan({"source": "outputs/x", "sorties": ["themes"]}, fiche), 3600)
    assert e["temps_s"] == 0
    e = sorties.estimer(sorties.plan({"source": "data/x.mp4", "sorties": ["transcription"]}), 3600)
    assert e["temps_s"] > 3600


def test_playlist_yt_dlp():
    d = {"_type": "playlist", "title": "CPJ", "entries": [
        {"id": "a1", "title": "Jour 1", "duration": 3600.4},
        {"id": "b2", "title": "[Private video]", "duration": None}]}
    r = sources.analyser_playlist_json(d)
    assert r["type"] == "playlist" and [e["index"] for e in r["entrees"]] == [1, 2]
    assert r["entrees"][0]["duree_s"] == 3600 and r["entrees"][1]["disponible"] is False


def test_nom_sur():
    assert sources.nom_sur("../../etc/passwd") == "passwd"
    assert sources.nom_sur("Prédication du 5 mai.mp4") == "Prédication du 5 mai.mp4"


def test_catalogue_fiche(tmp_path):
    d = tmp_path / "cpj-test"
    (d / "montage").mkdir(parents=True)
    (d / "transcript.json").write_text(json.dumps({"meta": {}, "units": [{"start": 0, "end": 12.5, "text": "x"}]}))
    (d / "sections.json").write_text(json.dumps({"source": "cpj.mp4", "duration": 600, "params": {"llm": "openai", "llm_modele": "m"},
                                                 "sections": [{"id": 1, "start": 0, "end": 300}, {"id": 2, "start": 300, "end": 600}]}))
    (d / "montage" / "textes.yaml").write_text("video:\n  evenement: CPJ\n  jour: Day 9\nchapitres:\n  1: {titre: T}\n  2: {titre: U, a_reprendre: redaction}\n")
    (d / "montage" / "01_t.mp4").write_bytes(b"")
    (d / "montage" / "manifest.json").write_text(json.dumps({"1": {"youtube_id": "abc"}}))
    (d / "montage" / "rapport.md").write_text("**À regarder en priorité à la publication** : chapitres 2\n\n"
                                              "- **Chapitre 1** : ok\n- **Chapitre 2** : volume -17 LUFS\n")
    f = catalogue.fiche(d)
    assert f["titre"] == "CPJ · Day 9" and f["chapitres"] == 2 and f["duree_s"] == 600
    assert f["sorties"]["films"] == 1 and f["sorties"]["publies"] == 1 and f["a_reprendre"] == [2]
    assert f["alertes"] == {"priorite": [2], "nombre": 1}
    det = catalogue.detail(d)
    assert det["chapitres_detail"][0]["film"] == "outputs/cpj-test/montage/01_t.mp4"
    assert det["chapitres_detail"][1]["alerte"] == "volume -17 LUFS"
    assert catalogue.totaux([f])["publies"] == 1


def test_acces_et_chemins(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from interface.serveur import app as A
    from interface.serveur.taches import Gestionnaire
    monkeypatch.setattr(A, "FICHIER_ACCES", tmp_path / "interface.json")
    g = Gestionnaire(tmp_path)
    c = TestClient(A.creer_app(g))                            # client « testclient » : pas une adresse locale
    assert c.get("/api/catalogue").status_code == 401
    assert c.post("/api/connexion", json={"code": "0000-0000-x"}).status_code == 401
    code = json.loads((tmp_path / "interface.json").read_text())["code"]
    assert c.post("/api/connexion", json={"code": code}).status_code == 200
    assert c.get("/api/sorties").status_code == 200
    assert c.get("/api/fichier", params={"chemin": "../../etc/passwd"}).status_code == 403
    assert c.get("/api/fichier", params={"chemin": "outputs/../decoupage/config.py"}).status_code == 403


def test_reessayer(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from interface.serveur import app as A
    from interface.serveur.taches import Gestionnaire
    g = Gestionnaire(tmp_path)                                # sans demarrer() : pas de boucle, rien n'est lancé
    plan_ = {"commandes": [{"argv": ["true"], "libelle": "a"}, {"argv": ["true"], "libelle": "b"}], "sorties": []}
    t = g.creer("essai", {"source": "x"}, plan_, {})
    autre = g.creer("autre", {"source": "y"}, plan_, {})
    t.update(etat="echec", index=1, code=1, fin=1.0, message="b : arrêt")
    autre.update(etat="fini")
    r = g.reessayer(t["id"])
    assert r["etat"] == "en_attente" and r["index"] == 1 and r["tentatives"] == 2 and not r["message"]
    assert g.taches[-1]["id"] == t["id"]                      # remis en fin de file
    assert "nouvelle tentative (2)" in open(t["journal"], encoding="utf-8").read()
    assert g.reessayer(autre["id"]) is None                   # fini : rien à relancer
    assert g.reessayer(t["id"]) is None                       # déjà en attente

    monkeypatch.setattr(A, "FICHIER_ACCES", tmp_path / "interface.json")
    c = TestClient(A.creer_app(g))
    code = json.loads((tmp_path / "interface.json").read_text())["code"]
    c.post("/api/connexion", json={"code": code})
    assert c.post("/api/taches/inconnu/reessayer").status_code == 404
    assert c.post(f"/api/taches/{autre['id']}/reessayer").status_code == 409
    t["etat"] = "annule"
    assert c.post(f"/api/taches/{t['id']}/reessayer").json()["tentatives"] == 3



def test_tache_a_valider_puis_reprise(tmp_path):
    """Code 3 du montage : « à valider », la file n'est pas bloquée ; la validation remet le traitement en file."""
    import sys
    from interface.serveur.taches import Gestionnaire
    g = Gestionnaire(tmp_path)
    argv = [sys.executable, "-c", "import sys; sys.exit(3)", "outputs/v"]
    t = g.creer("montage", {"source": "outputs/v"}, {"commandes": [{"argv": argv, "libelle": "Montage"}], "sorties": []}, {})
    t.update(etat="en_cours")
    g._lancer(t)
    g.procs[t["id"]].wait()
    g._suivre(t)
    assert t["etat"] == "a_valider" and t["index"] == 0 and g.en_attente_de_validation("outputs/v")
    assert g.reprendre_validation("outputs/autre") == 0
    assert g.reprendre_validation("outputs/v/") == 1 and t["etat"] == "en_attente"


def test_progression_attente():
    evts = [{"t": 1, "type": "debut", "etapes": ["correction", "validation", "textes"]},
            {"t": 2, "type": "etape", "etape": "validation"},
            {"t": 3, "type": "attente", "etape": "validation", "message": "2 chapitres à valider"}]
    r = progres.resumer(evts, maintenant=4)
    assert r["attente"] == "2 chapitres à valider" and not r["actif"] and not r["erreur"]
    assert [s["etat"] for s in r["etapes"]] == ["a_venir", "attente", "a_venir"]


def test_liste_garde_la_file_d_attente(tmp_path):
    from interface.serveur.taches import Gestionnaire
    g = Gestionnaire(tmp_path)                                # sans demarrer() : rien n'est lancé
    plan_ = {"commandes": [{"argv": ["true"], "libelle": "a"}], "sorties": []}
    vieille = g.creer("vieille", {"source": "x"}, plan_, {})  # en attente, mais plus de 50 tâches plus loin
    for i in range(60):
        g.creer(f"t{i}", {"source": "x"}, plan_, {})["etat"] = "fini"
    ids = [t["id"] for t in g.liste()]
    assert ids[0] == vieille["id"] and len(ids) == 51         # ordre de la file conservé
