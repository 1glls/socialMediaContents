"""Compteur unique des tokens (decoupage.consommation) : écriture, totaux, reprise de l'historique."""
import json

from decoupage import consommation as C
from decoupage import progression as P


def test_noter_et_resume(tmp_path, monkeypatch):
    monkeypatch.setenv("SMC_TOKENS", str(tmp_path / "tokens.jsonl"))
    monkeypatch.setitem(P._etat, "dossiers", [tmp_path / "ma-video" / "progression.jsonl"])
    monkeypatch.setitem(P._etat, "etape", "themes")
    monkeypatch.setenv("SMC_PROGRESSION", str(tmp_path / "prog.jsonl"))
    C.noter("local", "ministral-3:14b", 800, 100)                                   # tâche = étape en cours
    C.noter("claude", "sonnet", 6000, 900, tache="règles de style", video="")
    C.noter("local", "ministral-3:14b", None, None, tache="redacteur", detail="chapitre 2")   # Ollama muet : 0
    lignes = C.lire()
    assert [l["video"] for l in lignes] == ["ma-video", "", "ma-video"] and lignes[0]["tache"] == "themes"
    r = C.resume(lignes)
    assert (r["local"], r["claude"], r["appels"]) == (900, 6900, {"local": 2, "claude": 1})
    assert r["taches"][0] == {"tache": "Règles de style (apprentissage)", "local": 0, "claude": 6900}
    assert {"tache": "Découpage : thèmes et titres", "local": 900, "claude": 0} in r["taches"]
    assert r["videos"]["ma-video"] == {"local": 900}


def test_reprendre_historique_une_seule_fois(tmp_path, monkeypatch):
    monkeypatch.setenv("SMC_TOKENS", str(tmp_path / "tokens.jsonl"))
    v = tmp_path / "outputs" / "day2"
    (v / "montage").mkdir(parents=True)
    (v / "montage" / "agents_journal.json").write_text(json.dumps([
        {"role": "redacteur", "cle": "chapitre 1", "modele": "m", "tokens_entree": 100, "tokens_sortie": 20},
        {"role": "claude", "cle": "lot [1]", "modele": "sonnet", "tokens_entree": 5000, "tokens_sortie": 700},
        {"role": "claude", "cle": "miniature 3", "modele": "sonnet", "tokens_entree": 900, "tokens_sortie": 30},
        {"role": "redacteur", "cle": "chapitre 2", "modele": "m"}]))                 # sans tokens : ignoré
    (v / "sections.json").write_text(json.dumps({"params": {"llm_tokens": 4000, "llm_modele": "m"}}))
    assert C.reprendre(tmp_path / "outputs") == 4
    assert C.reprendre(tmp_path / "outputs") == 0
    r = C.resume(C.lire())
    assert (r["local"], r["claude"]) == (4120, 6630)
    assert {t["tache"] for t in r["taches"]} == {"Rédaction des textes", "Relecture des miniatures", "Découpage : thèmes et titres"}
