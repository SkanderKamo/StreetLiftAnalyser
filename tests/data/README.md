# Données de test réelles

Angles du coude (gauche et droit, bruts, sans lissage) extraits par
`streetlift-pose` de deux vidéos de dips du propriétaire du projet, filmées
de profil en salle. Aucune vidéo n'est versionnée : seules ces colonnes sont
gardées.

| Fichier | Vidéo source | Répétitions (comptées à l'œil) |
| --- | --- | --- |
| `dip_01_elbow_angles.csv` | `data/samples/dip_01.mp4` | 4 |
| `dip_02_elbow_angles.csv` | `data/samples/dip_02.mp4` | 5 |

Pièges présents dans ces séries : flexions de mise en place sur les barres
(environ 50° d'amplitude), bras droit caché et bruité, descente finale suivie
d'une sortie des barres, pic aberrant et trou de détection en fin de
`dip_02`.

`tests/test_reps_samples.py` vérifie que `streetlift.reps` retrouve le bon
nombre de répétitions.
