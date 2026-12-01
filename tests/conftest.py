import sys
from pathlib import Path

# Permet `import decoupage` et `import montage` quel que soit le dossier d'où pytest est lancé.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
