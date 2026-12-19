import numpy as np
import pandas as pd
import pytest

from streetlift.rules.knowledge import load_criteria
from streetlift.rules.metrics import (
    METRICS,
    chin_above_bar_ratio,
    compute_metrics,
    elbow_angle_deg,
    head_shoulder_gap_ratio,
    hip_below_bar_ratio,
    shoulder_below_elbow_ratio,
    upper_arm_below_horizontal_deg,
    upper_arm_length_px,
)

# Bras de 100 px : épaule en (0, 0), coude à 100 px. `y` vers le bas.
ARM_PX = 100.0


def pose(**points: tuple[float, float]) -> pd.DataFrame:
    """Une image de points : `left_shoulder=(x, y)` devient deux colonnes."""
    row = {}
    for name, (x, y) in points.items():
        row[f"{name}_x_px"] = [x]
        row[f"{name}_y_px"] = [y]
    return pd.DataFrame(row)


def test_upper_arm_length_is_median_over_frames() -> None:
    keypoints = pd.DataFrame(
        {
            "left_shoulder_x_px": [0.0, 0.0, 0.0],
            "left_shoulder_y_px": [0.0, 0.0, np.nan],
            "left_elbow_x_px": [0.0, 0.0, 0.0],
            "left_elbow_y_px": [100.0, 60.0, 100.0],
        }
    )
    # Images valides : 100 et 60 px ; la troisième n'a pas d'épaule.
    assert upper_arm_length_px(keypoints, "left") == pytest.approx(80.0)


def test_upper_arm_length_is_nan_without_arm() -> None:
    assert np.isnan(upper_arm_length_px(pose(left_shoulder=(0, 0)), "left"))


def test_elbow_angle_straight_and_bent() -> None:
    straight = pose(left_shoulder=(0, 0), left_elbow=(0, 100), left_wrist=(0, 200))
    bent = pose(left_shoulder=(0, 0), left_elbow=(0, 100), left_wrist=(100, 100))
    assert elbow_angle_deg(straight, "left")[0] == pytest.approx(180.0)
    assert elbow_angle_deg(bent, "left")[0] == pytest.approx(90.0)


def test_shoulder_below_elbow_ratio_sign() -> None:
    # Bras horizontal puis épaule 20 px sous le coude (bras incliné).
    level = pose(left_shoulder=(0, 0), left_elbow=(ARM_PX, 0))
    low = pose(left_shoulder=(0, 20), left_elbow=(np.sqrt(ARM_PX**2 - 400), 0))
    assert shoulder_below_elbow_ratio(level, "left")[0] == pytest.approx(0.0)
    assert shoulder_below_elbow_ratio(low, "left")[0] == pytest.approx(0.2)


@pytest.mark.parametrize(
    ("elbow", "expected_deg"),
    [
        ((100, 0), 0.0),  # bras parallèle au sol, coude devant
        ((-100, 0), 0.0),  # même pente, coude derrière
        ((100, 100), -45.0),  # coude plus bas que l'épaule
        ((100, -100), 45.0),  # épaule plus basse que le coude
    ],
)
def test_upper_arm_below_horizontal(elbow, expected_deg) -> None:
    keypoints = pose(left_shoulder=(0, 0), left_elbow=elbow)
    assert upper_arm_below_horizontal_deg(keypoints, "left")[0] == pytest.approx(
        expected_deg
    )


def test_upper_arm_below_horizontal_is_nan_for_merged_points() -> None:
    keypoints = pose(left_shoulder=(5, 5), left_elbow=(5, 5))
    assert np.isnan(upper_arm_below_horizontal_deg(keypoints, "left")[0])


def test_chin_above_bar_ratio_uses_nose_neck_midpoint() -> None:
    # Menton estimé à y = (0 + 40) / 2 = 20 ; barre (poignet) à y = 30.
    keypoints = pose(
        left_shoulder=(0, 60),
        left_elbow=(0, 160),
        left_wrist=(0, 30),
        nose=(0, 0),
        neck=(0, 40),
    )
    assert chin_above_bar_ratio(keypoints, "left")[0] == pytest.approx(0.1)


def test_hip_below_bar_ratio_sign() -> None:
    keypoints = pose(
        left_shoulder=(0, 0),
        left_elbow=(0, 100),
        left_wrist=(0, 150),
        left_hip=(0, 200),
    )
    assert hip_below_bar_ratio(keypoints, "left")[0] == pytest.approx(0.5)


def test_head_shoulder_gap_ratio() -> None:
    keypoints = pose(left_shoulder=(0, 50), left_elbow=(0, 150), head=(0, 0))
    assert head_shoulder_gap_ratio(keypoints, "left")[0] == pytest.approx(0.5)


def test_metrics_use_requested_side_only() -> None:
    keypoints = pose(
        left_shoulder=(0, 0),
        left_elbow=(0, 100),
        left_wrist=(0, 200),
        right_shoulder=(0, 0),
        right_elbow=(0, 100),
        right_wrist=(100, 100),
    )
    assert elbow_angle_deg(keypoints, "right")[0] == pytest.approx(90.0)


def test_missing_point_gives_nan() -> None:
    keypoints = pose(left_shoulder=(0, 0), left_elbow=(0, 100))
    assert np.isnan(hip_below_bar_ratio(keypoints, "left")[0])


def test_compute_metrics_returns_one_column_per_metric() -> None:
    keypoints = pose(left_shoulder=(0, 0), left_elbow=(0, 100), left_wrist=(0, 200))
    table = compute_metrics(keypoints, "left")
    assert list(table.columns) == list(METRICS)
    assert table["elbow_angle_deg"].iloc[0] == pytest.approx(180.0)


def test_compute_metrics_rejects_unknown_metric() -> None:
    with pytest.raises(KeyError, match="ear_gap_ratio"):
        compute_metrics(pose(), "left", ["ear_gap_ratio"])


def test_every_criterion_metric_is_implemented() -> None:
    missing = {c.measurement.metric for c in load_criteria()} - set(METRICS)
    assert not missing
