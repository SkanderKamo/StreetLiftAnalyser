# Mesures utilisées par les critères

Les critères de `rules/` comparent une mesure à un seuil. Ce fichier définit
chaque mesure à partir des points de la pose, vus de profil. Le calcul sera
écrit aux étapes 3 et 5 ; les définitions servent de contrat.

Conventions :

- coordonnées image, `y` vers le bas ;
- angles en degrés, 180° = articulation tendue ;
- les distances sont divisées par la longueur du bras (épaule-coude) dans la
  même image, d'où le suffixe `_ratio` : la mesure ne dépend ni de la
  distance à la caméra ni de la taille du pratiquant ;
- la barre (traction) ou le haut des barres (dip) est estimé par la hauteur
  des poignets, faute de détection de l'agrès.

| Mesure | Définition | Positif quand |
| --- | --- | --- |
| `elbow_angle_deg` | Angle épaule-coude-poignet. | (toujours positif ; 180° = coude tendu) |
| `chin_above_bar_ratio` | `(y_barre - y_menton) / bras`. Le menton est estimé au milieu du segment nez-cou (voir plus bas). | le menton est au-dessus de la barre |
| `shoulder_below_elbow_ratio` | `(y_épaule - y_coude) / bras`. | l'épaule est plus basse que le coude |
| `upper_arm_below_horizontal_deg` | Angle du segment épaule-coude sous l'horizontale. | l'épaule est plus basse que le coude (0° = bras parallèle au sol) |
| `hip_below_bar_ratio` | `(y_hanche - y_barres) / bras`. La hanche sert d'approximation du bas de la ceinture. | la hanche est sous le haut des barres |
| `ear_shoulder_gap_ratio` | `(y_épaule - y_oreille) / bras`. Diminue quand les épaules montent vers les oreilles. | toujours positif en position normale |

## Points et angles disponibles (étape 3)

`src/streetlift/pose/` produit, pour chaque image, les points du modèle
`body_with_feet` de Sports2D (HALPE 26, sans les yeux ni les oreilles) et les
angles suivants, des deux côtés :

| Angle | Points | 180° quand |
| --- | --- | --- |
| `{côté}_elbow_angle_deg` | épaule-coude-poignet | bras tendu |
| `{côté}_shoulder_angle_deg` | hanche-épaule-coude | bras dans l'axe du tronc, au-dessus de la tête (0° = bras le long du corps) |
| `{côté}_hip_angle_deg` | épaule-hanche-genou | corps aligné |

Approximations à garder en tête :

- **Menton** : aucun modèle de pose courant ne le détecte. On le place au
  milieu du segment nez-cou (`chin_x_px`, `chin_y_px`). C'est un choix du
  projet, non validé : l'écart avec le vrai menton dépend de l'inclinaison de
  la tête. À mesurer sur vidéo à l'étape 5 avant de fixer le seuil.
- **Oreille** : absente des sorties de Sports2D avec ce modèle. Pour
  `ear_shoulder_gap_ratio`, l'étape 5 devra soit utiliser le point `head`
  (sommet du crâne estimé), soit activer un modèle qui garde les oreilles.

## Répétitions et phases (étape 4)

`src/streetlift/reps/` découpe une série à partir du seul angle du coude, côté
le mieux vu par la caméra (le moins bruité). Dip et traction ont la même
forme au coude : tendu, flexion, plié, extension.

| Phase du coude | Dip | Traction |
| --- | --- | --- |
| tendu (`extended`) | `lockout` | `hang` |
| flexion (`flexing`) | `descent` | `ascent` |
| plié (`flexed`) | `bottom` | `top` |
| extension (`extending`) | `ascent` | `descent` |

Repères d'une répétition (`Rep`, indices d'image) et lien avec les moments
des critères (`phases` des fichiers `rules/`) :

| Moment d'un critère | Images de la répétition |
| --- | --- |
| `start` | tenue de départ, de `start` à `flexing_start - 1` |
| `bottom` (dip) / `top` (traction) | coude plié, de `flexed_start` à `flexed_end` ; `lowest` = angle minimal |
| `end` | tenue finale, de `extended_again` à `end` |

Le dip a aussi un moment `top` dans `rules/` (verrouillage) : ce sont les
tenues coude tendu, `start` et `end`.

Méthode, et réglages choisis par le projet (pas une exigence de règlement) :

- **Lissage** : filtre médian sur 0,2 s contre les pics isolés, puis
  passe-bas de Butterworth à 3 Hz appliqué en aller-retour (sans décalage
  dans le temps). Les trous de détection ne sont pas comblés.
- **Comptage** : un point bas compte s'il est au moins 60° sous les sommets
  qui l'entourent, puis si le coude remonte à 15 % de l'amplitude du sommet
  de départ sans se replier de plus de 15° en chemin. Une répétition ne
  traverse jamais un trou de détection.
- **Phases** : le « sommet » et le « bas » couvrent les images à moins de
  10 % de l'amplitude de l'angle maximal ou minimal ; la flexion et
  l'extension sont entre les deux.

Calibrage sur les deux dips du propriétaire (`tests/data/`) : les vraies
répétitions font 90 à 105° d'amplitude, les flexions de mise en place 45 à
50°. Pendant la remontée, le coude ne se replie pas (moins de 1°) sur une
vraie répétition, mais de 31 à 40° quand le pratiquant descend puis quitte
les barres. Une répétition comptée n'est pas forcément valide : le jugement
est fait par `rules/` (étape 5).

Vérification sur deux vidéos de tractions d'autres pratiquants, filmées de
face (angles non versionnés, faute de source publiable) : 4 et 1 tractions
attendues, 4 et 1 détectées, avec les mêmes réglages. L'amplitude au coude y
est de 140 à 160° : le seuil de 60° laisse une large marge.
