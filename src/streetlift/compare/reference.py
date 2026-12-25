"""Profils de référence : angles d'un essai de compétition d'athlète.

Un clip `retained` de `data/reference/clips.yaml` désigne un essai filmé de
profil dans une vidéo publique. Le propriétaire en garde une copie locale
(hors Git) ; la pose en est extraite, puis on ne garde que la fenêtre de
l'essai, découpée en répétition et en phases et jugée par le moteur de
règles. Seuls des tableaux de nombres sont versionnés, dans
`data/reference/<id du clip>/`, avec `source.yaml` qui reprend la source du
catalogue et décrit l'extraction.

Les fonctions de calcul sont pures ; la lecture et l'écriture des dossiers
de référence sont regroupées en fin de module.
"""

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Literal

import numpy as np
import pandas as pd
import yaml
from pydantic import BaseModel, ConfigDict, Field

from streetlift.compare.clips import ROOT_DIR, Clip
from streetlift.csv_io import write_csv
from streetlift.pose.angles import SIDES, compute_joint_angles
from streetlift.pose.keypoints import fill_short_gaps, visible_frames_mask
from streetlift.reps.analysis import RepAnalysis, analyze_reps
from streetlift.rules.engine import RepVerdict, Verdict, judge_set, verdicts_table
from streetlift.rules.knowledge import Federation

REFERENCE_DIR: Final = ROOT_DIR / "data" / "reference"
SOURCE_FILE_NAME: Final = "source.yaml"

# Points gardés dans `keypoints.csv` : ceux des angles et des critères de
# règlement (voir `knowledge/metrics.md`). Le reste du squelette n'est pas
# utilisé et alourdirait le dépôt.
KEPT_POINTS: Final = (
    *(
        f"{side}_{joint}"
        for side in SIDES
        for joint in ("shoulder", "elbow", "wrist", "hip", "knee")
    ),
    "head",
    "nose",
    "neck",
)

# Part minimale des images de la fenêtre où une piste doit être détectée
# pour pouvoir être l'athlète.
MIN_WINDOW_VISIBLE_RATIO: Final = 0.5
# Taille minimale d'une piste candidate, en part de la plus grande : filmé de
# près, l'athlète est l'une des plus grandes silhouettes de l'image. Les
# spectateurs du fond, petits et mal détectés, ont des coudes bruités qui
# simulent de grandes amplitudes.
MIN_RELATIVE_HEIGHT: Final = 0.6
# Amplitude du coude mesurée entre ces centiles, pour qu'un pic de détection
# isolé ne fasse pas passer un spectateur pour l'athlète.
ELBOW_RANGE_PERCENTILES: Final = (10.0, 90.0)
# Écart toléré entre la fin de l'essai et la fin de la vidéo locale, en
# secondes : la durée lue sur les points peut être un peu plus courte.
VIDEO_END_TOLERANCE_S: Final = 0.5
# Trous de détection comblés dans la fenêtre de l'essai, en secondes. C'est
# la limite de Sports2D (10 images) sur une vidéo à 30 images/s ; les
# enregistrements à 60 images/s ont des trous de 0,25 s au point bas, quand
# la tête passe devant les mains, qui coupaient la répétition en deux.
MAX_FILLED_GAP_S: Final = 0.35


def video_window_s(
    clip: Clip, video_duration_s: float, offset_s: float = 0.0
) -> tuple[float, float]:
    """Fenêtre de l'essai dans la vidéo locale, en secondes.

    `offset_s` est l'instant de la vidéo source où commence la copie locale :
    0 si le propriétaire a gardé la vidéo entière, l'instant de coupe s'il
    n'en a gardé qu'un extrait.
    """
    if clip.start_s is None or clip.end_s is None:
        raise ValueError(f"{clip.id} : moment de l'essai inconnu (start_s, end_s)")
    start_s = clip.start_s - offset_s
    end_s = clip.end_s - offset_s
    if start_s < 0:
        raise ValueError(
            f"{clip.id} : l'extrait commence à {offset_s:g} s, après le début de "
            f"l'essai ({clip.start_s:g} s)"
        )
    if end_s > video_duration_s + VIDEO_END_TOLERANCE_S:
        raise ValueError(
            f"{clip.id} : la vidéo locale dure {video_duration_s:.1f} s et "
            f"l'essai finit à {end_s:.1f} s. Si c'est un extrait, indique "
            "l'instant de la vidéo source où il commence (offset)."
        )
    return start_s, end_s


def trim_to_window(table: pd.DataFrame, start_s: float, end_s: float) -> pd.DataFrame:
    """Garde les images de la fenêtre [start_s, end_s], temps et images remis à 0."""
    time_s = table["time_s"].to_numpy(dtype=float)
    window = table[(time_s >= start_s) & (time_s <= end_s)].copy()
    window["time_s"] = window["time_s"] - start_s
    if "frame" in window and len(window):
        window["frame"] = window["frame"] - window["frame"].iloc[0]
    return window.reset_index(drop=True)


def elbow_range_deg(keypoints: pd.DataFrame) -> float:
    """Amplitude robuste du coude, du côté où elle est la plus grande.

    Renvoie NaN si le coude n'est mesurable d'aucun côté.
    """
    angles = compute_joint_angles(keypoints)
    ranges = []
    for side in SIDES:
        values = angles[f"{side}_elbow_angle_deg"].to_numpy(dtype=float)
        values = values[np.isfinite(values)]
        if values.size:
            low, high = np.percentile(values, ELBOW_RANGE_PERCENTILES)
            ranges.append(high - low)
    return max(ranges) if ranges else np.nan


def body_height_px(keypoints: pd.DataFrame) -> float:
    """Hauteur médiane de la silhouette : écart vertical entre ses points extrêmes.

    Renvoie NaN si aucune image n'a de point détecté.
    """
    ys = keypoints[[c for c in keypoints.columns if c.endswith("_y_px")]]
    return float((ys.max(axis=1) - ys.min(axis=1)).median())


def select_athlete_track(
    tracks: Sequence[pd.DataFrame], start_s: float, end_s: float
) -> int:
    """Renvoie l'indice de la piste de l'athlète pendant l'essai.

    En compétition, arbitres, chargeurs et public restent dans l'image aussi
    longtemps que l'athlète : la piste la plus longue n'est pas forcément la
    sienne. Les candidates sont les pistes détectées sur au moins
    `MIN_WINDOW_VISIBLE_RATIO` de la fenêtre et dont la silhouette atteint
    `MIN_RELATIVE_HEIGHT` de la plus grande. Parmi elles, on prend celle dont
    le coude bouge le plus : seul l'athlète plie et tend les bras d'environ
    90°, l'arbitre au premier plan reste immobile.
    """
    candidates: dict[int, tuple[float, float]] = {}
    for index, track in enumerate(tracks):
        window = trim_to_window(track, start_s, end_s)
        if window.empty:
            continue
        if visible_frames_mask(window).mean() < MIN_WINDOW_VISIBLE_RATIO:
            continue
        height_px = body_height_px(window)
        elbow_deg = elbow_range_deg(window)
        if np.isfinite(height_px) and np.isfinite(elbow_deg):
            candidates[index] = (height_px, elbow_deg)
    if not candidates:
        raise ValueError(
            "aucune piste détectée sur au moins "
            f"{MIN_WINDOW_VISIBLE_RATIO:.0%} de la fenêtre de l'essai"
        )
    tallest_px = max(height_px for height_px, _ in candidates.values())
    large = {
        index: elbow_deg
        for index, (height_px, elbow_deg) in candidates.items()
        if height_px >= MIN_RELATIVE_HEIGHT * tallest_px
    }
    return max(large, key=large.__getitem__)


def keep_points(keypoints: pd.DataFrame) -> pd.DataFrame:
    """Garde `frame`, `time_s` et les coordonnées des points de `KEPT_POINTS`."""
    columns = [c for c in ("frame", "time_s") if c in keypoints]
    for point in KEPT_POINTS:
        columns += [
            c for c in (f"{point}_x_px", f"{point}_y_px") if c in keypoints.columns
        ]
    return keypoints[columns].reset_index(drop=True)


@dataclass(frozen=True)
class ReferenceAttempt:
    """Essai d'un athlète extrait d'une vidéo : points, angles, phases, verdicts."""

    clip: Clip
    track: int
    n_tracks: int
    visible_ratio: float
    keypoints: pd.DataFrame
    angles: pd.DataFrame
    analysis: RepAnalysis
    verdicts: dict[Federation, list[RepVerdict]]


def build_attempt(
    tracks: Sequence[pd.DataFrame], clip: Clip, start_s: float, end_s: float
) -> ReferenceAttempt:
    """Isole l'athlète et la fenêtre de l'essai, puis découpe et juge l'essai.

    `tracks` sont les pistes de toutes les personnes détectées dans la vidéo
    locale ; `start_s` et `end_s` la fenêtre de l'essai dans cette vidéo
    (voir `video_window_s`).
    """
    track = select_athlete_track(tracks, start_s, end_s)
    keypoints = fill_short_gaps(
        keep_points(trim_to_window(tracks[track], start_s, end_s)), MAX_FILLED_GAP_S
    )
    angles = compute_joint_angles(keypoints)
    analysis = analyze_reps(angles, clip.exercise)
    verdicts = {
        federation: judge_set(analysis, keypoints, clip.exercise, federation)
        for federation in Federation
    }
    return ReferenceAttempt(
        clip=clip,
        track=track,
        n_tracks=len(tracks),
        visible_ratio=float(visible_frames_mask(keypoints).mean()),
        keypoints=keypoints,
        angles=angles,
        analysis=analysis,
        verdicts=verdicts,
    )


def attempt_problems(attempt: ReferenceAttempt) -> list[str]:
    """Liste ce qui empêche de prendre l'essai comme référence, ou rien.

    Un essai de compétition est une seule répétition, jugée valide par les
    arbitres : une autre détection ou un autre verdict signale une erreur
    de pose, de fenêtre ou de piste à vérifier sur la vidéo annotée.
    """
    problems = []
    n_reps = len(attempt.analysis.reps)
    if n_reps != 1:
        problems.append(f"{n_reps} répétition(s) détectée(s) au lieu d'une")
    for federation, verdicts in attempt.verdicts.items():
        for verdict in verdicts:
            if verdict.verdict != Verdict.VALID:
                problems.append(
                    f"{federation.value} : répétition {verdict.rep} "
                    f"{verdict.verdict.value}"
                )
    return problems


class Extraction(BaseModel):
    """Conditions de l'extraction d'un essai de référence."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    extracted: dt.date
    offset_s: float = Field(ge=0)
    track: int = Field(ge=0)
    n_tracks: int = Field(ge=1)
    visible_ratio: float = Field(ge=0, le=1)
    side: Literal["left", "right"]
    fps_hz: float = Field(gt=0)
    n_frames: int = Field(ge=1)
    n_reps: int = Field(ge=0)
    verdicts: dict[Federation, list[Verdict]]
    problems: list[str] = Field(default_factory=list)


class ReferenceSource(BaseModel):
    """Contenu de `source.yaml` : la source du catalogue et l'extraction."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    clip: Clip
    extraction: Extraction


def source_record(
    attempt: ReferenceAttempt, extracted: dt.date, offset_s: float = 0.0
) -> ReferenceSource:
    """Construit les métadonnées `source.yaml` d'un essai extrait."""
    return ReferenceSource(
        clip=attempt.clip,
        extraction=Extraction(
            extracted=extracted,
            offset_s=offset_s,
            track=attempt.track,
            n_tracks=attempt.n_tracks,
            visible_ratio=round(attempt.visible_ratio, 3),
            side=attempt.analysis.side,
            fps_hz=round(attempt.analysis.fps_hz, 3),
            n_frames=len(attempt.keypoints),
            n_reps=len(attempt.analysis.reps),
            verdicts={
                federation: [verdict.verdict for verdict in verdicts]
                for federation, verdicts in attempt.verdicts.items()
            },
            problems=attempt_problems(attempt),
        ),
    )


# --- Lecture et écriture des dossiers de référence ---------------------------


def write_reference(
    attempt: ReferenceAttempt, source: ReferenceSource, directory: Path
) -> None:
    """Écrit les tableaux d'un essai et `source.yaml` dans `directory`."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    write_csv(attempt.keypoints, directory / "keypoints.csv")
    write_csv(attempt.angles, directory / "angles.csv")
    write_csv(attempt.analysis.frames, directory / "phases.csv")
    write_csv(attempt.analysis.summary, directory / "reps.csv")
    write_csv(
        pd.concat(
            [verdicts_table(verdicts) for verdicts in attempt.verdicts.values()],
            ignore_index=True,
        ),
        directory / "verdicts.csv",
    )
    text = yaml.safe_dump(
        source.model_dump(mode="json", exclude_none=True),
        allow_unicode=True,
        sort_keys=False,
        width=88,
    )
    (directory / SOURCE_FILE_NAME).write_text(text, encoding="utf-8")


def load_source(directory: Path) -> ReferenceSource:
    """Lit et valide le `source.yaml` d'un dossier de référence."""
    path = Path(directory) / SOURCE_FILE_NAME
    return ReferenceSource.model_validate(
        yaml.safe_load(path.read_text(encoding="utf-8"))
    )


def reference_directories(root: Path = REFERENCE_DIR) -> list[Path]:
    """Dossiers de référence de `root` : ceux qui contiennent un `source.yaml`."""
    return sorted(path.parent for path in Path(root).glob(f"*/{SOURCE_FILE_NAME}"))
