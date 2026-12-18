"""Courbes du coude synthétiques pour tester `streetlift.reps`."""

from collections.abc import Sequence

import numpy as np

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
