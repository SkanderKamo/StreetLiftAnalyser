import math

import numpy as np
import pandas as pd
import pytest

from streetlift.pose.keypoints import (
    parse_trc,
    read_trc,
    select_main_person,
    to_point_name,
    visible_frames_mask,
)


@pytest.mark.parametrize(
    ("trc_name", "expected"),
    [
        ("RShoulder", "right_shoulder"),
        ("LBigToe", "left_big_toe"),
        ("Neck", "neck"),
        ("Hip", "hip"),
        ("Nose", "nose"),
    ],
)
def test_to_point_name(trc_name, expected):
    assert to_point_name(trc_name) == expected


def test_parse_trc_builds_wide_table_without_z(trc_text):
    keypoints = parse_trc(trc_text)

    assert list(keypoints.columns) == [
        "frame",
        "time_s",
        "hip_x_px",
        "hip_y_px",
        "right_shoulder_x_px",
        "right_shoulder_y_px",
        "left_big_toe_x_px",
        "left_big_toe_y_px",
    ]
    assert list(keypoints["frame"]) == [0, 1]
    assert keypoints.loc[1, "time_s"] == pytest.approx(0.0333)
    assert keypoints.loc[0, "hip_x_px"] == pytest.approx(100.5)
    assert keypoints.loc[0, "left_big_toe_y_px"] == pytest.approx(400.0)


def test_parse_trc_keeps_missing_values_as_nan(trc_text):
    keypoints = parse_trc(trc_text)
    assert math.isnan(keypoints.loc[1, "right_shoulder_x_px"])
    assert keypoints.loc[1, "hip_y_px"] == pytest.approx(201.0)


def test_parse_trc_rejects_truncated_header():
    with pytest.raises(ValueError, match="en-tête"):
        parse_trc("PathFileType\t4\n")


def test_read_trc_reads_file(tmp_path, trc_text):
    path = tmp_path / "demo_px_person00.trc"
    path.write_text(trc_text, encoding="utf-8")
    assert len(read_trc(path)) == 2


def _track(xy_per_frame: list[list[tuple[float, float]]]) -> pd.DataFrame:
    """Piste synthétique : une liste de points (x, y) par image."""
    data: dict[str, list[float]] = {"frame": list(range(len(xy_per_frame)))}
    for j in range(len(xy_per_frame[0])):
        data[f"p{j}_x_px"] = [frame[j][0] for frame in xy_per_frame]
        data[f"p{j}_y_px"] = [frame[j][1] for frame in xy_per_frame]
    return pd.DataFrame(data)


def test_visible_frames_mask_counts_nan_and_zeros_as_missing():
    nan = (np.nan, np.nan)
    track = _track(
        [
            [(10, 20), (30, 40)],  # visible
            [(10, 20), nan],  # moitié des points : visible
            [nan, nan],  # absent
            [(0, 0), (0, 0)],  # zéros écrits par Sports2D : absent
        ]
    )
    assert list(visible_frames_mask(track)) == [True, True, False, False]


def test_select_main_person_prefers_longest_track():
    nan = (np.nan, np.nan)
    passer = _track([[(5, 5)], [nan], [nan], [nan]])
    athlete = _track([[nan], [(1, 1)], [(2, 2)], [(3, 3)]])
    assert select_main_person([passer, athlete]) == 1


def test_select_main_person_without_track_raises():
    with pytest.raises(ValueError, match="Aucune piste"):
        select_main_person([])
