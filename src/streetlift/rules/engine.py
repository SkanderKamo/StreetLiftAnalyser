"""Jugement de chaque répétition selon les critères d'un règlement.

Pour chaque critère, la mesure est calculée image par image, lissée, puis
jugée sur chaque tenue concernée (voir `windows`). On retient la meilleure
valeur tenue au moins `MIN_HOLD_S` : un critère est rempli s'il est atteint
à un moment de la tenue, pas seulement sur une image isolée.

Verdict d'une répétition :

- `refused` si un critère compté n'est pas rempli ;
- `undetermined` sinon, si une mesure est impossible (point non détecté) :
  on ne refuse pas une répétition faute de mesure ;
- `valid` si tous les critères comptés sont remplis.

Les critères `advisory` donnent des avertissements, sans toucher au verdict.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view

from streetlift.reps.analysis import RepAnalysis
from streetlift.reps.segmentation import Rep
from streetlift.reps.smoothing import smooth_curve
from streetlift.rules.knowledge import (
    Exercise,
    Federation,
    RuleCriterion,
    filter_criteria,
    load_criteria,
)
from streetlift.rules.metrics import METRICS, compute_metrics
from streetlift.rules.windows import (
    MOMENT_LABELS,
    RepMoment,
    moment_frames,
    moments_for,
)

# Durée minimale pendant laquelle la valeur retenue doit tenir. Choix du
# projet : une image isolée (pic de détection) ne suffit pas à valider.
MIN_HOLD_S: Final = 0.1

_COMPARISON_SYMBOLS: Final = {">=": "≥", ">": ">", "<=": "≤", "<": "<"}


class Outcome(StrEnum):
    """Résultat d'un critère sur une tenue."""

    PASSED = "passed"
    FAILED = "failed"
    UNMEASURED = "unmeasured"


class Verdict(StrEnum):
    """Verdict d'une répétition."""

    VALID = "valid"
    REFUSED = "refused"
    UNDETERMINED = "undetermined"


VERDICT_LABELS: Final = {
    Verdict.VALID: "valide",
    Verdict.REFUSED: "refusée",
    Verdict.UNDETERMINED: "indéterminée",
}


@dataclass(frozen=True)
class CriterionResult:
    """Résultat d'un critère sur une tenue d'une répétition."""

    criterion: RuleCriterion
    moment: RepMoment
    value: float
    outcome: Outcome
    reason: str

    @property
    def counts(self) -> bool:
        """Indique si le résultat compte dans le verdict (critère non `advisory`)."""
        return not self.criterion.advisory


@dataclass(frozen=True)
class RepVerdict:
    """Verdict d'une répétition (numérotée à partir de 1), avec ses raisons."""

    rep: int
    verdict: Verdict
    results: tuple[CriterionResult, ...]

    @property
    def refusals(self) -> list[CriterionResult]:
        """Critères comptés non remplis : raisons du refus."""
        return [r for r in self.results if r.counts and r.outcome == Outcome.FAILED]

    @property
    def warnings(self) -> list[CriterionResult]:
        """Critères indicatifs non remplis."""
        return [r for r in self.results if not r.counts and r.outcome == Outcome.FAILED]

    @property
    def unmeasured(self) -> list[CriterionResult]:
        """Critères comptés qui n'ont pas pu être mesurés."""
        return [r for r in self.results if r.counts and r.outcome == Outcome.UNMEASURED]


def sustained_best(values: np.ndarray, min_frames: int, comparison: str) -> float:
    """Meilleure valeur tenue sur `min_frames` images consécutives au moins.

    Pour un seuil minimal (`>=`, `>`), c'est le plus grand des minimums sur
    chaque fenêtre glissante ; pour un seuil maximal, l'inverse. Une fenêtre
    plus courte que `min_frames` est prise en entier. Renvoie NaN si aucune
    fenêtre n'est entièrement mesurée.
    """
    values = np.asarray(values, dtype=float)
    if values.size == 0:
        return np.nan
    windows = sliding_window_view(values, min(max(1, min_frames), values.size))
    windows = windows[np.isfinite(windows).all(axis=1)]
    if windows.size == 0:
        return np.nan
    if comparison in (">=", ">"):
        return float(windows.min(axis=1).max())
    return float(windows.max(axis=1).min())


def _format_number(value: float, decimals: int) -> str:
    """Nombre à la française : virgule décimale."""
    return f"{value:.{decimals}f}".replace(".", ",")


def format_quantity(value: float, unit: str, decimals: int | None = None) -> str:
    """Met en forme une mesure : `172,3°` ou `0,12 bras`."""
    if decimals is None:
        decimals = 1 if unit == "deg" else 2
    number = _format_number(value, decimals)
    return f"{number}°" if unit == "deg" else f"{number} bras"


def _threshold_text(criterion: RuleCriterion) -> str:
    measurement = criterion.measurement
    threshold = format_quantity(
        measurement.threshold,
        measurement.unit,
        0 if float(measurement.threshold).is_integer() else 2,
    )
    return f"seuil {_COMPARISON_SYMBOLS[measurement.comparison]} {threshold}"


def explain(
    criterion: RuleCriterion,
    moment: RepMoment,
    value: float,
    outcome: Outcome,
) -> str:
    """Rédige la raison d'un résultat, en une phrase."""
    moment_label = MOMENT_LABELS[criterion.exercise][moment]
    metric_label = METRICS[criterion.measurement.metric].label
    if outcome == Outcome.UNMEASURED:
        return f"{moment_label} : {metric_label} non mesurable (point non détecté)"
    quantity = format_quantity(value, criterion.measurement.unit)
    verdict = "conforme" if outcome == Outcome.PASSED else "non conforme"
    return (
        f"{moment_label} : {metric_label} {quantity}, {verdict} "
        f"({_threshold_text(criterion)})"
    )


def evaluate_criterion(
    criterion: RuleCriterion,
    values: np.ndarray,
    rep: Rep,
    fps_hz: float,
) -> list[CriterionResult]:
    """Juge un critère sur chacune de ses tenues dans la répétition.

    `values` est la mesure du critère, lissée, sur toute la série.
    """
    min_frames = max(1, round(MIN_HOLD_S * fps_hz))
    measurement = criterion.measurement
    results = []
    for moment in moments_for(criterion.phases, criterion.exercise):
        window = np.asarray(values, dtype=float)[moment_frames(rep, moment)]
        value = sustained_best(window, min_frames, measurement.comparison)
        if np.isnan(value):
            outcome = Outcome.UNMEASURED
        elif measurement.accepts(value):
            outcome = Outcome.PASSED
        else:
            outcome = Outcome.FAILED
        results.append(
            CriterionResult(
                criterion=criterion,
                moment=moment,
                value=value,
                outcome=outcome,
                reason=explain(criterion, moment, value, outcome),
            )
        )
    return results


def combine(results: Iterable[CriterionResult]) -> Verdict:
    """Déduit le verdict d'une répétition des résultats de ses critères."""
    counted = [result for result in results if result.counts]
    if any(result.outcome == Outcome.FAILED for result in counted):
        return Verdict.REFUSED
    if not counted or any(r.outcome == Outcome.UNMEASURED for r in counted):
        return Verdict.UNDETERMINED
    return Verdict.VALID


def judge_rep(
    number: int,
    rep: Rep,
    criteria: Iterable[RuleCriterion],
    metrics: pd.DataFrame,
    fps_hz: float,
) -> RepVerdict:
    """Juge une répétition ; `metrics` a une colonne lissée par mesure."""
    results = tuple(
        result
        for criterion in criteria
        for result in evaluate_criterion(
            criterion,
            metrics[criterion.measurement.metric].to_numpy(dtype=float),
            rep,
            fps_hz,
        )
    )
    return RepVerdict(rep=number, verdict=combine(results), results=results)


def smoothed_metrics(
    keypoints: pd.DataFrame, side: str, names: list[str], fps_hz: float
) -> pd.DataFrame:
    """Calcule les mesures demandées, côté `side`, et les lisse comme le coude."""
    metrics = compute_metrics(keypoints, side, names)
    return metrics.apply(
        lambda column: smooth_curve(column.to_numpy(dtype=float), fps_hz)
    )


def judge_set(
    analysis: RepAnalysis,
    keypoints: pd.DataFrame,
    exercise: Exercise,
    federation: Federation,
    criteria: Iterable[RuleCriterion] | None = None,
) -> list[RepVerdict]:
    """Juge chaque répétition d'une série selon le règlement d'une fédération.

    `analysis` vient de `streetlift.reps.analyze_reps` ; `keypoints` est le
    tableau de points de la même vidéo (une ligne par image). Les mesures
    sont prises du côté choisi pour le découpage, le mieux vu par la caméra.
    """
    if len(keypoints) != len(analysis.frames):
        raise ValueError(
            f"{len(keypoints)} images de points pour {len(analysis.frames)} "
            "images d'angles : les deux tableaux doivent venir de la même vidéo."
        )
    selected = filter_criteria(
        load_criteria() if criteria is None else criteria,
        exercise=exercise,
        federation=federation,
    )
    if not selected:
        raise ValueError(f"aucun critère pour {exercise} ({federation})")
    names = sorted({criterion.measurement.metric for criterion in selected})
    metrics = smoothed_metrics(
        keypoints.reset_index(drop=True), analysis.side, names, analysis.fps_hz
    )
    return [
        judge_rep(number, rep, selected, metrics, analysis.fps_hz)
        for number, rep in enumerate(analysis.reps, start=1)
    ]


def verdicts_table(verdicts: Iterable[RepVerdict]) -> pd.DataFrame:
    """Une ligne par répétition, critère et tenue, avec la source du critère."""
    rows = [
        {
            "rep": verdict.rep,
            "verdict": verdict.verdict.value,
            "federation": result.criterion.federation.value,
            "criterion_id": result.criterion.id,
            "moment": result.moment.value,
            "metric": result.criterion.measurement.metric,
            "value": result.value,
            "comparison": result.criterion.measurement.comparison,
            "threshold": result.criterion.measurement.threshold,
            "outcome": result.outcome.value,
            "advisory": result.criterion.advisory,
            "reason": result.reason,
            "level": result.criterion.level.value,
            "status": result.criterion.status.value,
            "source_id": result.criterion.source.id,
            "source_section": result.criterion.source.section,
            "source_url": str(result.criterion.source.url),
        }
        for verdict in verdicts
        for result in verdict.results
    ]
    return pd.DataFrame(rows)
