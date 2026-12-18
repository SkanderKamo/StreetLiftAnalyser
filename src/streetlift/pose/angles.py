"""Calcul des angles articulaires à partir des points 2D de la pose.

Conventions (voir `knowledge/metrics.md`) : coordonnées image avec `y` vers
le bas, angles en degrés, 180° = articulation tendue. Un point absent (NaN)
donne un angle NaN, sans erreur.
"""

from typing import Final

import numpy as np
import pandas as pd

SIDES: Final = ("left", "right")

# Angle en `vertex`, entre les segments vertex→a et vertex→c.
# - coude : épaule-coude-poignet, 180° = bras tendu ;
# - épaule : hanche-épaule-coude, 0° = bras le long du corps, 180° = bras
#   dans l'axe du tronc au-dessus de la tête (suspension à la barre) ;
# - hanche : épaule-hanche-genou, 180° = corps aligné.
JOINTS: Final[dict[str, tuple[str, str, str]]] = {
    "elbow": ("shoulder", "elbow", "wrist"),
    "shoulder": ("hip", "shoulder", "elbow"),
    "hip": ("shoulder", "hip", "knee"),
}


def joint_angle_deg(a: np.ndarray, vertex: np.ndarray, c: np.ndarray) -> np.ndarray:
    """Renvoie l'angle en `vertex` formé par les points `a` et `c`, en degrés.

    Les tableaux ont la forme `(n, 2)` (x, y) ou `(2,)`. Le résultat est dans
    [0, 180]. Un segment de longueur nulle ou un point NaN donne NaN.
    """
    u = np.asarray(a, dtype=float) - np.asarray(vertex, dtype=float)
    v = np.asarray(c, dtype=float) - np.asarray(vertex, dtype=float)
    dot = np.sum(u * v, axis=-1)
    norms = np.linalg.norm(u, axis=-1) * np.linalg.norm(v, axis=-1)
    with np.errstate(invalid="ignore", divide="ignore"):
        cosine = np.where(norms > 0, dot / norms, np.nan)
    return np.degrees(np.arccos(np.clip(cosine, -1.0, 1.0)))


def point_xy(keypoints: pd.DataFrame, point: str) -> np.ndarray:
    """Extrait les coordonnées `(n, 2)` d'un point du tableau des points.

    Le tableau a une colonne `{point}_x_px` et une colonne `{point}_y_px` par
    point. Un point absent du tableau donne une matrice de NaN.
    """
    columns = [f"{point}_x_px", f"{point}_y_px"]
    if not set(columns) <= set(keypoints.columns):
        return np.full((len(keypoints), 2), np.nan)
    return keypoints[columns].to_numpy(dtype=float)


def compute_joint_angles(keypoints: pd.DataFrame) -> pd.DataFrame:
    """Calcule les angles du coude, de l'épaule et de la hanche, des deux côtés.

    Renvoie un tableau avec une ligne par image : `frame`, `time_s` (si
    présents dans l'entrée), puis `{côté}_{articulation}_angle_deg`, par
    exemple `left_elbow_angle_deg`.
    """
    angles = keypoints[[c for c in ("frame", "time_s") if c in keypoints]].copy()
    for side in SIDES:
        for joint, (a, vertex, c) in JOINTS.items():
            angles[f"{side}_{joint}_angle_deg"] = joint_angle_deg(
                point_xy(keypoints, f"{side}_{a}"),
                point_xy(keypoints, f"{side}_{vertex}"),
                point_xy(keypoints, f"{side}_{c}"),
            )
    return angles.reset_index(drop=True)


def estimate_chin(keypoints: pd.DataFrame) -> pd.DataFrame:
    """Estime la position du menton au milieu du segment nez-cou.

    Les modèles de pose ne détectent pas le menton : on prend le milieu entre
    le nez et le cou, approximation documentée dans `knowledge/metrics.md`.
    Renvoie un tableau `chin_x_px`, `chin_y_px` aligné sur l'entrée.
    """
    chin = (point_xy(keypoints, "nose") + point_xy(keypoints, "neck")) / 2
    return pd.DataFrame(chin, columns=["chin_x_px", "chin_y_px"], index=keypoints.index)
