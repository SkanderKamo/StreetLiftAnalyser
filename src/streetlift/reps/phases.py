"""Tableaux de sortie : phase de chaque image et résumé par répétition."""

import numpy as np
import pandas as pd

from streetlift.reps.segmentation import PHASE_LABELS, ElbowPhase, Rep
from streetlift.reps.smoothing import frame_rate_hz
from streetlift.rules.knowledge import Exercise


def _phase_spans(rep: Rep) -> list[tuple[ElbowPhase, int, int]]:
    """Renvoie les phases d'une répétition : (phase, première image, dernière)."""
    return [
        (ElbowPhase.EXTENDED, rep.start, rep.flexing_start - 1),
        (ElbowPhase.FLEXING, rep.flexing_start, rep.flexed_start - 1),
        (ElbowPhase.FLEXED, rep.flexed_start, rep.flexed_end),
        (ElbowPhase.EXTENDING, rep.flexed_end + 1, rep.extended_again - 1),
    ]


def label_frames(reps: list[Rep], n_frames: int, exercise: Exercise) -> pd.DataFrame:
    """Donne à chaque image son numéro de répétition (à partir de 1) et sa phase.

    Les images hors répétition ont `rep` et `phase` vides. La tenue entre deux
    répétitions appartient à la suivante (sa tenue de départ) ; la tenue après
    la dernière répétition lui appartient.
    """
    labels = PHASE_LABELS[exercise]
    rep_number = np.zeros(n_frames, dtype=int)
    phase = np.full(n_frames, None, dtype=object)
    for number, rep in enumerate(reps, start=1):
        for elbow_phase, first, last in _phase_spans(rep):
            rep_number[first : last + 1] = number
            phase[first : last + 1] = labels[elbow_phase]
    if reps:
        last_rep = reps[-1]
        rep_number[last_rep.extended_again : last_rep.end + 1] = len(reps)
        phase[last_rep.extended_again : last_rep.end + 1] = labels[ElbowPhase.EXTENDED]
    return pd.DataFrame(
        {
            "rep": pd.array(np.where(rep_number > 0, rep_number, None), dtype="Int64"),
            "phase": phase,
        }
    )


def summarize_reps(
    reps: list[Rep], time_s: np.ndarray, exercise: Exercise
) -> pd.DataFrame:
    """Résume chaque répétition : instants clés, angles et durée de chaque phase.

    `time_s` donne l'instant de chaque image. Les durées de phase sont nommées
    d'après l'exercice, par exemple `descent_duration_s` pour le dip.
    """
    time_s = np.asarray(time_s, dtype=float)
    frame_s = 1.0 / frame_rate_hz(time_s) if time_s.size > 1 else 0.0
    labels = PHASE_LABELS[exercise]
    rows = []
    for number, rep in enumerate(reps, start=1):
        row: dict[str, float | int] = {
            "rep": number,
            "start_frame": rep.start,
            "lowest_frame": rep.lowest,
            "end_frame": rep.end,
            "start_s": time_s[rep.start],
            "lowest_s": time_s[rep.lowest],
            "end_s": time_s[rep.end],
            "top_elbow_angle_deg": rep.top_angle_deg,
            "lowest_elbow_angle_deg": rep.lowest_angle_deg,
            "amplitude_deg": rep.amplitude_deg,
        }
        for elbow_phase, first, last in _phase_spans(rep):
            row[f"{labels[elbow_phase]}_duration_s"] = (last - first + 1) * frame_s
        rows.append(row)
    return pd.DataFrame(rows)
