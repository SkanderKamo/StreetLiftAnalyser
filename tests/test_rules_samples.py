"""Non-régression du moteur de règles sur les deux dips réels du propriétaire."""

from pathlib import Path

import pandas as pd
import pytest

from streetlift.pose.angles import compute_joint_angles
from streetlift.reps.analysis import analyze_reps
from streetlift.rules.engine import Verdict, judge_set
from streetlift.rules.knowledge import Exercise, Federation, load_criteria

DATA_DIR = Path(__file__).parent / "data"


def judge_sample(file_name: str, federation: Federation, criteria=None):
    keypoints = pd.read_csv(DATA_DIR / file_name)
    analysis = analyze_reps(compute_joint_angles(keypoints), Exercise.DIP)
    return judge_set(analysis, keypoints, Exercise.DIP, federation, criteria)


@pytest.mark.parametrize("federation", list(Federation))
@pytest.mark.parametrize(
    ("file_name", "expected_reps"),
    [("dip_01_keypoints.csv", 4), ("dip_02_keypoints.csv", 5)],
)
def test_real_dips_are_valid(file_name, expected_reps, federation) -> None:
    # Verdict figé à l'étape 5 : toutes les répétitions descendent assez bas
    # et se verrouillent (marges dans knowledge/metrics.md).
    verdicts = judge_sample(file_name, federation)
    assert [v.verdict for v in verdicts] == [Verdict.VALID] * expected_reps
    assert not any(v.warnings for v in verdicts)


def test_stricter_depth_separates_the_two_sets() -> None:
    # Au point bas, l'épaule passe 0,06 à 0,11 bras sous le coude sur
    # dip_01, 0,27 à 0,42 sur dip_02 : un seuil à 0,2 sépare les deux séries.
    criteria = [
        criterion.model_copy(
            update={
                "measurement": criterion.measurement.model_copy(
                    update={"threshold": 0.2}
                )
            }
        )
        if criterion.id == "isf_dip_depth"
        else criterion
        for criterion in load_criteria()
    ]
    shallow = judge_sample("dip_01_keypoints.csv", Federation.ISF, criteria)
    deep = judge_sample("dip_02_keypoints.csv", Federation.ISF, criteria)

    assert [v.verdict for v in shallow] == [Verdict.REFUSED] * 4
    assert {r.criterion.id for v in shallow for r in v.refusals} == {"isf_dip_depth"}
    assert [v.verdict for v in deep] == [Verdict.VALID] * 5
