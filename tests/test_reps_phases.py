import pandas as pd
import pytest

from streetlift.reps.phases import label_frames, summarize_reps
from streetlift.reps.segmentation import Rep
from streetlift.rules.knowledge import Exercise

# Deux répétitions qui s'enchaînent sur 20 images : la tenue 8-9 est la fin
# de la première et le départ de la seconde.
FIRST = Rep(0, 2, 4, 5, 5, 8, 9, top_angle_deg=175.0, lowest_angle_deg=80.0)
SECOND = Rep(8, 10, 12, 13, 14, 16, 18, top_angle_deg=174.0, lowest_angle_deg=82.0)


def test_label_frames_for_dips():
    frames = label_frames([FIRST, SECOND], 20, Exercise.DIP)
    assert frames["phase"].iloc[:8].tolist() == [
        "lockout",
        "lockout",
        "descent",
        "descent",
        "bottom",
        "bottom",
        "ascent",
        "ascent",
    ]
    # La tenue entre deux répétitions est le départ de la suivante.
    assert frames["rep"].iloc[8:10].tolist() == [2, 2]
    assert frames["phase"].iloc[8:10].tolist() == ["lockout", "lockout"]
    # La tenue finale appartient à la dernière répétition.
    assert frames["phase"].iloc[16:19].tolist() == ["lockout"] * 3
    assert frames["rep"].iloc[16:19].tolist() == [2] * 3
    # Après la série : rien.
    assert pd.isna(frames["rep"].iloc[19])
    assert pd.isna(frames["phase"].iloc[19])


def test_label_frames_for_pullups():
    frames = label_frames([FIRST], 10, Exercise.PULLUP)
    assert frames["phase"].tolist() == [
        "hang",
        "hang",
        "ascent",
        "ascent",
        "top",
        "top",
        "descent",
        "descent",
        "hang",
        "hang",
    ]


def test_label_frames_without_reps():
    frames = label_frames([], 5, Exercise.DIP)
    assert frames["rep"].isna().all()
    assert frames["phase"].isna().all()


def test_summarize_reps():
    time_s = [i / 10 for i in range(20)]
    summary = summarize_reps([FIRST, SECOND], time_s, Exercise.DIP)
    assert summary["rep"].tolist() == [1, 2]
    first = summary.iloc[0]
    assert first["start_s"] == pytest.approx(0.0)
    assert first["lowest_s"] == pytest.approx(0.5)
    assert first["end_s"] == pytest.approx(0.9)
    assert first["amplitude_deg"] == pytest.approx(95.0)
    assert first["lockout_duration_s"] == pytest.approx(0.2)
    assert first["descent_duration_s"] == pytest.approx(0.2)
    assert first["bottom_duration_s"] == pytest.approx(0.2)
    assert first["ascent_duration_s"] == pytest.approx(0.2)


def test_summarize_reps_with_rounded_times_at_60_fps():
    time_s = [round(i / 60, 2) for i in range(20)]
    summary = summarize_reps([FIRST], time_s, Exercise.DIP)
    assert summary.iloc[0]["lockout_duration_s"] == pytest.approx(2 / 60, rel=0.02)


def test_summarize_pullups_uses_pullup_names():
    summary = summarize_reps([FIRST], [i / 10 for i in range(10)], Exercise.PULLUP)
    assert {"hang_duration_s", "top_duration_s"} <= set(summary.columns)


def test_summarize_without_reps_is_empty():
    assert summarize_reps([], [0.0, 0.1], Exercise.DIP).empty
