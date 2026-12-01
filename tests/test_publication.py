"""Tests de la publication YouTube sans réseau : planning, tags, ligne « À suivre », corps de la requête."""
from datetime import datetime, timezone

from montage import publication as Pub

REG = Pub.reglages({"publication": {"heure": "18:00", "fuseau": "Europe/Brussels", "par_jour": 1}})


def test_creneaux_un_par_jour_a_l_heure_locale():
    maintenant = datetime(2026, 11, 23, 10, 0, tzinfo=timezone.utc)
    assert Pub.creneaux(3, [], REG, maintenant) == ["2026-11-24T17:00:00Z", "2026-11-25T17:00:00Z", "2026-11-26T17:00:00Z"]


def test_creneaux_apres_les_dates_deja_planifiees_et_heure_d_ete():
    maintenant = datetime(2026, 3, 20, 10, 0, tzinfo=timezone.utc)
    deja = ["2026-03-28T17:00:00Z", "2026-03-29T16:00:00Z"]           # 29/03 : passage à l'heure d'été
    assert Pub.creneaux(2, deja, REG, maintenant) == ["2026-03-30T16:00:00Z", "2026-03-31T16:00:00Z"]


def test_creneaux_deux_par_jour_et_premier_jour():
    reg = REG | {"par_jour": 2, "premier_jour": "2026-12-01"}
    maintenant = datetime(2026, 11, 23, 10, 0, tzinfo=timezone.utc)
    assert Pub.creneaux(3, [], reg, maintenant) == ["2026-12-01T17:00:00Z", "2026-12-01T17:00:00Z", "2026-12-02T17:00:00Z"]


def test_tags_sans_doublon():
    assert Pub.tags("#Foi #CMFI #foi", "Saisons spirituelles", "", "CMFI") == ["Foi", "CMFI", "Saisons spirituelles"]


def test_remplacer_a_suivre_garde_le_reste_de_la_description():
    en_ligne = "Description corrigée dans Studio.\n\nÀ suivre : partie 3, « Le jeûne »." + "\n\nChapitres :\n0:00 Introduction"
    out = Pub.remplacer_a_suivre(en_ligne, "À suivre : partie 3, « Le jeûne » : https://youtu.be/abc")
    assert out == "Description corrigée dans Studio.\n\nÀ suivre : partie 3, « Le jeûne » : https://youtu.be/abc\n\nChapitres :\n0:00 Introduction"
    sans = Pub.remplacer_a_suivre("Texte.\n\nChapitres :\n0:00 Intro", "À suivre : partie 2, « X » : L")
    assert sans == "Texte.\n\nÀ suivre : partie 2, « X » : L\n\nChapitres :\n0:00 Intro"


def test_id_playlist_et_corps_video():
    assert Pub.id_playlist("https://www.youtube.com/playlist?list=PLab-12_x") == "PLab-12_x"
    assert Pub.id_playlist("") == ""
    c = Pub.corps_video("T" * 120, "D", ["Foi"], REG, "2026-11-24T17:00:00Z")
    assert len(c["snippet"]["title"]) == 100 and c["status"]["privacyStatus"] == "private"
    assert c["status"]["publishAt"] == "2026-11-24T17:00:00Z" and c["snippet"]["categoryId"] == "29"


def test_corps_video_prive_sans_date():
    c = Pub.corps_video("Titre", "D", [], REG, None)
    assert c["status"]["privacyStatus"] == "private" and "publishAt" not in c["status"]


def test_reglages_planifier_par_defaut():
    assert Pub.reglages({})["planifier"] is True
    assert Pub.reglages({"publication": {"planifier": False}})["planifier"] is False
