"""Lissage des courbes d'angles et choix du côté le mieux vu par la caméra.

Les trous longs laissés par l'extraction (NaN) ne sont jamais comblés : chaque
morceau continu est lissé séparément, pour ne pas inventer de mouvement.
"""

from typing import Final

import numpy as np
import pandas as pd
from scipy.ndimage import median_filter
from scipy.signal import butter, filtfilt

from streetlift.pose.angles import SIDES

# Filtre médian : enlève les pics isolés (bras caché, point mal placé sur
# quelques images) sans arrondir les sommets comme le ferait une moyenne.
DESPIKE_WINDOW_S: Final = 0.2
# Passe-bas de Butterworth sans déphasage (aller-retour) : une répétition dure
# de 1 à 4 s, soit des fréquences sous 1 Hz ; 3 Hz garde la forme de la
# courbe et enlève le tremblement image par image de la détection.
LOWPASS_CUTOFF_HZ: Final = 3.0
LOWPASS_ORDER: Final = 2


def frame_rate_hz(time_s: pd.Series | np.ndarray) -> float:
    """Estime la fréquence d'images à partir des instants de chaque image.

    On divise le nombre d'images par la durée totale plutôt que de prendre le
    pas médian : des instants arrondis (au centième à 60 images/s, par
    exemple) feraient alterner les pas et fausseraient la médiane.
    """
    times = np.asarray(time_s, dtype=float)
    frames = np.flatnonzero(np.isfinite(times))
    if frames.size < 2 or times[frames[-1]] <= times[frames[0]]:
        raise ValueError("Impossible d'estimer la fréquence : moins de deux instants.")
    return float((frames[-1] - frames[0]) / (times[frames[-1]] - times[frames[0]]))


def finite_segments(values: np.ndarray) -> list[slice]:
    """Renvoie les morceaux continus sans NaN, sous forme de `slice`."""
    finite = np.isfinite(np.asarray(values, dtype=float))
    edges = np.diff(np.concatenate(([0], finite.astype(int), [0])))
    starts = np.flatnonzero(edges == 1)
    stops = np.flatnonzero(edges == -1)
    return [slice(int(a), int(b)) for a, b in zip(starts, stops, strict=True)]


def smooth_curve(
    values: np.ndarray,
    fps_hz: float,
    *,
    cutoff_hz: float = LOWPASS_CUTOFF_HZ,
    despike_window_s: float = DESPIKE_WINDOW_S,
) -> np.ndarray:
    """Lisse une courbe : filtre médian, puis passe-bas sans déphasage.

    Sert aux angles comme aux autres mesures image par image (ratios des
    critères de règlement). Les NaN restent NaN. Un morceau trop court pour
    le passe-bas n'a que le filtre médian.
    """
    if not 0 < cutoff_hz < fps_hz / 2:
        raise ValueError(
            f"Fréquence de coupure {cutoff_hz} Hz hors de ]0, {fps_hz / 2}[ Hz."
        )
    raw = np.asarray(values, dtype=float)
    smoothed = np.full_like(raw, np.nan)
    window = max(1, round(despike_window_s * fps_hz)) | 1  # longueur impaire
    b, a = butter(LOWPASS_ORDER, cutoff_hz / (fps_hz / 2))
    pad_len = 3 * max(len(a), len(b))
    for segment in finite_segments(raw):
        values = median_filter(raw[segment], size=window, mode="nearest")
        if values.size > pad_len:
            values = filtfilt(b, a, values)
        smoothed[segment] = values
    return smoothed


def roughness_deg(angle_deg: np.ndarray) -> float:
    """Mesure le bruit d'une courbe : médiane de |différence seconde|, en degrés.

    Une courbe propre varie doucement d'une image à l'autre ; un point mal
    détecté saute. Renvoie NaN si la courbe a moins de trois valeurs suivies.
    """
    second_diff = np.diff(np.asarray(angle_deg, dtype=float), n=2)
    second_diff = second_diff[np.isfinite(second_diff)]
    return float(np.median(np.abs(second_diff))) if second_diff.size else np.nan


def select_visible_side(angles: pd.DataFrame, joint: str = "elbow") -> str:
    """Choisit le côté (`left` ou `right`) le mieux vu par la caméra.

    De profil, le bras caché derrière le corps est détecté avec beaucoup de
    bruit. Le score est le bruit de la courbe divisé par la part d'images où
    elle est définie : le plus petit gagne.
    """
    scores: dict[str, float] = {}
    for side in SIDES:
        column = f"{side}_{joint}_angle_deg"
        if column not in angles:
            continue
        values = angles[column].to_numpy(dtype=float)
        valid_fraction = np.isfinite(values).mean() if values.size else 0.0
        rough = roughness_deg(values)
        if valid_fraction > 0 and np.isfinite(rough):
            scores[side] = rough / valid_fraction
    if not scores:
        raise ValueError(f"Aucune courbe exploitable pour l'articulation « {joint} ».")
    return min(scores, key=scores.__getitem__)
