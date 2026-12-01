"""Pipeline de découpage thématique : transcription, sections, thèmes (LLM), découpe vidéo.

Chaque étape du notebook `decoupage_thematique.ipynb` appelle une fonction de ce paquet :

| Étape                  | Module                      | Fonction                |
|------------------------|-----------------------------|-------------------------|
| Configuration          | decoupage.config            | Config                  |
| Environnement          | decoupage.environment       | setup_environment       |
| Source (fichier / URL) | decoupage.source            | resolve_sources         |
| Transcription          | decoupage.transcription     | transcribe              |
| Sections et thèmes     | decoupage.themes            | build_sections          |
| Texte complet          | decoupage.exports           | export_full_text        |
| Découpe vidéo          | decoupage.video             | cut_video               |
| Résultats              | decoupage.exports           | show_results            |

Les modules `config`, `utils`, `environment`, `project` et `download` n'importent que la bibliothèque
standard : `setup_environment` peut donc installer les paquets manquants (numpy, faster-whisper...) avant
que les autres modules ne soient importés.
"""
