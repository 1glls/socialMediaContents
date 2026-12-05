"""Tests de la publication YouTube sans réseau : planning, tags, ligne « À suivre », corps de la requête."""
from datetime import datetime, timezone
import pytest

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


def test_mode_par_defaut_et_ancien_reglage_planifier():
    assert Pub.reglages({})["mode"] == "calendrier"
    assert Pub.reglages({"publication": {"planifier": False}})["mode"] == "prive"
    assert Pub.reglages({"publication": {"planifier": True}})["mode"] == "calendrier"
    reg = Pub.reglages({"publication": {"planifier": False, "mode": "delai"}})   # mode prime (option d'un envoi)
    assert reg["mode"] == "delai" and reg["planifier"] is True and reg["delai_heures"] == 48


def test_mode_inconnu_ou_delai_trop_court_refuse():
    import pytest
    with pytest.raises(ValueError):
        Pub.reglages({"publication": {"mode": "public"}})
    with pytest.raises(ValueError):
        Pub.reglages({"publication": {"mode": "delai", "delai_heures": 0}})


def test_apres_delai_48h_arrondi_au_quart_d_heure():
    reg = Pub.reglages({"publication": {"mode": "delai", "delai_heures": 48}})
    maintenant = datetime(2026, 12, 1, 10, 7, 30, tzinfo=timezone.utc)
    assert Pub.apres_delai([], reg, maintenant) == "2026-12-03T10:15:00Z"
    assert Pub.apres_delai(["2026-11-20T17:00:00Z"], reg, maintenant) == "2026-12-03T10:15:00Z"   # date passée : ignorée


def test_apres_delai_espace_les_envois_groupes_selon_par_jour():
    reg = Pub.reglages({"publication": {"mode": "delai", "delai_heures": 48, "par_jour": 2}})
    maintenant = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
    deja = []
    for _ in range(3):
        deja.append(Pub.apres_delai(deja, reg, maintenant))
    assert deja == ["2026-12-03T10:00:00Z", "2026-12-03T22:00:00Z", "2026-12-04T10:00:00Z"]


def test_mode_dates_heure_locale_vers_utc():
    reg = Pub.reglages({"publication": {"mode": "dates", "fuseau": "Europe/Brussels",
                                        "dates": {"3": "2026-12-10T18:00", 4: "2026-07-01T09:30", "5": ""}}})
    assert reg["dates"] == {3: "2026-12-10T17:00:00Z", 4: "2026-07-01T07:30:00Z"}


def test_mode_dates_depuis_la_ligne_de_commande_et_date_illisible():
    reg = Pub.reglages({"publication": {"mode": "dates", "dates": '{"2": "2026-12-10T18:00Z"}'}})
    assert reg["dates"] == {2: "2026-12-10T18:00:00Z"}
    with pytest.raises(ValueError):
        Pub.reglages({"publication": {"mode": "dates", "dates": {"2": "demain soir"}}})


def test_date_possible_refuse_le_passe_et_l_immediat():
    maintenant = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)
    assert Pub.date_possible("2026-12-04T12:30:00Z", maintenant)
    assert not Pub.date_possible("2026-12-04T12:05:00Z", maintenant)
    assert not Pub.date_possible("2026-12-03T18:00:00Z", maintenant)


def test_statut_avec_date_garde_les_reglages_et_retire_la_date():
    statut = {"privacyStatus": "private", "publishAt": "2026-12-10T17:00:00Z", "embeddable": True,
              "selfDeclaredMadeForKids": False, "license": "youtube", "uploadStatus": "processed"}
    assert Pub.statut_avec_date(statut, "2026-12-12T17:00:00Z") == {
        "embeddable": True, "license": "youtube", "selfDeclaredMadeForKids": False,
        "privacyStatus": "private", "publishAt": "2026-12-12T17:00:00Z"}
    assert "publishAt" not in Pub.statut_avec_date(statut, None)


def test_option_dates_passee_en_json_et_cachee():
    from interface.serveur import options as O
    args = O.arguments({"publication.mode": "dates", "publication.dates": {"3": "2026-12-10T18:00"}}, "montage")
    assert args == ["--chaine", "publication.mode=dates", "--chaine", 'publication.dates={"3": "2026-12-10T18:00"}']
    assert next(o for o in O.OPTIONS if o["id"] == "publication.dates")["niveau"] == "cache"


def test_date_choisie_passe_avant_le_mode():
    maintenant = datetime(2026, 11, 23, 10, 0, tzinfo=timezone.utc)
    reg = Pub.reglages({"publication": {"mode": "calendrier", "heure": "18:00", "par_jour": 1,
                                        "dates": {"2": "2026-11-24T20:00"}}})
    # le chapitre 2 garde sa date ; 1 et 3 prennent les jours libres suivants (le 24 est déjà pris)
    assert Pub.dates_d_envoi([1, 2, 3], [], reg, maintenant) == [
        "2026-11-25T17:00:00Z", "2026-11-24T19:00:00Z", "2026-11-26T17:00:00Z"]
    reg_delai = Pub.reglages({"publication": {"mode": "delai", "dates": {"2": "2026-11-24T20:00"}}})
    assert Pub.dates_d_envoi([1, 2], [], reg_delai, maintenant) == [None, "2026-11-24T19:00:00Z"]


def test_playlists_par_chapitre_nettoyees():
    reg = Pub.reglages({"publication": {"playlists": {
        "3": ["PLabcdefghij123", "https://www.youtube.com/playlist?list=PLabcdefghij123", "pas un id"],
        "4": "PLzzzzzzzzzzzz", "5": []}}})
    assert reg["playlists"] == {3: ["PLabcdefghij123"], 4: ["PLzzzzzzzzzzzz"]}
    assert Pub.playlists_uniques(["PLserie0000001", "PLautre0000002"], sauf=["PLserie0000001"]) == ["PLautre0000002"]
    reg_cli = Pub.reglages({"publication": {"playlists": '{"2": ["PLabcdefghij123"]}'}})
    assert reg_cli["playlists"] == {2: ["PLabcdefghij123"]}
