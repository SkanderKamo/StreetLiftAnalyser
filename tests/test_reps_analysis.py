import numpy as np
import pandas as pd
import pytest
from synthetic import FPS_HZ, rep_set

from streetlift.reps.analysis import analyze_reps
from streetlift.reps.cli import describe, main, process_angles_file
from streetlift.rules.knowledge import Exercise


def _angles_table(n_reps: int = 3) -> pd.DataFrame:
    """Tableau au format de `streetlift-pose`, bras droit caché et bruité."""
    rng = np.random.default_rng(0)
    left = rep_set(n_reps)
    return pd.DataFrame(
        {
            "frame": np.arange(left.size),
            "time_s": np.arange(left.size) / FPS_HZ,
            "left_elbow_angle_deg": left + rng.normal(0, 1, left.size),
            "right_elbow_angle_deg": left + rng.normal(0, 8, left.size),
        }
    )


def test_analyze_reps_on_a_synthetic_set():
    analysis = analyze_reps(_angles_table(3), Exercise.DIP)
    assert analysis.side == "left"
    assert analysis.fps_hz == pytest.approx(FPS_HZ)
    assert len(analysis.reps) == 3
    assert list(analysis.frames.columns) == [
        "frame",
        "time_s",
        "elbow_angle_deg",
        "rep",
        "phase",
    ]
    assert len(analysis.frames) == len(_angles_table(3))
    assert analysis.summary["rep"].tolist() == [1, 2, 3]
    assert set(analysis.frames["phase"].dropna()) == {
        "lockout",
        "descent",
        "bottom",
        "ascent",
    }


def test_analyze_reps_without_frame_column():
    angles = _angles_table(1).drop(columns="frame")
    analysis = analyze_reps(angles, Exercise.DIP)
    assert analysis.frames["frame"].tolist() == list(range(len(angles)))


def test_process_angles_file_writes_outputs(tmp_path):
    angles_path = tmp_path / "angles.csv"
    _angles_table(2).to_csv(angles_path, index=False)
    analysis = process_angles_file(angles_path, Exercise.DIP)
    assert len(analysis.reps) == 2
    assert len(pd.read_csv(tmp_path / "reps.csv")) == 2
    assert "phase" in pd.read_csv(tmp_path / "phases.csv").columns


def test_describe_lists_each_rep():
    text = describe(analyze_reps(_angles_table(2), Exercise.DIP))
    assert text.startswith("2 répétition(s), coude left")
    assert len(text.splitlines()) == 3


def test_main_runs_on_several_files(tmp_path, capsys):
    paths = []
    for name, n_reps in [("a", 1), ("b", 2)]:
        (tmp_path / name).mkdir()
        paths.append(tmp_path / name / "angles.csv")
        _angles_table(n_reps).to_csv(paths[-1], index=False)
    main([*map(str, paths), "--exercise", "dip"])
    output = capsys.readouterr().out
    assert "1 répétition(s)" in output
    assert "2 répétition(s)" in output


def test_main_requires_a_known_exercise(tmp_path):
    with pytest.raises(SystemExit):
        main([str(tmp_path / "angles.csv"), "--exercise", "squat"])
