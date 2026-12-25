# StreetLiftAnalyser

[![CI](https://github.com/SkanderKamo/StreetLiftAnalyser/actions/workflows/ci.yml/badge.svg)](https://github.com/SkanderKamo/StreetLiftAnalyser/actions/workflows/ci.yml)

Analyse technique du **streetlifting** (dips et tractions lestés) à partir d'une
simple vidéo de profil.

## Vision

Un juge de compétition regarde trois choses : l'amplitude, le verrouillage et
la régularité. StreetLiftAnalyser veut donner ce regard à n'importe quel
pratiquant, avec son téléphone :

1. **Découper** la vidéo en répétitions et en phases (verrouillage, descente,
   bas, montée).
2. **Juger** chaque répétition selon les règlements WSF et ISF (menton
   au-dessus de la barre, profondeur du dip, coudes tendus), avec la raison
   d'un éventuel refus.
3. **Comparer** les courbes d'angles du pratiquant à celles d'athlètes de
   référence du classement Official Streetlifting.

Chaque retour cite sa source et son niveau de confiance : règlement, étude
scientifique ou avis de coach.

## Démo

À venir (étape 8).

## Résultats

À venir.

## Fonctionnement prévu

```
vidéo de profil
   └─ pose/     points du corps (Sports2D, RTMPose) → angles par image
      └─ reps/     lissage → répétitions → phases
         ├─ rules/    validité de chaque répétition (knowledge/rules/*.yaml)
         └─ compare/  écarts avec les athlètes de référence
```

L'avancement détaillé est dans [PLAN.md](PLAN.md).

## Installation

Le projet utilise [uv](https://docs.astral.sh/uv/) et Python 3.12.

```bash
uv sync                # analyse, tests
uv sync --extra pose   # + extraction de pose (Sports2D, RTMPose, OpenCV)
```

L'extraction de pose est une dépendance optionnelle, lourde : la CI et les
tests ne l'installent pas. Au premier lancement, rtmlib télécharge les poids
du modèle RTMPose.

## Commandes

```bash
uv run pytest                                  # tests
uv run ruff check . && uv run ruff format .    # lint et format
uv run streamlit run app/main.py               # démo (étape 8)
```

## Extraction de pose

```bash
uv run streetlift-pose data/samples/dip_01.mp4 data/samples/pullup_01.mp4
```

Pour chaque vidéo, la commande lance Sports2D sur toutes les personnes
visibles, retient comme pratiquant la piste présente sur le plus d'images
(en salle, les passants et les pistes coupées sont plus brèves), puis écrit
dans `outputs/<nom>/` :

| Fichier | Contenu |
| --- | --- |
| `keypoints.csv` | points 2D par image, en pixels (`right_elbow_x_px`…), menton estimé compris |
| `angles.csv` | coude, épaule et hanche, gauche et droite, en degrés (180° = tendu) |
| `annotated.mp4` | la vidéo avec les squelettes détectés (toutes les personnes), pour vérifier à l'œil |
| `sports2d/` | sorties brutes de Sports2D |

Une vidéo qui annonce plus d'images qu'elle n'en contient (fréquent avec les
`.mov` de téléphone et les captures d'écran) est d'abord réencodée en MP4
dans `outputs/<nom>/sports2d/video/`, sinon Sports2D plante à la fin.

`--reuse` recalcule les CSV à partir des sorties Sports2D existantes, sans
relancer la pose. Les angles sont recalculés à partir des points plutôt que
repris de Sports2D, pour suivre la convention du projet (180° = articulation
tendue) et rester testables sans vidéo. Définitions et approximations (menton,
tête) : [knowledge/metrics.md](knowledge/metrics.md).

Filmer de profil, caméra fixe à hauteur de poitrine, corps entier visible,
barre comprise.

## Répétitions et phases

```bash
uv run streetlift-reps outputs/dip_01/angles.csv --exercise dip
```

La commande choisit le coude le mieux vu (le bras caché derrière le corps est
bruité), lisse sa courbe, compte les répétitions et découpe chacune en phases
(dip : verrouillage, descente, bas, montée ; traction : suspension, montée,
haut, descente). Elle écrit à côté du fichier d'angles :

| Fichier | Contenu |
| --- | --- |
| `phases.csv` | une ligne par image : angle du coude lissé, numéro de répétition, phase |
| `reps.csv` | une ligne par répétition : instants clés, angles, amplitude, durée de chaque phase |

Les flexions de mise en place et une dernière descente sans remontée (sortie
des barres) ne sont pas comptées. Sur les deux séries de dips du
propriétaire, le compte est exact (4 et 5 répétitions), comme sur deux
vidéos de tractions (4 et 1). Méthode et réglages :
[knowledge/metrics.md](knowledge/metrics.md#répétitions-et-phases-étape-4).

## Validité des répétitions

```bash
uv run streetlift-judge outputs/dip_01 --exercise dip --federation ISF
```

La commande découpe la série, puis juge chaque répétition selon les critères
de [knowledge/rules/](knowledge/rules/) de la fédération choisie (WSF et ISF
par défaut) : profondeur, verrouillage, menton au-dessus de la barre… Chaque
critère est vérifié sur la bonne tenue (point bas, tenue de départ, tenue
finale), sur la meilleure valeur tenue au moins 0,1 s.

```
outputs/dip_01 — ISF : 4 répétition(s)
  1 : valide
  ...
```

Une répétition est `valide`, `refusée` (avec la raison, par exemple
« bas du dip : épaule sous le coude -0,04 bras, non conforme (seuil ≥ 0
bras) ») ou `indéterminée` si un point n'a pas été détecté. Chaque raison
cite la section du règlement, le niveau de la source et son état de
vérification. `verdicts.csv`, écrit dans le dossier, donne une ligne par
répétition, critère et tenue.

Sur les deux séries de dips du propriétaire, les 9 répétitions sont jugées
valides pour les deux fédérations, ce que confirme le visionnage. Le critère « épaules
basses » de l'ISF reste un simple avertissement : sans oreille détectée, sa
mesure est trop instable pour refuser une répétition. Calibrage détaillé :
[knowledge/metrics.md](knowledge/metrics.md#moteur-de-règles-étape-5).

## Données de référence

Les angles des athlètes de référence viennent d'essais de compétition filmés
de profil. Les rôles sont partagés ainsi :

1. **Recherche, par l'outil.** Les clips publics (chaînes des fédérations,
   des compétitions et des athlètes) sont cherchés et triés selon la vue.
   Chaque clip examiné est noté dans
   [data/reference/clips.yaml](data/reference/clips.yaml) : athlète,
   mouvement, charge, compétition, date, URL, moment de l'essai, vue et
   statut (`candidate`, `retained`, `rejected` avec la raison). Le fichier
   est validé par `streetlift.compare.clips`.
2. **Récupération, par le propriétaire.** Aucune vidéo n'est téléchargée par
   l'outil ni stockée dans le dépôt. Le propriétaire récupère lui-même chaque
   clip `retained` dans `data/raw/<id>.mp4` (dossier hors Git) : la vidéo
   entière, ou un extrait autour de l'essai pour une longue retransmission.
3. **Extraction.** La pose est extraite de ce fichier local ; on ne versionne
   que des tableaux de nombres, avec la source tirée de `clips.yaml`.

```bash
uv run streetlift-reference zlat_dip_2022_moscow_190     # vidéo entière
uv run streetlift-reference berthier_dip_2023_fnsl_145 \
    --video data/raw/berthier_dip_2023_fnsl_145.mov --offset-s 11957.6
```

`--offset-s` est l'instant de la vidéo source où commence l'extrait local ;
`--video` désigne un autre fichier que `data/raw/<id>.mp4` (un autre format,
ou un extrait qui contient les essais de deux athlètes). L'offset d'un
enregistrement d'écran se retrouve sur l'horloge du lecteur ou sur un
changement de plan, mesuré dans l'extrait et dans la vidéo source. La commande isole
l'athlète, coupe la fenêtre de l'essai, la découpe en phases et la juge,
puis écrit dans `data/reference/<id>/` :

| Fichier | Contenu |
| --- | --- |
| `keypoints.csv` | points utiles aux angles et aux critères, en pixels, temps remis à 0 au début de l'essai |
| `angles.csv`, `phases.csv`, `reps.csv`, `verdicts.csv` | comme `streetlift-pose`, `streetlift-reps` et `streetlift-judge` |
| `source.yaml` | le clip du catalogue (URL, compétition, date, charge, moment) et l'extraction : piste retenue, côté, images/s, verdicts, problèmes |

En compétition, arbitres, chargeurs et public restent dans l'image : la
piste la plus longue n'est pas forcément celle de l'athlète. Parmi les
personnes détectées sur au moins la moitié de l'essai et dont la silhouette
atteint 60 % de la plus grande, on prend celle dont le coude bouge le plus.
Le filtre de taille écarte le public du fond, dont les coudes, petits et
bruités, simulent de grandes amplitudes ; l'arbitre au premier plan, grand
mais immobile, perd sur l'amplitude. Les trous de détection de 0,35 s au
plus sont comblés par interpolation : à 60 images/s, la limite de Sports2D
(10 images) laissait au point bas des trous qui coupaient la répétition. Un essai de compétition est une seule répétition,
validée par les arbitres ; une autre détection ou un autre verdict est noté
dans `problems` et signale une erreur de piste, de fenêtre ou de pose à
vérifier sur la vidéo annotée (`outputs/reference/<id>/annotated.mp4`).

Recherche du 19 décembre 2026 : cinq dips de compétition filmés de profil
retenus, un par athlète. Trois viennent des retransmissions officielles de
la FNSL, dont la caméra des dips est placée de côté. Les tractions de
compétition trouvées sont toutes filmées de face ou de trois-quarts : la
caméra est placée face à la barre.

Extraction du 25 décembre 2026 : trois essais découpés en phases.

| Athlète | Essai | Coude haut → bas | Descente | Remontée | Moteur (WSF / ISF) |
| --- | --- | --- | --- | --- | --- |
| Mathew Zlat | 190 kg, Moscou 2022 | 170° → 76° | 0,90 s | 2,38 s | valide / valide |
| Pere Coll Fernandez | 165 kg, championnat d'Espagne 2023 | 171° → 73° | 0,90 s | 1,19 s | refusée / refusée |
| Tom Berthier | 145 kg, championnat FNSL 2023 | 179° → 74° | 0,65 s | 0,73 s | valide / valide |

- Coll Fernandez : essai validé par les arbitres, refusé par le moteur sur
  le seul verrouillage final, mesuré à 164,9° pour un seuil de 165°. Le
  coude plafonne entre 160 et 165° après la remontée, contre 170° au départ ;
  la caméra est un peu en hauteur et l'avant-bras est en partie masqué. Le
  désaccord est gardé dans `source.yaml` (`problems`) plutôt que d'ajuster
  le seuil sur un seul essai.
- Dylan Baki Heurteux (180 kg) : écarté après extraction. La réalisation
  passe sur la caméra de profil pendant la descente : l'appui du départ
  n'est filmé que de face et la répétition ne peut pas être découpée.
- Théo Goutte-Toquet (183 kg) : pas encore extrait, l'extrait récupéré ne
  contenait que l'essai de Heurteux.

`tests/test_reference_data.py` vérifie sur ces données que chaque dossier
correspond à un clip retenu du catalogue, contient une seule répétition avec
ses quatre phases, qu'au moins trois athlètes sont couverts et qu'aucune
vidéo n'est présente.

## Structure

```
knowledge/        base théorique sourcée (règles YAML, sources)
data/reference/   angles extraits des athlètes de référence
src/streetlift/   pose, reps, rules, compare
app/              démo Streamlit
tests/            tests sur des séries d'angles synthétiques
  data/           angles et points réels de deux séries du propriétaire (sans vidéo)
```

## Données et sources

- Aucune vidéo d'athlète n'est stockée dans le dépôt : seuls les angles
  extraits sont conservés, avec la source (URL, compétition, date).
- Toute affirmation technique renvoie à [knowledge/sources.md](knowledge/sources.md).
- Chaque critère de règlement est un fichier YAML de
  [knowledge/rules/](knowledge/rules/) : exercice, fédération, phase, mesure,
  seuil, section du règlement citée, niveau de confiance et état de
  vérification. Les mesures sont définies dans
  [knowledge/metrics.md](knowledge/metrics.md).
- Les seuils distinguent l'exigence du règlement (`rule`) de la tolérance
  choisie par le projet (`project`), plus souple, pour absorber l'erreur de la
  pose et accompagner des pratiquants débutants.
- Critères ISF vérifiés sur le règlement officiel v6.1 ; critères WSF tirés
  d'un résumé de seconde main, en attente de confirmation.

## Limites connues

- Une seule caméra de profil mesure mal la rotation et la symétrie
  gauche-droite.
- Le lest (ceinture, chaîne) peut gêner la détection des hanches.
- Les différences de morphologie faussent la comparaison d'angles bruts : on
  compare des profils de courbe normalisés.
- L'angle du coude mesuré en 2D peut perdre quelques degrés quand la caméra
  n'est pas tout à fait de profil : un verrouillage à la limite du seuil
  peut être refusé à tort (essai de Coll Fernandez).
- Les retransmissions changent de caméra : un essai n'est exploitable que si
  l'appui du départ, la descente et la remontée sont filmés de profil.

## Licence

MIT, voir [LICENSE](LICENSE).
