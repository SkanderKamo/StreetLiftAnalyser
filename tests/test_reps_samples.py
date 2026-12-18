"""Non-régression sur les deux séries réelles du propriétaire (voir data/README.md)."""

from pathlib import Path

import pandas as pd
import pytest

from streetlift.reps.analysis import analyze_reps
from streetlift.rules.knowledge import Exercise

DATA_DIR = Path(__file__).parent / "data"


@pytest.mark.parametrize(
    ("file_name", "expected_reps"),
    [("dip_01_elbow_angles.csv", 4), ("dip_02_elbow_angles.csv", 5)],
)
def test_rep_count_on_real_dips(file_name, expected_reps):
    analysis = analyze_reps(pd.read_csv(DATA_DIR / file_name), Exercise.DIP)
    assert len(analysis.reps) == expected_reps
    # Le bras droit, caché derrière le corps, est le plus bruité.
    assert analysis.side == "left"
    # Chaque répétition descend d'au moins 85° et passe sous 90° au coude.
    assert (analysis.summary["amplitude_deg"] > 85).all()
    assert (analysis.summary["lowest_elbow_angle_deg"] < 90).all()
