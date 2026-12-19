import numpy as np
import pytest
from synthetic import FPS_HZ, TOP_DEG, build_curve, rep_set, rep_steps

from streetlift.reps.segmentation import (
    PHASE_LABELS,
    ElbowPhase,
    Rep,
    RepDetectionSettings,
    detect_reps,
)
from streetlift.reps.smoothing import smooth_angle_deg
from streetlift.rules.knowledge import Exercise


def _frame(time_s: float) -> int:
    return round(time_s * FPS_HZ)


@pytest.mark.parametrize("n_reps", [1, 3, 6])
def test_counts_clean_reps(n_reps):
    assert len(detect_reps(rep_set(n_reps), FPS_HZ)) == n_reps


def test_counts_noisy_reps_after_smoothing():
    rng = np.random.default_rng(0)
    curve = rep_set(5) + rng.normal(0, 4, rep_set(5).size)
    assert len(detect_reps(smooth_angle_deg(curve, FPS_HZ), FPS_HZ)) == 5


def test_phase_boundaries_of_a_clean_rep():
    # Tenue 1 s, flexion 0,8 s, pause 0,3 s, extension 0,8 s, tenue 1 s.
    (rep,) = detect_reps(rep_set(1), FPS_HZ)
    assert rep.start == 0
    # Les zones « sommet » et « bas » couvrent 10 % de l'amplitude (9,5°),
    # soit 0,08 s de chaque rampe de 0,8 s.
    tolerance = 3
    assert abs(rep.flexing_start - _frame(1.08)) <= tolerance
    assert abs(rep.flexed_start - _frame(1.72)) <= tolerance
    assert abs(rep.flexed_end - _frame(2.18)) <= tolerance
    assert abs(rep.extended_again - _frame(2.82)) <= tolerance
    assert rep.end == len(rep_set(1)) - 1
    assert rep.top_angle_deg == pytest.approx(TOP_DEG)
    assert rep.lowest_angle_deg == pytest.approx(80.0)
    assert rep.amplitude_deg == pytest.approx(95.0)


def test_phase_order_is_consistent():
    for rep in detect_reps(rep_set(4), FPS_HZ):
        assert (
            rep.start
            < rep.flexing_start
            < rep.flexed_start
            <= rep.lowest
            <= rep.flexed_end
            < rep.extended_again
            <= rep.end
        )


def test_consecutive_reps_share_the_hold_between_them():
    first, second = detect_reps(rep_set(2), FPS_HZ)
    assert second.start == first.extended_again
    assert first.end == second.flexing_start - 1


def test_ignores_shallow_setup_dip():
    # Mise en place sur les barres : flexion de 50°, puis deux répétitions.
    curve = build_curve([(0.5, 125.0), (0.5, TOP_DEG), *rep_steps(), *rep_steps()])
    curve = np.concatenate([curve, np.full(30, TOP_DEG)])
    reps = detect_reps(curve, FPS_HZ)
    assert len(reps) == 2
    assert reps[0].lowest > _frame(1.0)


def test_ignores_last_descent_without_return():
    # Deux répétitions, puis une descente qui ne remonte pas (fin de vidéo).
    curve = build_curve([*rep_steps(), *rep_steps(), (1.0, TOP_DEG), (0.8, 80.0)])
    assert len(detect_reps(curve, FPS_HZ)) == 2


def test_ignores_rep_stopped_halfway_up():
    # Remontée bloquée à 145° jusqu'à la fin de la vidéo.
    curve = build_curve([*rep_steps(), *rep_steps()[:3], (0.5, 145.0), (1.0, 145.0)])
    assert len(detect_reps(curve, FPS_HZ)) == 1


def test_ignores_descent_followed_by_dismount():
    # Descente, remontée partielle, nouvelle flexion (pieds au sol), bras tendus.
    dismount = [(1.0, TOP_DEG), (0.8, 85.0), (0.5, 150.0), (0.5, 150.0), (0.4, 105.0)]
    curve = build_curve([*rep_steps(), *dismount, (0.6, 178.0), (2.0, 178.0)])
    assert len(detect_reps(curve, FPS_HZ)) == 1


def test_counts_slow_grinding_ascent():
    slow = rep_steps(extend_s=3.0)
    curve = build_curve([*slow, (1.0, TOP_DEG)])
    assert len(detect_reps(curve, FPS_HZ)) == 1


def test_counts_rep_that_ends_slightly_short_of_start():
    # Retour à 165° au lieu de 175° : compté (le jugement vient à l'étape 5).
    curve = build_curve([*rep_steps()[:3], (0.8, 165.0), (1.0, 165.0)])
    assert len(detect_reps(curve, FPS_HZ)) == 1


def test_rep_cut_by_a_detection_gap_is_dropped():
    curve = rep_set(3)
    second_low = _frame(2.9 + 1.9)  # pendant la pause en bas de la 2ᵉ répétition
    curve[second_low - 5 : second_low + 5] = np.nan
    reps = detect_reps(curve, FPS_HZ)
    assert len(reps) == 2
    assert all(not (rep.start <= second_low <= rep.end) for rep in reps)


def test_frame_indices_are_absolute_after_a_gap():
    curve = np.concatenate([np.full(40, np.nan), rep_set(1)])
    (rep,) = detect_reps(curve, FPS_HZ)
    assert rep.start == 40


def test_custom_settings_change_detection():
    curve = build_curve([*rep_steps(bottom_deg=125.0), (1.0, TOP_DEG)])
    assert detect_reps(curve, FPS_HZ) == []
    loose = RepDetectionSettings(min_amplitude_deg=40.0)
    assert len(detect_reps(curve, FPS_HZ, loose)) == 1


def test_no_reps_on_flat_empty_or_missing_curve():
    assert detect_reps(np.full(100, TOP_DEG), FPS_HZ) == []
    assert detect_reps(np.array([]), FPS_HZ) == []
    assert detect_reps(np.full(100, np.nan), FPS_HZ) == []


def test_amplitude_property():
    rep = Rep(0, 1, 2, 3, 4, 5, 6, top_angle_deg=170.0, lowest_angle_deg=90.0)
    assert rep.amplitude_deg == 80.0


@pytest.mark.parametrize("exercise", list(Exercise))
def test_every_exercise_names_every_phase(exercise):
    assert set(PHASE_LABELS[exercise]) == set(ElbowPhase)
    assert len(set(PHASE_LABELS[exercise].values())) == len(ElbowPhase)


def test_pullup_labels_follow_the_elbow():
    labels = PHASE_LABELS[Exercise.PULLUP]
    assert labels[ElbowPhase.EXTENDED] == "hang"
    assert labels[ElbowPhase.FLEXING] == "ascent"
    assert labels[ElbowPhase.FLEXED] == "top"
    assert labels[ElbowPhase.EXTENDING] == "descent"


def test_counts_pullups():
    # Traction : suspension à 170°, menton à la barre vers 60°.
    curve = rep_set(4, top_deg=170.0, bottom_deg=60.0, pause_s=0.1)
    assert len(detect_reps(curve, FPS_HZ)) == 4


def test_counts_pullups_with_long_hang_and_hold_at_the_bar():
    # Comme sur les vidéos de référence : 4 s de suspension, puis une 1ʳᵉ
    # traction tenue 1 s menton à la barre, puis trois tractions enchaînées.
    first = rep_steps(top_deg=178.0, bottom_deg=20.0, hold_s=4.0, pause_s=1.0)
    chained = rep_steps(top_deg=178.0, bottom_deg=20.0, hold_s=0.2, pause_s=0.1)
    curve = build_curve([*first, *chained, *chained, *chained, (0.5, 178.0)])
    reps = detect_reps(curve, FPS_HZ)
    assert len(reps) == 4
    assert reps[0].flexed_end - reps[0].flexed_start >= _frame(0.9)
