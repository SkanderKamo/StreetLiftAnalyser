# Mesures utilisées par les critères

Les critères de `rules/` comparent une mesure à un seuil. Ce fichier définit
chaque mesure à partir des points de la pose, vus de profil. Le calcul est
dans `src/streetlift/rules/metrics.py` ; les définitions servent de contrat.

Conventions :

- coordonnées image, `y` vers le bas ;
- angles en degrés, 180° = articulation tendue ;
- les distances sont divisées par la longueur du bras (épaule-coude), d'où
  le suffixe `_ratio` : la mesure ne dépend ni de la distance à la caméra ni
  de la taille du pratiquant. On prend la médiane de cette longueur sur la
  série : le bras ne change pas de longueur, et une image où il paraît
  raccourci ne doit pas gonfler les ratios ;
- toutes les mesures sont prises du côté le mieux vu par la caméra, celui
  choisi pour découper les répétitions ;
- la barre (traction) ou le haut des barres (dip) est estimé par la hauteur
  des poignets, faute de détection de l'agrès.

| Mesure | Définition | Positif quand |
| --- | --- | --- |
| `elbow_angle_deg` | Angle épaule-coude-poignet. | (toujours positif ; 180° = coude tendu) |
| `chin_above_bar_ratio` | `(y_barre - y_menton) / bras`. Le menton est estimé au milieu du segment nez-cou (voir plus bas). | le menton est au-dessus de la barre |
| `shoulder_below_elbow_ratio` | `(y_épaule - y_coude) / bras`. | l'épaule est plus basse que le coude |
| `upper_arm_below_horizontal_deg` | Angle du segment épaule-coude sous l'horizontale. | l'épaule est plus basse que le coude (0° = bras parallèle au sol) |
| `hip_below_bar_ratio` | `(y_hanche - y_barres) / bras`. La hanche sert d'approximation du bas de la ceinture. | la hanche est sous le haut des barres |
| `head_shoulder_gap_ratio` | `(y_épaule - y_tête) / bras`, avec le point `head` (sommet du crâne estimé) faute d'oreille. Diminue quand les épaules montent vers la tête. | toujours positif en position normale |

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
- **Oreille** : absente des sorties de Sports2D avec ce modèle. La mesure
  des épaules basses utilise le point `head` (sommet du crâne estimé), trop
  instable pour refuser une répétition : voir l'étape 5.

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

## Moteur de règles (étape 5)

`src/streetlift/rules/` juge chaque répétition comptée par `reps/`, selon le
règlement d'une fédération.

| Moment d'un critère | Tenue jugée, dip | Tenue jugée, traction |
| --- | --- | --- |
| `start` | tenue de départ | suspension de départ |
| `top` | tenues de départ et de fin | coude plié (haut) |
| `bottom` | coude plié (bas) | suspensions de départ et de fin |
| `end` | tenue finale | suspension finale |

Un critère est jugé séparément sur chaque tenue concernée : le verrouillage
du dip doit être atteint au départ et à la fin.

Méthode, et réglages choisis par le projet :

- chaque mesure est lissée comme le coude (médian 0,2 s puis passe-bas
  3 Hz) ;
- sur une tenue, on retient la meilleure valeur tenue au moins 0,1 s : le
  critère est rempli s'il est atteint pendant la tenue, mais pas sur une
  image isolée ;
- verdict `refused` si un critère compté échoue, `undetermined` si une
  mesure est impossible (point absent sur toute la tenue), `valid` sinon ;
- un critère `advisory: true` donne un avertissement sans toucher au
  verdict.

Calibrage sur les deux dips du propriétaire (`tests/data/`) :

| Critère | dip_01 (4 rép.) | dip_02 (5 rép.) | Seuil |
| --- | --- | --- | --- |
| `isf_dip_depth`, épaule sous le coude | 0,06 à 0,11 bras | 0,27 à 0,42 bras | ≥ 0 |
| `wsf_dip_depth`, bras sous l'horizontale | 3,3 à 5,5° | 13,2 à 20,0° | ≥ -5° |
| `isf_dip_hip_depth`, hanche sous les barres | 1,13 à 1,24 bras | 1,16 à 1,32 bras | ≥ -0,05 |
| verrouillage du coude (ISF, WSF) | 171,4 à 175,8° | 169,4 à 178,0° | ≥ 165° |
| `isf_dip_shoulder_depression`, écart tête-épaule | 0,25 à 0,51 bras | 0,06 à 0,49 bras | ≥ 0 (indicatif) |

Les 9 répétitions sont jugées valides pour les deux fédérations, comme le
propriétaire l'a confirmé à l'œil. La première
série descend juste assez pour l'ISF : sa marge (0,06 bras, environ 2 cm)
est du même ordre que l'erreur de la pose.

L'écart tête-épaule varie de 0,06 à 0,51 bras d'une tenue à l'autre, sans
que les épaules du pratiquant changent autant : le point `head` est trop
instable. Avec le seuil
provisoire de 0,25, 7 contrôles sur 18 (deux tenues par répétition)
auraient donné un avertissement à tort. Le
critère est donc indicatif, avec un seuil à 0 qui ne signale qu'un
haussement grossier.

Le menton n'est pas encore calibré : les deux vidéos de tractions
disponibles sont filmées de face, d'autres pratiquants. Sur `pullup_02`,
les poignets y sont décalés de 37 px (inclinaison de la caméra) : avec le
poignet droit, le menton est mesuré au niveau de la barre (0,00 bras) ;
avec le gauche, 0,38 bras au-dessus. Il faut une traction filmée de profil
pour fixer ce seuil.
