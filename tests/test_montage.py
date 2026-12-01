"""Tests des fonctions pures du pipeline 2 (montage) : aucune vidéo, aucun LLM, aucun rendu."""
import json

from montage import series as S
from montage.animation import inscrire_variables
from montage.sous_titres import couper_lignes, decouper, etiqueter, filtrer_mots, lire_srt, ecrire_srt
from montage.textes import references_citees, theme_sans_partie


def secs():
    return [
        {"id": 1, "theme": "Les saisons spirituelles et leur importance dans la vie chrétienne", "part_of": None},
        {"id": 2, "theme": "La multiplication des denrées", "part_of": 0},
        {"id": 3, "theme": "La préparation d'une convention de jeûne", "part_of": None},
        {"id": 4, "theme": "Les saisons spirituelles (suite)", "part_of": 1},
    ]


def test_chaines_suivent_part_of():
    assert S.chaines(secs()) == {1: [1, 2, 4], 3: [3]}


def test_registre_numerote_et_continue_au_day_suivant(tmp_path):
    p = tmp_path / "series.yaml"
    reg = S.mettre_a_jour(p, "day1", secs())
    cle, k, n = S.position(reg, "day1", 4)
    assert (k, n) == (3, 3)
    assert S.suivant(reg, cle, 1) == {"video": "day1", "section": 2}
    assert S.suivant(reg, cle, 3) is None
    reg = S.mettre_a_jour(p, "day2", [{"id": 1, "theme": "Les saisons spirituelles dans la vie du croyant", "part_of": None}])
    assert S.position(reg, "day2", 1) == (cle, 4, 4)            # même série, partie 4
    assert S.suivant(reg, cle, 3) == {"video": "day2", "section": 1}


def test_registre_garde_les_corrections(tmp_path):
    p = tmp_path / "series.yaml"
    reg = S.mettre_a_jour(p, "day1", secs())
    cle = S.position(reg, "day1", 1)[0]
    reg["series"][cle]["titre_court"] = "Saisons"
    S.sauver(p, reg)
    reg = S.mettre_a_jour(p, "day1", secs())                    # relance : rien n'est recalculé
    assert S.charger(p)["series"][cle]["titre_court"] == "Saisons"


def test_titre_court_et_ressemblance():
    assert S.titre_court_defaut("Les saisons spirituelles et leur importance") == "Les saisons spirituelles"
    assert S.ressemblance("La prière persévérante", "La puissance de la prière") < S.ressemblance(
        "Les saisons spirituelles", "Les saisons spirituelles dans la vie du croyant")


def test_references_prononcees():
    t = "Luke chapitre 4 du verset 18 au verset 19. Actez chapitre 3, le verset 19 et Luc Chapitre IV, du verset 18"
    assert references_citees(t) == ["Luc 4:18", "Actes 3:19"]
    assert theme_sans_partie("Les saisons (partie 2/6)") == "Les saisons"


def mots(texte, debut=0.0, pas=0.4):
    return [{"start": debut + i * pas, "end": debut + i * pas + 0.3, "mot": m} for i, m in enumerate(texte.split())]


def test_decouper_respecte_longueur_et_pauses():
    m = mots("Il y a des saisons spirituelles dans la Bible comme il y a des saisons naturelles dans la vie de tous les jours.")
    m += mots("Amen.", debut=30)
    cues = decouper(m, car_par_ligne=30, lignes_max=2, duree_max=6)
    assert all(len(l) <= 30 for _, _, t in cues for l in t.split("\n"))
    assert cues[-1][2] == "Amen."
    assert all(a < b for a, b, _ in cues)
    assert all(cues[i][1] <= cues[i + 1][0] for i in range(len(cues) - 1))


def test_couper_lignes_equilibre():
    assert couper_lignes("Dans la Bible, il y a des saisons spirituelles.", 30, 2) == "Dans la Bible, il y a\ndes saisons spirituelles."


def test_filtre_langue_garde_le_francais():
    m = mots("we say we are going to fast with joy") + mots("nous avons dit que nous allons jeûner avec joie", debut=5)
    assert etiqueter(m)[0] == "en" and etiqueter(m)[-1] == "fr"
    assert " ".join(w["mot"] for w in filtrer_mots(m, ["fr"])).startswith("nous avons dit")


def test_srt_aller_retour(tmp_path):
    cues = [(0.5, 2.25, "Bonjour"), (3661.0, 3662.5, "ligne 1\nligne 2")]
    ecrire_srt(cues, tmp_path / "a.srt")
    assert lire_srt(tmp_path / "a.srt") == cues


def test_inscrire_variables_dans_gabarit():
    html = """<html data-composition-variables='[{"id":"titre","type":"string","default":"x"},{"id":"n","type":"boolean","default":false}]'>"""
    out = inscrire_variables(html, {"titre": "L'appel", "n": True})
    decl = json.loads(out.split("data-composition-variables='")[1].split("'>")[0].replace("&apos;", "'"))
    assert decl[0]["default"] == "L'appel" and decl[1]["default"] is True


# --------------------------------------------------------------------------- découpe calée, horaires, chapitres
from montage.sous_titres import caler, phrases, mots_entre
from montage.textes import mmss, secondes, intervalle, lignes_chapitres


def test_phrases_et_calage():
    m = mots("Alléluia ! Amen.") + mots("Il y a des saisons spirituelles. Dieu agit en son temps.", debut=10) \
        + mots("Au tour de l'année 2019, nous avons bâti la maison.", debut=40)
    assert len(phrases(m)) == 5
    d, f = caler(m, 0, 42.0, coupe_debut=9.0)
    assert abs(d - (10 - 0.25)) < 1e-6                 # commence sur « Il y a… »
    assert f >= m[-1]["end"]                           # termine la phrase en cours (« …la maison. »)
    assert mots_entre(m, 10, 20)[0]["start"] == 0


def test_horaires_mmss():
    assert mmss(53.6) == "00:53.6" and mmss(612) == "10:12"
    assert secondes("01:33.4") == 93.4 and secondes("1:00:05") == 3605 and secondes("") is None
    assert intervalle("10:12 - 10:21.5") == (612.0, 621.5) and intervalle("") is None
    assert lignes_chapitres("02:15 A\n00:53.6 B\nsans horaire") == [(53.6, "B"), (135.0, "A")]


# --------------------------------------------------------------------------- mots repris du pipeline 1
from montage.sous_titres import mots_depuis_transcript, transcrire_mots


def transcript_avec_mots(word_timestamps=True):
    return {"meta": {"word_timestamps": word_timestamps},
            "units": [{"start": 0.0, "end": 4.0, "text": "C'est le jour.", "words": [
                          {"w": "C", "s": 0.1, "e": 0.3}, {"w": "'est", "s": 0.3, "e": 0.6},
                          {"w": "le", "s": 0.7, "e": 0.9}, {"w": "jour.", "s": 1.0, "e": 1.5}]},
                      {"start": 10.0, "end": 12.0, "text": "Amen.", "words": [{"w": "Amen.", "s": 10.2, "e": 11.0}]}]}


def test_mots_depuis_transcript_fenetre_et_format():
    m = mots_depuis_transcript(transcript_avec_mots(), 0.5, 9.0)
    assert m == [{"start": 0.7, "end": 0.9, "mot": "le"}, {"start": 1.0, "end": 1.5, "mot": "jour."}]


def test_mots_depuis_transcript_sans_heure_des_mots():
    assert mots_depuis_transcript(transcript_avec_mots(False), 0, 20) is None
    assert mots_depuis_transcript({"meta": {}, "units": []}, 0, 20) is None


def test_transcrire_mots_reprend_le_transcript_sans_whisper(tmp_path):
    t = tmp_path / "transcript.json"
    t.write_text(json.dumps(transcript_avec_mots()), encoding="utf-8")
    out = tmp_path / "mots.json"
    m = transcrire_mots(tmp_path / "absent.wav", 0.0, 12.0, out, marge=1.0, transcript=t)
    assert [w["mot"] for w in m] == ["C", "'est", "le", "jour.", "Amen."]
    d = json.loads(out.read_text(encoding="utf-8"))
    assert d["origine"] == "transcript" and d["debut"] == 0.0 and d["fin"] == 13.0
    assert transcrire_mots(tmp_path / "absent.wav", 0.0, 12.0, out, marge=1.0) == m      # cache relu


# --------------------------------------------------------------------------- volume et encodage
import pytest

from montage.assemblage import filtre_voix, options_encodage, volume_integre


def test_volume_integre_lit_le_resume_ebur128():
    sortie = "[Parsed_ebur128_0 @ 0x1] t: 3.0 ... I: -30.0 LUFS\nSummary:\n  Integrated loudness:\n    I:         -21.7 LUFS\n"
    assert volume_integre(sortie) == -21.7
    assert volume_integre("    I:         -70.0 LUFS") is None
    assert volume_integre("") is None


def test_filtre_voix_gain_fixe_et_limiteur_sans_remontee():
    f = filtre_voix(-22.0, -14, compresseur="")
    assert f.startswith("volume=8.00dB,") and "level=false" in f and "limit=0.7943" in f
    assert filtre_voix(-22.0, -14, compresseur="", correction=0.6).startswith("volume=8.60dB,")
    assert filtre_voix(None, -14, compresseur="").startswith("volume=0.00dB")
    assert filtre_voix(-80.0, -14, compresseur="").startswith("volume=30.00dB")          # gain borné
    assert filtre_voix(-30.0, -14).startswith("highpass=f=70,acompressor=")


def test_options_encodage():
    assert options_encodage("x264", 22, "faster", "film") == [
        "-c:v", "libx264", "-preset", "faster", "-crf", 22, "-tune", "film", "-pix_fmt", "yuv420p"]
    assert "h264_vaapi" in options_encodage("vaapi", 24, "")
    with pytest.raises(ValueError):
        options_encodage("nvenc", 20, "fast")


def test_marque_a_reprendre_retiree_apres_succes():
    from montage import textes
    c = {"a_reprendre": "redaction,structure"}
    textes.retirer(c, "structure")
    assert c["a_reprendre"] == "redaction"
    textes.retirer(c, "redaction")
    assert c["a_reprendre"] == ""


def test_coeur_description_coupe_les_ajouts_automatiques():
    from montage.apprentissage import coeur_description
    d = ("Ta vie te semble lourde ?\nÀ partir d'Actes 3:19.\n\nSérie « Saisons » · partie 4.\n\nChapitres :\n0:00 Intro\n"
         "Site de l'assemblée : x\n#Foi")
    assert coeur_description(d) == "Ta vie te semble lourde ?\nÀ partir d'Actes 3:19."


def test_apparier_par_id_puis_par_ressemblance():
    from montage.apprentissage import apparier, corpus_de
    props = [{"video": "d1", "chapitre": 1, "youtube_id": "AAA", "propose": {"youtube_titre": "Titre un", "youtube_description": "x", "titre": "", "miniature_texte": ""}},
             {"video": "d1", "chapitre": 2, "youtube_id": None, "propose": {"youtube_titre": "La chèvre qui voulait devenir lion", "youtube_description": "", "titre": "", "miniature_texte": "Chèvre"}}]
    pub = [{"id": "AAA", "titre": "Série part 1 : Titre un", "description": "x"},
           {"id": "BBB", "titre": "La chèvre qui voulait devenir lion : es-tu chrétien ?", "description": ""},
           {"id": "CCC", "titre": "Annonce du concert", "description": ""}]
    paires = apparier(pub, props)
    assert [(p["chapitre"], v["id"]) for p, v, _ in paires] == [(1, "AAA"), (2, "BBB")]
    c = corpus_de(paires)
    assert c[0]["titre_modifie"] and not c[0]["description_modifiee"]


def test_exemples_les_plus_proches_et_regles(tmp_path):
    from montage.apprentissage import bloc_exemples, exemples, texte_regles
    corpus = [{"publie": {"titre": "Jeûner 40 jours", "description": "Le jeûne et la prière"}, "miniature_texte": "40 jours"},
              {"publie": {"titre": "La chèvre et le lion", "description": "Une fable"}, "miniature_texte": ""}]
    ex = exemples("le jeûne de quarante jours et la prière", k=1, corpus=corpus)
    assert ex[0]["youtube_titre"] == "Jeûner 40 jours" and "40 jours" in bloc_exemples(ex)
    f = tmp_path / "regles.md"
    f.write_text("<!-- note -->\n# Règles\n\n- Tutoie.\n")
    assert texte_regles(f) == "- Tutoie."


def test_titre_avec_serie():
    from types import SimpleNamespace as N
    from montage.pipeline import titre_avec_serie
    inf = N(en_serie=True, serie={"titre_court": "Saisons spirituelles"}, partie=3)
    assert titre_avec_serie("Pourquoi jeûner ?", inf, "{serie} part {n} : ") == "Saisons spirituelles part 3 : Pourquoi jeûner ?"
    assert titre_avec_serie("Saisons spirituelles part 3 : X", inf, "{serie} part {n} : ") == "Saisons spirituelles part 3 : X"
    assert titre_avec_serie("X", inf, "") == "X"


def test_archive_liste_les_gros_fichiers_et_les_deplace(tmp_path, monkeypatch):
    import json as _json
    from montage import archive as A
    v = tmp_path / "outputs" / "vid"
    (v / "montage" / "01").mkdir(parents=True)
    (v / "montage" / "01" / "intro.mp4").write_bytes(b"x" * 10)
    (v / "montage" / "01_titre.mp4").write_bytes(b"y" * 20)
    (v / "montage" / "01_miniature.jpg").write_bytes(b"z")
    (v / "montage" / "textes.yaml").write_text("chapitres: {}\n")
    (v / "audio.wav").write_bytes(b"a" * 5)
    assert A.lourds(v) == ["montage/01_titre.mp4", "montage/01", "audio.wav"]
    dest = tmp_path / "SAVE" / "socialMediaContents"
    reg = {"dossier": str(dest), "etiquette": "SAVE"}
    monkeypatch.setattr(A, "monter", lambda reg=None: (True, "ok"))
    monkeypatch.setattr(A, "point_de_montage", lambda d: tmp_path)
    A.archiver(v, reg=reg)
    assert (dest / "vid" / "montage" / "01_titre.mp4").exists() and not (v / "montage" / "01_titre.mp4").exists()
    assert (v / "montage" / "01_miniature.jpg").exists() and (dest / "README.md").exists()
    assert len(_json.loads((v / "archive.json").read_text())["fichiers"]) == 3
    A.restaurer(v, reg=reg)
    assert (v / "montage" / "01" / "intro.mp4").exists() and not (v / "archive.json").exists()
