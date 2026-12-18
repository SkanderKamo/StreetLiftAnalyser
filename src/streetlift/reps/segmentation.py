"""Découpage d'une courbe d'angle du coude en répétitions et en phases.

Dip et traction ont la même forme sur le coude : coude tendu, flexion, coude
plié, extension. Le découpage est donc commun ; seuls les noms des phases
changent (voir `PHASE_LABELS`).

Une répétition est comptée quand le coude part d'un sommet, descend d'au
moins `min_amplitude_deg` et remonte près du sommet de départ sans rechuter
en chemin. Ce n'est pas un jugement de validité : une répétition comptée
peut être refusée par le moteur de règles (étape 5).
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Final

import numpy as np
from scipy.signal import find_peaks

from streetlift.reps.smoothing import finite_segments
from streetlift.rules.knowledge import Exercise

# Seuils calibrés sur les deux dips du propriétaire (voir PLAN.md, étape 4).
# Une répétition y fait 90 à 105° d'amplitude au coude ; les flexions de mise
# en place sur les barres 45 à 50°.
MIN_AMPLITUDE_DEG: Final = 60.0
# Durée minimale entre deux points bas, pour ne pas couper une répétition en
# deux sur une hésitation.
MIN_REP_INTERVAL_S: Final = 0.8
# La remontée doit revenir à 15 % de l'amplitude du sommet de départ...
RECOVERY_FRACTION: Final = 0.15
# ... sans que le coude ne se replie de plus de 15° en route. Mesuré : moins
# de 1° sur les vraies répétitions, 31 à 40° quand le pratiquant descend puis
# quitte les barres.
MAX_RELAPSE_DEG: Final = 15.0
# Largeur des zones « sommet » et « point bas », en part de l'amplitude.
PLATEAU_FRACTION: Final = 0.1


class ElbowPhase(StrEnum):
    """Phase d'une répétition, décrite par le mouvement du coude."""

    EXTENDED = "extended"
    FLEXING = "flexing"
    FLEXED = "flexed"
    EXTENDING = "extending"


PHASE_LABELS: Final[dict[Exercise, dict[ElbowPhase, str]]] = {
    Exercise.DIP: {
        ElbowPhase.EXTENDED: "lockout",
        ElbowPhase.FLEXING: "descent",
        ElbowPhase.FLEXED: "bottom",
        ElbowPhase.EXTENDING: "ascent",
    },
    Exercise.PULLUP: {
        ElbowPhase.EXTENDED: "hang",
        ElbowPhase.FLEXING: "ascent",
        ElbowPhase.FLEXED: "top",
        ElbowPhase.EXTENDING: "descent",
    },
}


@dataclass(frozen=True)
class Rep:
    """Une répétition, repérée par des indices d'image (bornes incluses).

    Phases : coude tendu de `start` à `flexing_start - 1`, flexion jusqu'à
    `flexed_start - 1`, coude plié jusqu'à `flexed_end`, extension jusqu'à
    `extended_again - 1`, puis coude tendu de `extended_again` à `end`.
    La tenue finale (`extended_again` à `end`) est aussi la tenue de départ
    de la répétition suivante quand elles s'enchaînent.
    """

    start: int
    flexing_start: int
    flexed_start: int
    lowest: int
    flexed_end: int
    extended_again: int
    end: int
    top_angle_deg: float
    lowest_angle_deg: float

    @property
    def amplitude_deg(self) -> float:
        """Amplitude du coude entre le sommet de départ et le point bas."""
        return self.top_angle_deg - self.lowest_angle_deg


@dataclass(frozen=True)
class RepDetectionSettings:
    """Réglages de `detect_reps` ; les valeurs par défaut sont documentées en tête."""

    min_amplitude_deg: float = MIN_AMPLITUDE_DEG
    min_rep_interval_s: float = MIN_REP_INTERVAL_S
    recovery_fraction: float = RECOVERY_FRACTION
    max_relapse_deg: float = MAX_RELAPSE_DEG
    plateau_fraction: float = PLATEAU_FRACTION


def _run_bound(mask: np.ndarray, index: int, step: int, limit: int) -> int:
    """Étend un intervalle depuis `index` (pas `step`) tant que `mask` est vrai.

    S'arrête au plus tard sur `limit`, qui est inclus.
    """
    while index != limit and mask[index + step]:
        index += step
    return index


def _find_recovery(
    angle: np.ndarray, lowest: int, stop: int, target_deg: float, max_relapse_deg: float
) -> int | None:
    """Renvoie la première image après `lowest` où le coude atteint `target_deg`.

    Renvoie `None` si le coude se replie de plus de `max_relapse_deg` sous le
    plus haut atteint depuis le point bas, ou s'il n'y arrive pas avant `stop`.
    """
    highest = angle[lowest]
    for index in range(lowest, stop):
        value = angle[index]
        if value >= target_deg:
            return index
        highest = max(highest, value)
        if highest - value > max_relapse_deg:
            return None
    return None


def _hold_end(angle: np.ndarray, start: int, stop: int, max_relapse_deg: float) -> int:
    """Renvoie la dernière image de la tenue qui commence à `start`.

    La tenue s'arrête avant `stop` ou dès que le coude se replie de plus de
    `max_relapse_deg` sous le plus haut atteint.
    """
    highest = angle[start]
    for index in range(start, stop):
        highest = max(highest, angle[index])
        if highest - angle[index] > max_relapse_deg:
            return index - 1
    return stop - 1


def _detect_in_segment(
    angle: np.ndarray, offset: int, fps_hz: float, settings: RepDetectionSettings
) -> list[Rep]:
    """Détecte les répétitions dans un morceau de courbe sans NaN."""
    lows, _ = find_peaks(
        -angle,
        prominence=settings.min_amplitude_deg,
        distance=max(1, round(settings.min_rep_interval_s * fps_hz)),
    )
    reps: list[Rep] = []
    for i, lowest in enumerate(lows):
        previous_low = lows[i - 1] if i > 0 else 0
        next_low = lows[i + 1] if i + 1 < len(lows) else len(angle)
        # Sommet de départ : le plus haut depuis le point bas précédent. La
        # proéminence garantit déjà une amplitude d'au moins `min_amplitude_deg`.
        top = previous_low + int(np.argmax(angle[previous_low : lowest + 1]))
        top_deg, lowest_deg = float(angle[top]), float(angle[lowest])
        amplitude = top_deg - lowest_deg

        recovery = _find_recovery(
            angle,
            lowest,
            next_low,
            top_deg - settings.recovery_fraction * amplitude,
            settings.max_relapse_deg,
        )
        if recovery is None:
            continue
        hold_stop = _hold_end(angle, recovery, next_low, settings.max_relapse_deg) + 1
        end_top_deg = float(np.max(angle[recovery:hold_stop]))

        band = settings.plateau_fraction * amplitude
        near_start_top = angle >= top_deg - band
        near_bottom = angle <= lowest_deg + band
        near_end_top = angle >= end_top_deg - band

        start = _run_bound(near_start_top, top, -1, previous_low)
        flexing_start = top + int(np.flatnonzero(near_start_top[top:lowest])[-1]) + 1
        flexed_start = _run_bound(near_bottom, lowest, -1, flexing_start)
        flexed_end = _run_bound(near_bottom, lowest, 1, hold_stop - 1)
        extended_again = (
            flexed_end
            + 1
            + int(np.flatnonzero(near_end_top[flexed_end + 1 : hold_stop])[0])
        )
        end = _run_bound(near_end_top, extended_again, 1, hold_stop - 1)

        reps.append(
            Rep(
                start=offset + start,
                flexing_start=offset + flexing_start,
                flexed_start=offset + flexed_start,
                lowest=offset + int(lowest),
                flexed_end=offset + flexed_end,
                extended_again=offset + extended_again,
                end=offset + end,
                top_angle_deg=top_deg,
                lowest_angle_deg=lowest_deg,
            )
        )
    return reps


def detect_reps(
    elbow_angle_deg: np.ndarray,
    fps_hz: float,
    settings: RepDetectionSettings | None = None,
) -> list[Rep]:
    """Détecte les répétitions sur une courbe du coude déjà lissée.

    Une répétition ne traverse jamais un trou de détection (NaN) : chaque
    morceau continu est traité à part.
    """
    settings = settings or RepDetectionSettings()
    angle = np.asarray(elbow_angle_deg, dtype=float)
    reps: list[Rep] = []
    for segment in finite_segments(angle):
        reps.extend(_detect_in_segment(angle[segment], segment.start, fps_hz, settings))
    return reps
