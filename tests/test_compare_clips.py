import copy
from datetime import date
from pathlib import Path

import pytest
import yaml

from streetlift.compare.clips import (
    CLIPS_FILE,
    Clip,
    ClipCatalog,
    ClipCatalogError,
    ClipStatus,
    View,
    filter_clips,
    load_catalog,
    parse_catalog,
    raw_video_path,
)
from streetlift.rules.knowledge import Exercise

REFERENCE_ATHLETES = {
    "Mathew Zlat",
    "Pere Coll Fernandez",
    "Domenico Nicolosi",
    "Daniel Cassieri",
    "Dylan Baki Heurteux",
    "Théo Goutte-Toquet",
    "Tom Berthier",
    "Elder Paredes",
}

RETAINED_CLIP: dict = {
    "id": "zlat_dip_2022_moscow_190",
    "athlete": "Mathew Zlat",
    "exercise": "dip",
    "load_kg": 190,
    "competition": "Compétition à Moscou",
    "date": "2022-01-06",
    "url": "https://www.youtube.com/shorts/j9HrkgyodGg",
    "start_s": 7.0,
    "end_s": 14.8,
    "view": "profile",
    "status": "retained",
}

CANDIDATE_CLIP: dict = {
    "id": "coll_pullup_2024_euros",
    "athlete": "Pere Coll Fernandez",
    "exercise": "pullup",
    "competition": "Championnat d'Europe 2024",
    "url": "https://www.youtube.com/watch?v=pmf7tuSVQhA",
    "view": "unknown",
    "status": "candidate",
}


def catalog_data(*clips: dict) -> dict:
    return {"searched": "2026-12-19", "clips": [copy.deepcopy(c) for c in clips]}


def changed(clip: dict, **changes: object) -> dict:
    data = copy.deepcopy(clip)
    for key, value in changes.items():
        if value is None:
            data.pop(key, None)
        else:
            data[key] = value
    return data


# --- Catalogue réel ----------------------------------------------------------


@pytest.fixture(scope="module")
def real_catalog() -> ClipCatalog:
    return load_catalog(CLIPS_FILE)


def test_real_catalog_loads(real_catalog: ClipCatalog) -> None:
    assert len(real_catalog.clips) >= 10


def test_real_catalog_only_lists_reference_athletes(
    real_catalog: ClipCatalog,
) -> None:
    assert {clip.athlete for clip in real_catalog.clips} <= REFERENCE_ATHLETES


def test_real_catalog_has_retained_profile_clips(real_catalog: ClipCatalog) -> None:
    retained = filter_clips(real_catalog.clips, status=ClipStatus.RETAINED)
    assert len({clip.athlete for clip in retained}) >= 2
    assert all(clip.view == View.PROFILE for clip in retained)


def test_real_catalog_urls_point_to_public_pages(real_catalog: ClipCatalog) -> None:
    # Pages de lecture uniquement : aucun lien de fichier vidéo direct.
    assert all(clip.url.host == "www.youtube.com" for clip in real_catalog.clips)
    assert not any(
        str(clip.url).endswith((".mp4", ".mov", ".webm")) for clip in real_catalog.clips
    )


# --- Validation d'un clip ----------------------------------------------------


def test_parse_valid_catalog() -> None:
    catalog = parse_catalog(catalog_data(RETAINED_CLIP, CANDIDATE_CLIP))
    retained, candidate = catalog.clips
    assert catalog.searched == date(2026, 12, 19)
    assert retained.exercise == Exercise.DIP
    assert retained.view == View.PROFILE
    assert retained.duration_s == pytest.approx(7.8)
    assert candidate.load_kg is None
    assert candidate.duration_s is None


@pytest.mark.parametrize(
    "field", ["id", "athlete", "exercise", "competition", "url", "view", "status"]
)
def test_required_fields(field: str) -> None:
    with pytest.raises(ClipCatalogError, match=field):
        parse_catalog(catalog_data(changed(CANDIDATE_CLIP, **{field: None})))


@pytest.mark.parametrize(
    "changes",
    [
        {"exercise": "squat"},
        {"view": "top"},
        {"status": "maybe"},
        {"url": "pas une url"},
        {"url": "ftp://example.org/clip"},
        {"load_kg": -5},
        {"start_s": -1.0, "end_s": 3.0},
        {"date": "hier"},
        {"id": "Zlat Dip"},
        {"id": "zlat_pullup_2022"},
        {"champ_inconnu": "x"},
    ],
    ids=lambda changes: "-".join(changes),
)
def test_rejects_invalid_clip(changes: dict) -> None:
    with pytest.raises(ClipCatalogError):
        parse_catalog(catalog_data(changed(RETAINED_CLIP, **changes)))


def test_rejected_clip_requires_reason() -> None:
    rejected = changed(CANDIDATE_CLIP, status="rejected")
    with pytest.raises(ClipCatalogError, match="raison"):
        parse_catalog(catalog_data(rejected))
    with pytest.raises(ClipCatalogError, match="raison"):
        parse_catalog(catalog_data(changed(rejected, reason="")))
    with_reason = changed(rejected, reason="Filmé de face.")
    assert parse_catalog(catalog_data(with_reason)).clips[0].reason == "Filmé de face."


@pytest.mark.parametrize("field", ["load_kg", "date", "start_s", "end_s"])
def test_retained_clip_must_be_complete(field: str) -> None:
    clip = changed(RETAINED_CLIP, **{field: None})
    if field in ("start_s", "end_s"):
        clip = changed(clip, start_s=None, end_s=None)
    with pytest.raises(ClipCatalogError, match="complet"):
        parse_catalog(catalog_data(clip))


@pytest.mark.parametrize("view", ["three_quarter", "front", "unknown"])
def test_retained_clip_must_be_profile(view: str) -> None:
    with pytest.raises(ClipCatalogError, match="profil"):
        parse_catalog(catalog_data(changed(RETAINED_CLIP, view=view)))


def test_start_and_end_go_together() -> None:
    with pytest.raises(ClipCatalogError, match="ensemble"):
        parse_catalog(catalog_data(changed(CANDIDATE_CLIP, start_s=3.0)))


def test_end_must_follow_start() -> None:
    with pytest.raises(ClipCatalogError, match="après"):
        parse_catalog(catalog_data(changed(RETAINED_CLIP, start_s=14.8, end_s=7.0)))


def test_ids_must_be_unique() -> None:
    duplicate = changed(CANDIDATE_CLIP, id=RETAINED_CLIP["id"], exercise="dip")
    with pytest.raises(ClipCatalogError, match="double"):
        parse_catalog(catalog_data(RETAINED_CLIP, duplicate))


def test_catalog_requires_clips_and_search_date() -> None:
    with pytest.raises(ClipCatalogError):
        parse_catalog({"searched": "2026-12-19", "clips": []})
    with pytest.raises(ClipCatalogError):
        parse_catalog({"clips": [RETAINED_CLIP]})


def test_clip_is_immutable() -> None:
    clip = Clip.model_validate(RETAINED_CLIP)
    with pytest.raises(ValueError):
        clip.status = ClipStatus.REJECTED  # type: ignore[misc]


# --- Lecture du fichier ------------------------------------------------------


def test_load_catalog_reads_yaml(tmp_path: Path) -> None:
    path = tmp_path / "clips.yaml"
    path.write_text(
        yaml.safe_dump(catalog_data(RETAINED_CLIP), allow_unicode=True),
        encoding="utf-8",
    )
    assert load_catalog(path).clips[0].id == RETAINED_CLIP["id"]


def test_load_catalog_reports_unreadable_yaml(tmp_path: Path) -> None:
    path = tmp_path / "clips.yaml"
    path.write_text("clips: [non fermé", encoding="utf-8")
    with pytest.raises(ClipCatalogError, match="YAML illisible"):
        load_catalog(path)


# --- Filtrage et chemins -----------------------------------------------------


def test_filter_clips() -> None:
    catalog = parse_catalog(catalog_data(RETAINED_CLIP, CANDIDATE_CLIP))
    retained, candidate = catalog.clips

    assert filter_clips(catalog.clips) == [retained, candidate]
    assert filter_clips(catalog.clips, exercise=Exercise.PULLUP) == [candidate]
    assert filter_clips(catalog.clips, status=ClipStatus.RETAINED) == [retained]
    assert filter_clips(catalog.clips, athlete="Mathew Zlat") == [retained]
    zlat_pullups = filter_clips(
        catalog.clips, athlete="Mathew Zlat", exercise=Exercise.PULLUP
    )
    assert zlat_pullups == []


def test_raw_video_path_uses_clip_id(tmp_path: Path) -> None:
    clip = Clip.model_validate(RETAINED_CLIP)
    assert raw_video_path(clip, tmp_path) == tmp_path / "zlat_dip_2022_moscow_190.mp4"
