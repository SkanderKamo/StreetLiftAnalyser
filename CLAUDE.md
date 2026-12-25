# StreetLiftAnalyser

Application d'analyse technique du streetlifting (dips et tractions lestés).
Elle prend une vidéo de profil, découpe les répétitions, vérifie les critères
des règlements de compétition et compare les angles du pratiquant à ceux
d'athlètes de référence. Projet personnel destiné à un CV : la qualité du code,
des tests et de la documentation compte autant que les fonctionnalités.

Langue : le propriétaire du projet écrit en français. Réponses, README,
docstrings et messages de commit en français. Noms de variables, fonctions
et fichiers en anglais.

## Avancement

Le plan est dans `PLAN.md`. Au début de chaque session, lis-le et reprends à
la première étape non cochée. Ne fais qu'une étape par session, sauf demande
contraire.

## Stack

- Python 3.12, environnement géré avec `uv` (`uv sync`, `uv run ...`).
- Extraction de pose : Sports2D (RTMPose via rtmlib, licence BSD-3).
  MediaPipe Pose Landmarker seulement comme alternative légère.
- Calcul : pandas, NumPy, SciPy (lissage, détection des phases).
- Démo : Streamlit (`app/`). Pas de FastAPI ni de front React avant la phase 2.
- Qualité : pytest, ruff (lint + format), GitHub Actions.
- Optionnel, plus tard : Claude API pour rédiger le retour en langage naturel,
  en citant uniquement la base `knowledge/`.

## Commandes

- Installer : `uv sync` (ajouter `--extra pose` pour Sports2D)
- Extraction de pose : `uv run streetlift-pose data/samples/<vidéo>.mp4`
- Répétitions et phases : `uv run streetlift-reps outputs/<vidéo>/angles.csv --exercise dip`
- Validité des répétitions : `uv run streetlift-judge outputs/<vidéo> --exercise dip`
- Profils de référence : `uv run streetlift-reference <id du clip> [--offset-s N]`
- Tests : `uv run pytest`
- Lint et format : `uv run ruff check . && uv run ruff format .`
- Démo : `uv run streamlit run app/main.py`

Lance les tests et ruff avant de proposer un commit.

## Structure

```
README.md            vision, démo, résultats chiffrés, limites
CLAUDE.md            ce fichier
PLAN.md              étapes et avancement
pyproject.toml
knowledge/           base théorique sourcée
  rules/             un YAML par critère de règlement
  sources.md         liste des sources avec niveau de confiance
data/
  reference/         angles extraits des athlètes de référence (CSV/Parquet)
  samples/           courtes vidéos du propriétaire pour les tests (hors Git si lourdes)
src/streetlift/
  pose/              extraction des points et des angles
  reps/              découpage des répétitions et des phases
  rules/             moteur de règles (validité d'une répétition)
  compare/           comparaison aux athlètes de référence
app/                 démo Streamlit
tests/
notebooks/           exploration uniquement, pas de logique métier
.github/workflows/   CI
```

## Conventions de code

- Type hints partout, docstrings courtes en français.
- Fonctions pures dans `src/` ; les entrées/sorties de fichiers restent aux bords.
- Pas de logique métier dans `app/` ni dans `notebooks/`.
- Unités explicites dans les noms : `elbow_angle_deg`, `duration_s`, `load_kg`.
- Angles en degrés ; 180° = articulation tendue.
- Chaque nouvelle fonction de `src/` a au moins un test. Les tests utilisent
  des séries d'angles synthétiques, pas de vidéo.
- Une branche et une pull request par étape du plan.

## Règles sur les données (obligatoires)

- Ne jamais ajouter au dépôt de vidéo d'athlète, ni de lien de téléchargement
  automatique. On ne garde que les angles extraits, avec la source (URL,
  compétition, date) dans les métadonnées.
- Les vidéos téléchargées pour l'analyse restent dans un dossier listé dans
  `.gitignore`.
- Ne pas récupérer automatiquement les classements Official Streetlifting sans
  avoir vérifié leurs conditions d'utilisation : saisir les données à la main
  si besoin.

## Règle sur la théorie

Toute affirmation technique (seuil, conseil, critère) doit citer sa source dans
`knowledge/`. Trois niveaux de confiance :

1. `regle` : règlements de compétition.
2. `etude` : études revues par des pairs.
3. `coach` : guides et contenus de coachs, à présenter comme des avis.

L'appli affiche toujours la source et le niveau d'un retour donné à l'utilisateur.

## Critères de règlement de départ

| Critère | WSF | ISF |
| --- | --- | --- |
| Fin de traction | Menton au-dessus et en avant de la barre | Point le plus bas du menton au-dessus de la barre |
| Profondeur du dip | Bras parallèle aux barres ou plus bas | Épaule arrière visiblement sous le haut du coude (v6.1) |
| Verrouillage | Coudes tendus au départ | Épaules basses et coudes tendus au départ et à l'arrivée |

Source : https://www.sportscategory.info/en/articles/streetlifting
À confirmer dans les règlements complets : Final Rep VI27.1
(https://final-rep.com/rulebook) et règles ISF (https://streetlifting.ru/en/?p=16).

## Sources de référence

- Classement : Official Streetlifting, https://rankings.officialstreetlifting.com
  (format All4, score RIS). Formule RIS : https://www.huggingface.co/spaces/riiswa/ris_2025
- McKenzie et al. 2022, dips barres, banc et anneaux : https://pmc.ncbi.nlm.nih.gov/articles/PMC9603242/
- McKenzie et al. 2022, fatigue et dip : https://pubmed.ncbi.nlm.nih.gov/36361276/
- Dickie et al. 2017, EMG des variantes de traction :
  https://winchester.elsevierpure.com/en/publications/electromyographic-analysis-of-muscle-activation-during-pull-up-va-3
- Sports2D : https://github.com/davidpagnon/Sports2D
- Pose2Sim (précision sans marqueurs) : https://www.ncbi.nlm.nih.gov/pmc/articles/PMC8512754/

## Athlètes de référence (classement OSL, décembre 2026)

| Athlète | Pays | Catégorie | Traction (kg) | Dip (kg) |
| --- | --- | --- | --- | --- |
| Mathew Zlat | Russie | -101 kg | 120 | 190 |
| Pere Coll Fernandez | Espagne | -87 kg | 116,25 | 182,5 |
| Domenico Nicolosi | Italie | -87 kg | 120,5 | 157,5 |
| Daniel Cassieri | Argentine | -101 kg | 110 | 165 |
| Dylan Baki Heurteux | France | -94 kg | 107,5 | 180 |
| Théo Goutte-Toquet | France | -94 kg | 97,5 | 190,25 |
| Tom Berthier | France | +87 kg | 100 | 175 |
| Elder Paredes | Mexique | -73 kg | 95 | 162,5 |

On ne retient un athlète que si on trouve une vidéo de profil exploitable d'un
essai en compétition. Commencer par 3 à 5 athlètes.

## Limites connues

- Une seule caméra de profil mesure mal la rotation et la symétrie gauche-droite.
- Le lest (ceinture, chaîne) peut gêner la détection des hanches.
- Les différences de morphologie faussent les comparaisons d'angles bruts :
  comparer des profils de courbe normalisés, pas seulement des valeurs.
