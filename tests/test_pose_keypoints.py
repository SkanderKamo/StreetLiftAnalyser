import math

import pytest

from streetlift.pose.keypoints import parse_trc, read_trc, to_point_name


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
