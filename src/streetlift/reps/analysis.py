"""Enchaînement complet : tableau d'angles → répétitions et phases."""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from streetlift.reps.phases import label_frames, summarize_reps
from streetlift.reps.segmentation import Rep, RepDetectionSettings, detect_reps
from streetlift.reps.smoothing import (
    frame_rate_hz,
    select_visible_side,
    smooth_angle_deg,
)
from streetlift.rules.knowledge import Exercise


@dataclass(frozen=True)
class RepAnalysis:
    """Résultat du découpage d'une série."""

    side: str
    fps_hz: float
    reps: list[Rep]
    frames: pd.DataFrame
    summary: pd.DataFrame


def analyze_reps(
    angles: pd.DataFrame,
    exercise: Exercise,
    settings: RepDetectionSettings | None = None,
) -> RepAnalysis:
    """Découpe une série en répétitions et en phases à partir du coude.

    `angles` est le tableau produit par `streetlift.pose` (colonnes `time_s`
    et `{côté}_elbow_angle_deg`). Le côté le mieux vu est choisi, sa courbe
    est lissée, puis découpée.

    `frames` a une ligne par image : `frame`, `time_s`, `elbow_angle_deg`
    (lissé, côté choisi), `rep` et `phase`. `summary` a une ligne par
    répétition.
    """
    time_s = angles["time_s"].to_numpy(dtype=float)
    fps_hz = frame_rate_hz(time_s)
    side = select_visible_side(angles, "elbow")
    elbow_deg = smooth_angle_deg(
        angles[f"{side}_elbow_angle_deg"].to_numpy(dtype=float), fps_hz
    )
    reps = detect_reps(elbow_deg, fps_hz, settings)

    frame = angles["frame"].to_numpy() if "frame" in angles else np.arange(len(angles))
    frames = pd.concat(
        [
            pd.DataFrame(
                {"frame": frame, "time_s": time_s, "elbow_angle_deg": elbow_deg}
            ),
            label_frames(reps, len(angles), exercise),
        ],
        axis=1,
    )
    return RepAnalysis(
        side=side,
        fps_hz=fps_hz,
        reps=reps,
        frames=frames,
        summary=summarize_reps(reps, time_s, exercise),
    )
