"""Mesures des critères de règlement, calculées image par image sur la pose.

Chaque fonction applique une définition de `knowledge/metrics.md` aux points
d'un seul côté du corps, celui que la caméra voit le mieux. Conventions :
coordonnées image avec `y` vers le bas, angles en degrés (180° = tendu),
distances divisées par la longueur du bras (épaule-coude), d'où le suffixe
`_ratio`. Un point absent donne NaN, sans erreur.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Final

import numpy as np
import pandas as pd

from streetlift.pose.angles import estimate_chin, joint_angle_deg, point_xy

MetricFunction = Callable[[pd.DataFrame, str], np.ndarray]


def upper_arm_length_px(keypoints: pd.DataFrame, side: str) -> float:
    """Longueur du bras (épaule-coude) sur la série : médiane, en pixels.

    Le bras ne change pas de longueur ; vu de profil, sa longueur apparente
    varie surtout avec l'erreur de détection. La médiane sur la série évite
    qu'une image où le bras paraît raccourci gonfle tous ses ratios. Renvoie
    NaN si le bras n'est jamais détecté.
    """
    shoulder = point_xy(keypoints, f"{side}_shoulder")
    elbow = point_xy(keypoints, f"{side}_elbow")
    length = np.linalg.norm(shoulder - elbow, axis=-1)
    length = length[np.isfinite(length) & (length > 0)]
    return float(np.median(length)) if length.size else np.nan


def _y(keypoints: pd.DataFrame, point: str) -> np.ndarray:
    return point_xy(keypoints, point)[:, 1]


def _bar_y(keypoints: pd.DataFrame, side: str) -> np.ndarray:
    """Hauteur estimée de la barre (traction) ou du haut des barres (dip).

    L'agrès n'est pas détecté : on prend le poignet, posé dessus.
    """
    return _y(keypoints, f"{side}_wrist")


def elbow_angle_deg(keypoints: pd.DataFrame, side: str) -> np.ndarray:
    """Angle épaule-coude-poignet ; 180° = bras tendu."""
    return joint_angle_deg(
        point_xy(keypoints, f"{side}_shoulder"),
        point_xy(keypoints, f"{side}_elbow"),
        point_xy(keypoints, f"{side}_wrist"),
    )


def chin_above_bar_ratio(keypoints: pd.DataFrame, side: str) -> np.ndarray:
    """Hauteur du menton estimé au-dessus de la barre ; positif = au-dessus."""
    chin_y = estimate_chin(keypoints)["chin_y_px"].to_numpy(dtype=float)
    return (_bar_y(keypoints, side) - chin_y) / upper_arm_length_px(keypoints, side)


def shoulder_below_elbow_ratio(keypoints: pd.DataFrame, side: str) -> np.ndarray:
    """Hauteur de l'épaule sous le coude ; positif = épaule plus basse."""
    return (
        _y(keypoints, f"{side}_shoulder") - _y(keypoints, f"{side}_elbow")
    ) / upper_arm_length_px(keypoints, side)


def upper_arm_below_horizontal_deg(keypoints: pd.DataFrame, side: str) -> np.ndarray:
    """Inclinaison du bras sous l'horizontale ; 0° = parallèle au sol.

    Positif quand l'épaule est plus basse que le coude. Le sens du bras
    (vers l'avant ou l'arrière) est ignoré : seule compte la pente.
    """
    shoulder = point_xy(keypoints, f"{side}_shoulder")
    elbow = point_xy(keypoints, f"{side}_elbow")
    dx = np.abs(shoulder[:, 0] - elbow[:, 0])
    dy = shoulder[:, 1] - elbow[:, 1]
    angle = np.degrees(np.arctan2(dy, dx))
    return np.where((dx == 0) & (dy == 0), np.nan, angle)


def hip_below_bar_ratio(keypoints: pd.DataFrame, side: str) -> np.ndarray:
    """Hauteur de la hanche sous le haut des barres ; positif = sous les barres."""
    return (
        _y(keypoints, f"{side}_hip") - _bar_y(keypoints, side)
    ) / upper_arm_length_px(keypoints, side)


def head_shoulder_gap_ratio(keypoints: pd.DataFrame, side: str) -> np.ndarray:
    """Écart vertical entre le sommet de la tête estimé et l'épaule.

    Diminue quand les épaules montent vers la tête (haussement). Le point
    `head` de Sports2D remplace l'oreille, absente du modèle utilisé.
    """
    return (
        _y(keypoints, f"{side}_shoulder") - _y(keypoints, "head")
    ) / upper_arm_length_px(keypoints, side)


@dataclass(frozen=True)
class Metric:
    """Mesure utilisable par un critère : nom (celui des YAML), libellé, calcul."""

    name: str
    label: str
    compute: MetricFunction


METRICS: Final[dict[str, Metric]] = {
    metric.name: metric
    for metric in (
        Metric("elbow_angle_deg", "angle du coude", elbow_angle_deg),
        Metric(
            "chin_above_bar_ratio", "menton au-dessus de la barre", chin_above_bar_ratio
        ),
        Metric(
            "shoulder_below_elbow_ratio",
            "épaule sous le coude",
            shoulder_below_elbow_ratio,
        ),
        Metric(
            "upper_arm_below_horizontal_deg",
            "bras sous l'horizontale",
            upper_arm_below_horizontal_deg,
        ),
        Metric("hip_below_bar_ratio", "hanche sous les barres", hip_below_bar_ratio),
        Metric(
            "head_shoulder_gap_ratio",
            "écart tête-épaule",
            head_shoulder_gap_ratio,
        ),
    )
}


def compute_metrics(
    keypoints: pd.DataFrame, side: str, names: list[str] | None = None
) -> pd.DataFrame:
    """Calcule des mesures image par image, côté `side`.

    Renvoie une colonne par mesure (toutes par défaut), alignée sur les
    lignes de `keypoints`.
    """
    names = list(METRICS) if names is None else names
    unknown = sorted(set(names) - set(METRICS))
    if unknown:
        raise KeyError(f"mesure(s) inconnue(s) : {', '.join(unknown)}")
    return pd.DataFrame(
        {name: METRICS[name].compute(keypoints, side) for name in names},
        index=keypoints.index,
    )
