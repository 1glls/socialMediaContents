"""Pipeline 2 « montage » : chaque chapitre produit par le pipeline 1 devient une vidéo prête à publier.

opening animé (HyperFrames) → enseignement habillé (sous-titres, bandeau, filigrane) → ending (partager, s'abonner, à suivre).

| Étape du notebook montage_video.ipynb | Fonction (montage.pipeline) | Fichiers modifiables                          |
|---------------------------------------|-----------------------------|-----------------------------------------------|
| Configuration                          | montage.config.MontageConfig | data/montage_chaine.yaml (chaîne, chants...)  |
| Séries                                 | etape_series                | data/series.yaml                              |
| Textes                                 | etape_textes, relire        | outputs/<video>/montage/textes.yaml           |
| Médias                                 | etape_medias                | textes.yaml : plan_orateur, chant_*           |
| Aperçus                                | etape_apercus               | —                                             |
| Sous-titres                            | etape_sous_titres           | outputs/<video>/montage/NN/sous_titres.srt    |
| Opening et ending                      | etape_animation             | —                                             |
| Assemblage                             | etape_assemblage            | —                                             |
| Exports                                | etape_exports               | —                                             |
"""
