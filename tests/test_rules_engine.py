import numpy as np
import pandas as pd
import pytest
from synthetic import FPS_HZ, dip_keypoints, rep_set

from streetlift.pose.angles import compute_joint_angles
from streetlift.reps.analysis import analyze_reps
from streetlift.reps.segmentation import Rep
from streetlift.rules.engine import (
    CriterionResult,
    Outcome,
    Verdict,
    combine,
    evaluate_criterion,
    explain,
    format_quantity,
    judge_rep,
    judge_set,
    sustained_best,
    verdicts_table,
)
from streetlift.rules.knowledge import (
    Exercise,
    Federation,
    RuleCriterion,
    load_criteria,
)
from streetlift.rules.windows import RepMoment, moment_frames, moments_for

CRITERIA = load_criteria()
N_FRAMES = 120
# Tenue de départ 0-29, flexion 30-49, coude plié 50-70, extension 71-89,
# tenue finale 90-119.
REP = Rep(
    start=0,
    flexing_start=30,
    flexed_start=50,
    lowest=60,
    flexed_end=70,
    extended_again=90,
    end=119,
    top_angle_deg=175.0,
    lowest_angle_deg=80.0,
)


def by_id(criterion_id: str) -> RuleCriterion:
    return next(c for c in CRITERIA if c.id == criterion_id)


def margin(criterion: RuleCriterion) -> float:
    """Écart au seuil, du bon côté : positif = conforme."""
    step = 5.0 if criterion.measurement.unit == "deg" else 0.05
    return step if criterion.measurement.comparison in (">=", ">") else -step


def metric_series(criterion: RuleCriterion, *, passing_moments: set[RepMoment]):
    """Mesure conforme sur les tenues demandées, non conforme partout ailleurs.

    Les images hors des tenues jugées sont non conformes : un critère qui
    regarderait les mauvaises images serait refusé.
    """
    threshold = criterion.measurement.threshold
    values = np.full(N_FRAMES, threshold - margin(criterion))
    for moment in passing_moments:
        values[moment_frames(REP, moment)] = threshold + margin(criterion)
    return pd.DataFrame({criterion.measurement.metric: values})


def judge_single(criterion: RuleCriterion, metrics: pd.DataFrame):
    return judge_rep(1, REP, [criterion], metrics, FPS_HZ)


# --- Un test « valide » et un test « refusé » par critère ---------------------


@pytest.mark.parametrize("criterion", CRITERIA, ids=lambda c: c.id)
def test_criterion_valid(criterion: RuleCriterion) -> None:
    moments = set(moments_for(criterion.phases, criterion.exercise))
    verdict = judge_single(criterion, metric_series(criterion, passing_moments=moments))

    assert all(result.outcome == Outcome.PASSED for result in verdict.results)
    assert not verdict.refusals and not verdict.warnings
    expected = Verdict.UNDETERMINED if criterion.advisory else Verdict.VALID
    assert verdict.verdict == expected


@pytest.mark.parametrize("criterion", CRITERIA, ids=lambda c: c.id)
def test_criterion_refused(criterion: RuleCriterion) -> None:
    # La première tenue jugée échoue, les autres sont conformes.
    first, *others = moments_for(criterion.phases, criterion.exercise)
    verdict = judge_single(
        criterion, metric_series(criterion, passing_moments=set(others))
    )

    failed = [r for r in verdict.results if r.outcome == Outcome.FAILED]
    assert [r.moment for r in failed] == [first]
    assert "non conforme" in failed[0].reason
    if criterion.advisory:
        # Un critère indicatif avertit sans refuser.
        assert verdict.warnings == failed
        assert verdict.verdict != Verdict.REFUSED
    else:
        assert verdict.refusals == failed
        assert verdict.verdict == Verdict.REFUSED


def test_shoulder_depression_is_the_only_advisory_criterion() -> None:
    assert [c.id for c in CRITERIA if c.advisory] == ["isf_dip_shoulder_depression"]


# --- Tenues --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("criterion_id", "expected"),
    [
        ("isf_dip_lockout", [RepMoment.START_HOLD, RepMoment.END_HOLD]),
        ("wsf_dip_lockout", [RepMoment.START_HOLD, RepMoment.END_HOLD]),
        ("isf_dip_depth", [RepMoment.FLEXED]),
        ("isf_pullup_lockout", [RepMoment.START_HOLD, RepMoment.END_HOLD]),
        ("isf_pullup_top", [RepMoment.FLEXED]),
    ],
)
def test_moments_for_criteria(criterion_id, expected) -> None:
    criterion = by_id(criterion_id)
    assert moments_for(criterion.phases, criterion.exercise) == expected


def test_moment_frames_follow_rep_bounds() -> None:
    assert moment_frames(REP, RepMoment.START_HOLD) == slice(0, 30)
    assert moment_frames(REP, RepMoment.FLEXED) == slice(50, 71)
    assert moment_frames(REP, RepMoment.END_HOLD) == slice(90, 120)


# --- Valeur retenue sur une tenue ---------------------------------------------


def test_sustained_best_ignores_isolated_spike() -> None:
    values = np.array([150.0, 150, 179, 150, 160, 161, 162, 150])
    assert sustained_best(values, 3, ">=") == 160.0
    assert sustained_best(values, 1, ">=") == 179.0


def test_sustained_best_for_upper_bound() -> None:
    values = np.array([5.0, 1, 5, 2, 2, 2, 5])
    assert sustained_best(values, 3, "<=") == 2.0


def test_sustained_best_uses_whole_short_window() -> None:
    assert sustained_best(np.array([170.0, 172.0]), 3, ">=") == 170.0


def test_sustained_best_skips_windows_with_nan() -> None:
    values = np.array([np.nan, 179.0, np.nan, 160, 161, 162])
    assert sustained_best(values, 2, ">=") == 161.0
    assert np.isnan(sustained_best(np.array([np.nan, 1.0, np.nan]), 2, ">="))
    assert np.isnan(sustained_best(np.array([]), 2, ">="))


# --- Verdict et raisons -------------------------------------------------------


def test_missing_measure_gives_undetermined_verdict() -> None:
    criterion = by_id("isf_dip_depth")
    metrics = pd.DataFrame({criterion.measurement.metric: np.full(N_FRAMES, np.nan)})
    verdict = judge_single(criterion, metrics)

    assert verdict.verdict == Verdict.UNDETERMINED
    assert [r.outcome for r in verdict.unmeasured] == [Outcome.UNMEASURED]
    assert "non mesurable" in verdict.results[0].reason


def test_failure_wins_over_missing_measure() -> None:
    depth, lockout = by_id("isf_dip_depth"), by_id("isf_dip_lockout")
    unmeasured = evaluate_criterion(depth, np.full(N_FRAMES, np.nan), REP, FPS_HZ)
    failed = evaluate_criterion(lockout, np.full(N_FRAMES, 120.0), REP, FPS_HZ)
    assert combine([*unmeasured, *failed]) == Verdict.REFUSED


def test_no_counted_criterion_gives_undetermined() -> None:
    assert combine([]) == Verdict.UNDETERMINED


def test_explain_cites_moment_measure_and_threshold() -> None:
    reason = explain(by_id("isf_dip_depth"), RepMoment.FLEXED, 0.123, Outcome.PASSED)
    assert reason == (
        "bas du dip : épaule sous le coude 0,12 bras, conforme (seuil ≥ 0 bras)"
    )
    reason = explain(by_id("isf_pullup_top"), RepMoment.FLEXED, -0.2, Outcome.FAILED)
    assert reason == (
        "haut de la traction : menton au-dessus de la barre -0,20 bras, "
        "non conforme (seuil ≥ -0,05 bras)"
    )


def test_format_quantity() -> None:
    assert format_quantity(172.34, "deg") == "172,3°"
    assert format_quantity(165.0, "deg", 0) == "165°"
    assert format_quantity(0.5, "ratio") == "0,50 bras"


def test_verdicts_table_has_source_of_each_result() -> None:
    criterion = by_id("isf_dip_lockout")
    moments = set(moments_for(criterion.phases, criterion.exercise))
    verdict = judge_single(criterion, metric_series(criterion, passing_moments=moments))
    table = verdicts_table([verdict])

    assert list(table["moment"]) == ["start_hold", "end_hold"]
    assert (table["source_id"] == "isf-technical-rules-v6-1").all()
    assert (table["level"] == "regle").all()
    assert table["source_url"].str.startswith("https://").all()
    assert isinstance(verdict.results[0], CriterionResult)


# --- Enchaînement complet sur un squelette synthétique ------------------------


def judge_synthetic_dips(bottom_deg: float, federation: Federation):
    keypoints = dip_keypoints(rep_set(n_reps=3, bottom_deg=bottom_deg))
    analysis = analyze_reps(compute_joint_angles(keypoints), Exercise.DIP)
    return judge_set(analysis, keypoints, Exercise.DIP, federation)


@pytest.mark.parametrize("federation", list(Federation))
def test_judge_set_accepts_deep_dips(federation: Federation) -> None:
    # Coude à 80° : l'épaule passe sous le coude, le bras sous l'horizontale.
    verdicts = judge_synthetic_dips(80.0, federation)
    assert [v.verdict for v in verdicts] == [Verdict.VALID] * 3


@pytest.mark.parametrize("federation", list(Federation))
def test_judge_set_refuses_shallow_dips(federation: Federation) -> None:
    # Coude à 105° : l'épaule reste au-dessus du coude.
    verdicts = judge_synthetic_dips(105.0, federation)
    assert [v.verdict for v in verdicts] == [Verdict.REFUSED] * 3
    refused_ids = {r.criterion.id for v in verdicts for r in v.refusals}
    assert refused_ids == {f"{federation.value.lower()}_dip_depth"}


def test_judge_set_rejects_mismatched_tables() -> None:
    keypoints = dip_keypoints(rep_set(n_reps=1))
    analysis = analyze_reps(compute_joint_angles(keypoints), Exercise.DIP)
    with pytest.raises(ValueError, match="même vidéo"):
        judge_set(analysis, keypoints.iloc[:-1], Exercise.DIP, Federation.ISF)
