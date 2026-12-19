"""Courbes du coude et squelettes synthétiques pour tester `reps` et `rules`."""

from collections.abc import Sequence

import numpy as np
import pandas as pd

FPS_HZ = 30.0
TOP_DEG = 175.0

# Une étape de courbe : (durée en s, angle d'arrivée en degrés). L'angle varie
# linéairement depuis la fin de l'étape précédente.
Step = tuple[float, float]


def build_curve(steps: Sequence[Step], start_deg: float = TOP_DEG) -> np.ndarray:
    """Construit une courbe d'angle linéaire par morceaux, à `FPS_HZ` images/s."""
    values = [start_deg]
    for duration_s, target_deg in steps:
        n_frames = max(1, round(duration_s * FPS_HZ))
        values.extend(np.linspace(values[-1], target_deg, n_frames + 1)[1:])
    return np.asarray(values)


def rep_steps(
    top_deg: float = TOP_DEG,
    bottom_deg: float = 80.0,
    hold_s: float = 1.0,
    flex_s: float = 0.8,
    pause_s: float = 0.3,
    extend_s: float = 0.8,
) -> list[Step]:
    """Étapes d'une répétition : tenue, flexion, pause en bas, extension."""
    return [
        (hold_s, top_deg),
        (flex_s, bottom_deg),
        (pause_s, bottom_deg),
        (extend_s, top_deg),
    ]


def rep_set(
    n_reps: int = 3, final_hold_s: float = 1.0, **rep_options: float
) -> np.ndarray:
    """Courbe d'une série de `n_reps` répétitions identiques, tenue finale comprise."""
    steps = [step for _ in range(n_reps) for step in rep_steps(**rep_options)]
    top_deg = rep_options.get("top_deg", TOP_DEG)
    return build_curve([*steps, (final_hold_s, top_deg)], start_deg=top_deg)


# Squelette de dip vu de profil, en pixels (`y` vers le bas). Avant-bras
# vertical, poignet posé sur la barre ; bras et avant-bras de 100 px.
ARM_PX = 100.0
WRIST_XY = (0.0, 300.0)
SHOULDER_TO_HIP_PX = 150.0
SHOULDER_TO_HEAD_PX = 60.0


def dip_keypoints(elbow_angle_deg: np.ndarray) -> pd.DataFrame:
    """Points d'un dip de profil qui donnent l'angle du coude demandé.

    Le bras pivote autour du coude ; le tronc reste vertical sous l'épaule.
    À 90°, le bras est horizontal ; en dessous, l'épaule passe sous le coude.
    Les deux côtés sont identiques.
    """
    theta = np.radians(np.asarray(elbow_angle_deg, dtype=float))
    wrist_x, wrist_y = WRIST_XY
    elbow_x = np.full_like(theta, wrist_x)
    elbow_y = np.full_like(theta, wrist_y - ARM_PX)
    shoulder_x = elbow_x + ARM_PX * np.sin(theta)
    shoulder_y = elbow_y + ARM_PX * np.cos(theta)
    points = {
        "shoulder": (shoulder_x, shoulder_y),
        "elbow": (elbow_x, elbow_y),
        "wrist": (np.full_like(theta, wrist_x), np.full_like(theta, wrist_y)),
        "hip": (shoulder_x, shoulder_y + SHOULDER_TO_HIP_PX),
    }
    table = {"frame": np.arange(theta.size), "time_s": np.arange(theta.size) / FPS_HZ}
    for side in ("left", "right"):
        for name, (x, y) in points.items():
            table[f"{side}_{name}_x_px"] = x
            table[f"{side}_{name}_y_px"] = y
    head_points = (("head", SHOULDER_TO_HEAD_PX), ("nose", 40.0), ("neck", 20.0))
    for name, offset_px in head_points:
        table[f"{name}_x_px"] = shoulder_x
        table[f"{name}_y_px"] = shoulder_y - offset_px
    return pd.DataFrame(table)
