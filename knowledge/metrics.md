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
| `chin_above_bar_ratio` | `(y_barre - y_menton) / bras`. Le menton est estimé entre le nez et le cou (à préciser à l'étape 3). | le menton est au-dessus de la barre |
| `shoulder_below_elbow_ratio` | `(y_épaule - y_coude) / bras`. | l'épaule est plus basse que le coude |
| `upper_arm_below_horizontal_deg` | Angle du segment épaule-coude sous l'horizontale. | l'épaule est plus basse que le coude (0° = bras parallèle au sol) |
| `hip_below_bar_ratio` | `(y_hanche - y_barres) / bras`. La hanche sert d'approximation du bas de la ceinture. | la hanche est sous le haut des barres |
| `ear_shoulder_gap_ratio` | `(y_épaule - y_oreille) / bras`. Diminue quand les épaules montent vers les oreilles. | toujours positif en position normale |
