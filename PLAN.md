# Plan StreetLiftAnalyser

Une session Claude Code par étape. À la fin de chaque session :

1. Lancer `uv run pytest` et `uv run ruff check .` : tout doit passer.
2. Cocher l'étape terminée ici (`- [x]`) et noter la date.
3. Committer sur la branche de l'étape, puis ouvrir une pull request (ou
   fusionner dans `main` si tu travailles sans GitHub).

## Étapes

- [x] **1. Socle du dépôt** (2026-12-09)
  - Livrable : `pyproject.toml` (uv, Python 3.12), arborescence de `CLAUDE.md`,
    `README.md` de vision, `.gitignore` (vidéos, `data/raw/`), ruff, pytest,
    CI GitHub Actions avec un test factice.
  - Fini quand : `uv sync`, `uv run pytest` et la CI passent.

- [x] **2. Base documentaire** (2026-12-09)
  - Livrable : `knowledge/rules/*.yaml` (un fichier par critère : exercice,
    fédération, description, mesure, seuil, source, niveau) et
    `knowledge/sources.md`. Un chargeur Python valide ces fichiers.
  - Fini quand : au moins 6 critères (fin de traction, profondeur du dip,
    verrouillage, pour WSF et ISF) sont chargés et testés.

- [x] **3. Extraction de pose sur tes vidéos** (2026-12-18)
  - Livrable : `src/streetlift/pose/` qui lance Sports2D sur une vidéo et
    renvoie un tableau d'angles par image (coude, épaule, hanche, gauche et
    droite) ; 2 ou 3 vidéos de profil de toi (dip et traction) dans
    `data/samples/`.
  - Fini quand : une commande produit un CSV d'angles et une vidéo annotée
    pour chaque exemple.

- [x] **4. Répétitions et phases** (2026-12-19)
  - Livrable : `src/streetlift/reps/` qui lisse les courbes et découpe chaque
    répétition en phases (verrouillage haut, descente, bas, montée).
  - Fini quand : le nombre de répétitions détectées est exact sur tes vidéos
    et les tests sur des courbes synthétiques passent.

- [x] **5. Moteur de règles** (2026-12-19)
  - Livrable : `src/streetlift/rules/` qui juge chaque répétition valide ou
    non, avec la raison et la source du critère.
  - Fini quand : chaque critère de l'étape 2 a un test « valide » et un test
    « refusé ».

- [x] **6. Profils de référence des pros** (2026-12-25)
  - Livrable : angles extraits de 3 à 5 athlètes (voir `CLAUDE.md`) dans
    `data/reference/`, avec la source de chaque vidéo. Aucune vidéo dans Git.
  - Fini quand : chaque athlète a au moins un dip ou une traction découpé en
    phases.

- [ ] **7. Comparaison**
  - Livrable : `src/streetlift/compare/` qui compare tes courbes à celles des
    pros (amplitude, profondeur, durée des phases, symétrie), avec des courbes
    normalisées dans le temps.
  - Fini quand : un rapport liste les 3 plus grands écarts avec leur valeur.

- [ ] **8. Démo et présentation**
  - Livrable : appli Streamlit (envoi d'une vidéo, verdict par répétition,
    comparaison, sources), mise en ligne ; README avec GIF, résultats chiffrés
    et section « limites ».
  - Fini quand : quelqu'un d'extérieur peut tester la démo depuis le lien du
    README.

## Journal

| Date | Étape | Note |
| --- | --- | --- |
| 2026-12-09 | 1 | Socle : uv, Python 3.12, ruff, pytest, CI GitHub Actions, licence MIT. |
| 2026-12-09 | 2 | 9 critères YAML (6 ISF vérifiés sur la v6.1, 3 WSF à confirmer), chargeur pydantic, `sources.md`, `metrics.md`. Seuils provisoires souples, à calibrer à l'étape 5. |
| 2026-12-18 | 3 | `pose/` : Sports2D en extra optionnel, lecture TRC, angles recalculés (180° = tendu), menton estimé, commande `streetlift-pose`. Pratiquant choisi comme la piste la plus longue (le tri de Sports2D retenait une piste d'1 s). Deux dips du propriétaire : détecté sur 94 % et 70 % des images, 5 répétitions visibles sur chaque courbe du coude. Le bras caché est bruité : l'étape 4 devra choisir le côté visible. Vidéo de traction à ajouter avant l'étape 5. |
| 2026-12-19 | 4 | `reps/` : côté le moins bruité (gauche sur les deux vidéos), filtre médian puis Butterworth 3 Hz par morceau sans NaN, points bas de proéminence ≥ 60°, remontée exigée sans rechute de plus de 15°, phases à 10 % de l'amplitude, noms selon l'exercice. Commande `streetlift-reps`. Compte exact : 4 et 5 répétitions (mises en place à ~50° et sorties de barres écartées). Angles du coude des deux séries versionnés dans `tests/data/` pour un test de non-régression en CI. Traction testée seulement sur courbes synthétiques. |
| 2026-12-19 | 4 (suite) | Tractions : deux vidéos d'autres pratiquants, filmées de face, rangées dans `data/raw/` (source inconnue, donc ni angles versionnés ni usage comme référence à l'étape 6). Compte exact sans changer les réglages : 4 et 1. Deux bugs corrigés : réencodage des vidéos qui annoncent plus d'images qu'elles n'en ont (Sports2D plantait), et `time_s` arrondi au centième dans les CSV, qui faussait la fréquence estimée (dips : 30 images/s et non 33,3 ; tractions : 60 et non 50) et donc les durées de phase. Il manque encore une traction filmée de profil. |
| 2026-12-19 | 5 | `rules/` : 6 mesures image par image (côté le mieux vu, ratios divisés par la longueur médiane du bras), lissées comme le coude ; chaque critère jugé sur sa tenue (départ, coude plié, fin) avec la meilleure valeur tenue 0,1 s ; verdict valide, refusée ou indéterminée (point absent), avec raison, section du règlement, niveau et statut. Commande `streetlift-judge`, `verdicts.csv`. Un test « valide » et un « refusé » par critère, générés depuis les YAML. Points des deux dips versionnés dans `tests/data/` (accord du propriétaire) : 9 répétitions valides pour WSF et ISF, marge ISF faible sur dip_01 (0,06 bras). Épaules basses : oreille absente, point `head` instable (0,06 à 0,51 bras), critère passé en indicatif (`advisory`), seuil à 0. Reste à faire : calibrer le menton sur une traction de profil du propriétaire (les deux vidéos de face donnent un menton au niveau de la barre sur pullup_02, poignets décalés de 37 px). |
| 2026-12-25 | 6 | `compare/reference.py` et commande `streetlift-reference` : fenêtre de l'essai (avec `--offset-s` pour un extrait), piste de l'athlète choisie parmi les silhouettes d'au moins 60 % de la plus grande comme celle dont le coude bouge le plus (la plus longue est souvent un arbitre, le public du fond a des coudes bruités), trous de 0,35 s au plus comblés (à 60 images/s, la limite de 10 images de Sports2D coupait la répétition au point bas), découpe, jugement WSF/ISF et `source.yaml`. Catalogue : 5 dips retenus le 19/12, dont 3 sur les directs FNSL. Vidéos récupérées par le propriétaire en enregistrements d'écran, offset retrouvé sur l'horloge du lecteur et les changements de plan, fenêtres resserrées. Trois athlètes découpés en phases (Zlat 190 kg, Coll Fernandez 165 kg, Berthier 145 kg) ; Coll refusé par le moteur sur le verrouillage final (164,9° pour 165°) alors que validé par les arbitres, gardé dans `problems`. Heurteux écarté (départ filmé de face), Goutte-Toquet pas encore récupéré. Sports2D : 15 à 20 fois la durée de la vidéo sur le CPU du M3. Test sur les données versionnées. Toujours aucune traction de profil. |
