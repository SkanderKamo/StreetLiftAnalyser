import numpy as np
import pandas as pd
import pytest

from streetlift.pose.angles import (
    compute_joint_angles,
    estimate_chin,
    joint_angle_deg,
)


def _keypoints(points: dict[str, list[tuple[float, float]]]) -> pd.DataFrame:
    """Construit un tableau de points large à partir de listes (x, y)."""
    n_frames = len(next(iter(points.values())))
    data: dict[str, list[float]] = {
        "frame": list(range(n_frames)),
        "time_s": [i / 30 for i in range(n_frames)],
    }
    for name, xy in points.items():
        data[f"{name}_x_px"] = [p[0] for p in xy]
        data[f"{name}_y_px"] = [p[1] for p in xy]
    return pd.DataFrame(data)


@pytest.mark.parametrize(
    ("a", "c", "expected_deg"),
    [
        ((0, -1), (0, 1), 180.0),  # aligné : articulation tendue
        ((0, -1), (1, 0), 90.0),
        ((1, 0), (1, 1), 45.0),
        ((1, 0), (1, 0), 0.0),  # repliée
    ],
)
def test_joint_angle_known_values(a, c, expected_deg):
    angle = joint_angle_deg(np.array(a), np.array([0, 0]), np.array(c))
    assert angle == pytest.approx(expected_deg)


def test_joint_angle_is_vectorised():
    a = np.array([[0, -1], [0, -1]])
    vertex = np.zeros((2, 2))
    c = np.array([[0, 1], [1, 0]])
    np.testing.assert_allclose(joint_angle_deg(a, vertex, c), [180.0, 90.0])


def test_joint_angle_nan_and_degenerate_segment_give_nan():
    a = np.array([[np.nan, 0.0], [0.0, 0.0]])
    vertex = np.zeros((2, 2))
    c = np.array([[1.0, 0.0], [1.0, 0.0]])
    assert np.isnan(joint_angle_deg(a, vertex, c)).all()


def test_compute_joint_angles_straight_hang_and_bent_elbow():
    # Image 0 : suspension bras tendus au-dessus de la tête, corps aligné.
    # Image 1 : coude fléchi à 90°, bras le long du corps.
    keypoints = _keypoints(
        {
            "right_wrist": [(0, -200), (100, 0)],
            "right_elbow": [(0, -100), (0, 0)],
            "right_shoulder": [(0, 0), (0, -100)],
            "right_hip": [(0, 200), (0, 100)],
            "right_knee": [(0, 400), (0, 300)],
        }
    )
    angles = compute_joint_angles(keypoints)

    assert list(angles["frame"]) == [0, 1]
    np.testing.assert_allclose(angles["right_elbow_angle_deg"], [180.0, 90.0])
    np.testing.assert_allclose(angles["right_shoulder_angle_deg"], [180.0, 0.0])
    np.testing.assert_allclose(angles["right_hip_angle_deg"], [180.0, 180.0])


def test_compute_joint_angles_missing_side_gives_nan_columns():
    keypoints = _keypoints(
        {
            "right_wrist": [(0, 2)],
            "right_elbow": [(0, 1)],
            "right_shoulder": [(0, 0)],
        }
    )
    angles = compute_joint_angles(keypoints)

    expected = {
        f"{side}_{joint}_angle_deg"
        for side in ("left", "right")
        for joint in ("elbow", "shoulder", "hip")
    }
    assert expected <= set(angles.columns)
    assert angles["right_elbow_angle_deg"].iloc[0] == pytest.approx(180.0)
    assert angles["left_elbow_angle_deg"].isna().all()
    assert angles["right_hip_angle_deg"].isna().all()


def test_estimate_chin_is_midpoint_between_nose_and_neck():
    keypoints = _keypoints({"nose": [(10, 100)], "neck": [(20, 140)]})
    chin = estimate_chin(keypoints)
    assert chin.loc[0, "chin_x_px"] == pytest.approx(15.0)
    assert chin.loc[0, "chin_y_px"] == pytest.approx(120.0)
