"""Contrôles des profils de référence versionnés dans `data/reference/`.

Ces tests lisent les données réelles produites par `streetlift-reference`
(aucune vidéo) : ils vérifient que chaque essai reste cohérent avec le
catalogue des clips et qu'il est bien découpé en une répétition complète.
"""

from pathlib import Path

import pandas as pd
import pytest

from streetlift.compare.clips import ClipStatus, load_catalog
from streetlift.compare.reference import (
    REFERENCE_DIR,
    load_source,
    reference_directories,
)
from streetlift.reps.segmentation import PHASE_LABELS

MIN_ATHLETES = 3
VIDEO_SUFFIXES = {".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm"}
TABLES = ("keypoints", "angles", "phases", "reps", "verdicts")

DIRECTORIES = reference_directories()
CATALOG = {clip.id: clip for clip in load_catalog().clips}


def test_reference_covers_enough_athletes() -> None:
    athletes = {load_source(directory).clip.athlete for directory in DIRECTORIES}
    assert len(athletes) >= MIN_ATHLETES, sorted(athletes)


def test_no_video_in_reference_dir() -> None:
    videos = [
        path
        for path in REFERENCE_DIR.rglob("*")
        if path.suffix.lower() in VIDEO_SUFFIXES
    ]
    assert videos == []


@pytest.mark.parametrize("directory", DIRECTORIES, ids=lambda path: path.name)
def test_source_matches_catalog(directory: Path) -> None:
    source = load_source(directory)
    clip = CATALOG[source.clip.id]
    assert directory.name == clip.id
    assert clip.status == ClipStatus.RETAINED
    for field in ("athlete", "exercise", "load_kg", "url", "date", "start_s", "end_s"):
        assert getattr(source.clip, field) == getattr(clip, field), field


@pytest.mark.parametrize("directory", DIRECTORIES, ids=lambda path: path.name)
def test_attempt_is_one_complete_rep(directory: Path) -> None:
    source = load_source(directory)
    # Un verdict du moteur différent de celui des arbitres reste noté dans
    # `problems` (seuils à la marge, voir README) ; la découpe doit tenir.
    assert source.extraction.n_reps == 1
    phases = pd.read_csv(directory / "phases.csv")
    assert len(phases) == source.extraction.n_frames
    labels = set(PHASE_LABELS[source.clip.exercise].values())
    assert set(phases["phase"].dropna()) == labels
    for name in TABLES:
        assert (directory / f"{name}.csv").is_file(), name
