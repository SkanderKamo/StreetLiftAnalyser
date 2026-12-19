# Données de test réelles

Données extraites par `streetlift-pose` de deux vidéos de dips du
propriétaire du projet, filmées de profil en salle, avec son accord. Aucune
vidéo n'est versionnée : seules ces colonnes sont gardées.

- `*_elbow_angles.csv` : angles du coude, gauche et droit, bruts ;
- `*_keypoints.csv` : points bruts, en pixels, utiles aux critères de
  règlement : épaule, coude, poignet et hanche des deux côtés, sommet de la
  tête (`head`), nez et cou.

| Vidéo source | Répétitions (à l'œil) | Verdict du moteur (étape 5) |
| --- | --- | --- |
| `data/samples/dip_01.mp4` | 4 | toutes valides |
| `data/samples/dip_02.mp4` | 5 | toutes valides |

Pièges présents dans ces séries : flexions de mise en place sur les barres
(environ 50° d'amplitude), bras droit caché et bruité, descente finale suivie
d'une sortie des barres, pic aberrant et trou de détection en fin de
`dip_02`.

`tests/test_reps_samples.py` vérifie que `streetlift.reps` retrouve le bon
nombre de répétitions, `tests/test_rules_samples.py` que `streetlift.rules`
les juge toutes valides (verdict figé, à confirmer à l'œil), et qu'un seuil de profondeur plus strict sépare
les deux séries (dip_01 descend moins bas).
