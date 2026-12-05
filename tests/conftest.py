import sys
from pathlib import Path

# Permet `import decoupage` et `import montage` quel que soit le dossier d'où pytest est lancé.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest


@pytest.fixture(autouse=True)
def limites_par_defaut(tmp_path_factory, monkeypatch):
    """Les tests utilisent les limites par défaut, pas data/limites.yaml (réglé par l'utilisateur dans l'interface)."""
    from agents import limites
    monkeypatch.setattr(limites, "FICHIER", tmp_path_factory.mktemp("limites") / "limites.yaml")
