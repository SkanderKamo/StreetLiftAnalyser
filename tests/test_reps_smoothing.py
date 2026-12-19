import numpy as np
import pandas as pd
import pytest
from synthetic import FPS_HZ, rep_set

from streetlift.reps.smoothing import (
    finite_segments,
    frame_rate_hz,
    roughness_deg,
    select_visible_side,
    smooth_angle_deg,
)


def test_frame_rate_from_time():
    time_s = np.arange(100) / 30
    assert frame_rate_hz(time_s) == pytest.approx(30.0)


def test_frame_rate_ignores_nan_times():
    time_s = np.arange(10) / 25
    time_s[3] = np.nan
    assert frame_rate_hz(time_s) == pytest.approx(25.0)


def test_frame_rate_with_times_rounded_to_the_hundredth():
    # À 60 images/s, l'arrondi au centième fait alterner des pas de 0,01 et
    # 0,02 s : le pas médian donnerait 50 images/s.
    time_s = np.round(np.arange(600) / 60, 2)
    assert frame_rate_hz(time_s) == pytest.approx(60.0, abs=0.1)


def test_frame_rate_needs_two_times():
    with pytest.raises(ValueError, match="fréquence"):
        frame_rate_hz([0.0])


def test_finite_segments():
    values = np.array([np.nan, 1, 2, np.nan, np.nan, 3, 4, 5])
    assert finite_segments(values) == [slice(1, 3), slice(5, 8)]


def test_finite_segments_all_nan_or_empty():
    assert finite_segments(np.full(4, np.nan)) == []
    assert finite_segments(np.array([])) == []


def test_smoothing_keeps_shape_of_a_rep():
    curve = rep_set(n_reps=2)
    smoothed = smooth_angle_deg(curve, FPS_HZ)
    # Les plateaux en haut et en bas sont conservés à quelques degrés près.
    assert smoothed.max() == pytest.approx(curve.max(), abs=2)
    assert smoothed.min() == pytest.approx(curve.min(), abs=2)


def test_smoothing_removes_noise():
    rng = np.random.default_rng(0)
    clean = rep_set(n_reps=2)
    noisy = clean + rng.normal(0, 5, clean.size)
    smoothed = smooth_angle_deg(noisy, FPS_HZ)
    assert np.abs(smoothed - clean).mean() < np.abs(noisy - clean).mean() / 2


def test_smoothing_removes_isolated_spike():
    curve = np.full(90, 170.0)
    curve[45:47] = 10.0  # deux images aberrantes
    smoothed = smooth_angle_deg(curve, FPS_HZ)
    assert smoothed.min() > 160


def test_smoothing_keeps_gaps_and_does_not_bridge_them():
    curve = np.concatenate([np.full(60, 170.0), np.full(30, np.nan), np.full(60, 90.0)])
    smoothed = smooth_angle_deg(curve, FPS_HZ)
    assert np.isnan(smoothed[60:90]).all()
    # Sans lissage à travers le trou, chaque côté garde sa valeur.
    assert smoothed[:60] == pytest.approx(170.0)
    assert smoothed[90:] == pytest.approx(90.0)


def test_smoothing_short_segment_is_only_despiked():
    curve = np.array([np.nan, 100.0, 101.0, 102.0, np.nan])
    smoothed = smooth_angle_deg(curve, FPS_HZ)
    assert np.isfinite(smoothed[1:4]).all()
    assert np.isnan(smoothed[[0, 4]]).all()


def test_smoothing_rejects_cutoff_above_nyquist():
    with pytest.raises(ValueError, match="coupure"):
        smooth_angle_deg(np.ones(50), FPS_HZ, cutoff_hz=20)


def test_roughness_is_zero_on_a_line_and_grows_with_noise():
    line = np.linspace(0, 90, 50)
    rng = np.random.default_rng(1)
    assert roughness_deg(line) == pytest.approx(0.0, abs=1e-9)
    assert roughness_deg(line + rng.normal(0, 5, 50)) > 3


def test_roughness_of_too_short_curve_is_nan():
    assert np.isnan(roughness_deg(np.array([1.0, 2.0])))


def _angles(left: np.ndarray, right: np.ndarray) -> pd.DataFrame:
    return pd.DataFrame({"left_elbow_angle_deg": left, "right_elbow_angle_deg": right})


def test_visible_side_is_the_less_noisy_one():
    rng = np.random.default_rng(2)
    clean = rep_set(n_reps=2)
    noisy = clean + rng.normal(0, 6, clean.size)
    assert select_visible_side(_angles(clean, noisy)) == "left"
    assert select_visible_side(_angles(noisy, clean)) == "right"


def test_visible_side_penalises_missing_frames():
    rng = np.random.default_rng(3)
    clean = rep_set(n_reps=2)
    slightly_noisy = clean + rng.normal(0, 0.5, clean.size)
    mostly_missing = clean.copy()
    mostly_missing[: int(0.9 * clean.size)] = np.nan
    mostly_missing += rng.normal(0, 0.3, clean.size)
    assert select_visible_side(_angles(mostly_missing, slightly_noisy)) == "right"


def test_visible_side_with_one_column_only():
    angles = pd.DataFrame({"right_elbow_angle_deg": rep_set(n_reps=1)})
    assert select_visible_side(angles) == "right"


def test_visible_side_without_usable_curve():
    angles = _angles(np.full(10, np.nan), np.full(10, np.nan))
    with pytest.raises(ValueError, match="elbow"):
        select_visible_side(angles)
