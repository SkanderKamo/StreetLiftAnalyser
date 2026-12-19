from pathlib import Path

import pandas as pd
import pytest
from synthetic import dip_keypoints, rep_set

from streetlift.pose.angles import compute_joint_angles
from streetlift.rules.cli import judge_directory, main
from streetlift.rules.knowledge import Exercise, Federation


@pytest.fixture
def pose_dir(tmp_path: Path) -> Path:
    """Dossier de `streetlift-pose` : deux dips, le second trop haut."""
    elbow_deg = rep_set(n_reps=1, bottom_deg=80.0)
    shallow_deg = rep_set(n_reps=1, bottom_deg=105.0)
    keypoints = dip_keypoints([*elbow_deg, *shallow_deg[1:]])
    keypoints.to_csv(tmp_path / "keypoints.csv", index=False)
    compute_joint_angles(keypoints).to_csv(tmp_path / "angles.csv", index=False)
    return tmp_path


def test_judge_directory_writes_verdicts(pose_dir: Path) -> None:
    verdicts = judge_directory(pose_dir, Exercise.DIP, [Federation.ISF])

    assert [v.verdict.value for v in verdicts[Federation.ISF]] == ["valid", "refused"]
    table = pd.read_csv(pose_dir / "verdicts.csv")
    assert set(table["federation"]) == {"ISF"}
    assert set(table["rep"]) == {1, 2}


def test_main_prints_reasons_and_sources(pose_dir: Path, capsys) -> None:
    main([str(pose_dir), "--exercise", "dip"])
    output = capsys.readouterr().out

    assert "WSF : 2 répétition(s)" in output
    assert "ISF : 2 répétition(s)" in output
    assert "2 : refusée" in output
    assert "bas du dip : épaule sous le coude" in output
    assert "isf-technical-rules-v6-1, § 4.2 Dip" in output
    # Les critères WSF viennent d'une source de seconde main.
    assert "[regle, à confirmer]" in output
