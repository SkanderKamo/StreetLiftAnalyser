"""Tests de l'extraction des profils de référence, sur des squelettes synthétiques."""

import datetime as dt
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from synthetic import FPS_HZ, dip_keypoints, rep_set

from streetlift.compare import reference_cli
from streetlift.compare.clips import Clip, ClipStatus, View
from streetlift.compare.reference import (
    KEPT_POINTS,
    attempt_problems,
    body_height_px,
    build_attempt,
    elbow_range_deg,
    keep_points,
    load_source,
    reference_directories,
    select_athlete_track,
    source_record,
    trim_to_window,
    video_window_s,
    write_reference,
)
from streetlift.pose.extract import Sports2DOutputs
from streetlift.rules.engine import Verdict
from streetlift.rules.knowledge import Exercise, Federation


def make_clip(start_s: float = 2.0, end_s: float = 6.0, **fields) -> Clip:
    """Clip retenu fictif, essai entre `start_s` et `end_s` dans la vidéo source."""
    values = {
        "id": "athlete_dip_2026_test_150",
        "athlete": "Athlète Test",
        "exercise": Exercise.DIP,
        "load_kg": 150,
        "competition": "Compétition test",
        "date": dt.date(2026, 5, 17),
        "url": "https://www.youtube.com/watch?v=test",
        "start_s": start_s,
        "end_s": end_s,
        "view": View.PROFILE,
        "status": ClipStatus.RETAINED,
    }
    return Clip(**{**values, **fields})


def static_track(n_frames: int) -> pd.DataFrame:
    """Personne immobile, bras tendus, présente sur toute la vidéo (arbitre)."""
    track = dip_keypoints(np.full(n_frames, 175.0))
    point_columns = track.columns.drop(["frame", "time_s"])
    track[point_columns] = track[point_columns] + 500.0
    return track


def competition_video() -> tuple[list[pd.DataFrame], float, float]:
    """Pistes d'une vidéo : un arbitre immobile, puis l'athlète.

    L'athlète fait deux répétitions ; l'essai retenu est la seconde, de
    `start_s` à `end_s`. L'arbitre est détecté plus longtemps que l'athlète.
    """
    one_rep = rep_set(n_reps=1)
    elbow_deg = np.concatenate([one_rep, one_rep[1:]])
    athlete = dip_keypoints(elbow_deg)
    referee = static_track(len(athlete) + 30)
    start_s = (len(one_rep) - 1) / FPS_HZ
    end_s = (len(elbow_deg) - 1) / FPS_HZ
    return [referee, athlete], start_s, end_s


# --- Fenêtre de l'essai -------------------------------------------------------


def test_window_in_full_video() -> None:
    assert video_window_s(make_clip(2.0, 6.0), video_duration_s=10.0) == (2.0, 6.0)


def test_window_in_excerpt_is_shifted_by_offset() -> None:
    clip = make_clip(13108.0, 13135.0)
    assert video_window_s(clip, video_duration_s=60.0, offset_s=13100.0) == (
        8.0,
        35.0,
    )


def test_window_rejects_excerpt_starting_after_attempt() -> None:
    with pytest.raises(ValueError, match="après le début"):
        video_window_s(make_clip(10.0, 20.0), 60.0, offset_s=12.0)


def test_window_rejects_video_too_short_and_suggests_offset() -> None:
    # Extrait de 60 s d'un direct de 5 h, sans offset : l'essai est introuvable.
    with pytest.raises(ValueError, match="offset"):
        video_window_s(make_clip(13108.0, 13135.0), video_duration_s=60.0)


def test_window_requires_attempt_moment() -> None:
    clip = make_clip(status=ClipStatus.CANDIDATE, start_s=None, end_s=None)
    with pytest.raises(ValueError, match="moment de l'essai"):
        video_window_s(clip, 60.0)


def test_trim_keeps_window_and_rebases_time_and_frames() -> None:
    table = pd.DataFrame({"frame": range(10, 20), "time_s": np.arange(10) * 0.5})

    window = trim_to_window(table, 1.0, 2.5)

    assert window["time_s"].tolist() == [0.0, 0.5, 1.0, 1.5]
    assert window["frame"].tolist() == [0, 1, 2, 3]


# --- Choix de la piste de l'athlète -------------------------------------------


def test_elbow_range_of_a_rep_and_of_a_still_person() -> None:
    assert elbow_range_deg(dip_keypoints(rep_set(n_reps=1))) > 80
    assert elbow_range_deg(static_track(30)) == pytest.approx(0.0, abs=1e-6)


def test_elbow_range_is_nan_without_arms() -> None:
    track = static_track(10)
    track[[c for c in track.columns if "wrist" in c]] = np.nan
    assert np.isnan(elbow_range_deg(track))


def test_athlete_is_the_track_whose_elbow_moves() -> None:
    tracks, start_s, end_s = competition_video()
    # L'arbitre est la piste la plus longue, mais ne plie pas les coudes.
    assert len(tracks[0]) > len(tracks[1])
    assert select_athlete_track(tracks, start_s, end_s) == 1


def test_track_seen_on_too_few_frames_is_ignored() -> None:
    tracks, start_s, end_s = competition_video()
    # Passant détecté sur 45 % de l'essai seulement, mais dont le coude
    # bouge plus que celui de l'athlète sur ce passage.
    passer = dip_keypoints(rep_set(n_reps=1, bottom_deg=40.0))
    passer["time_s"] = passer["time_s"] + start_s
    relative_s = passer["time_s"] - start_s
    hidden = (relative_s < 1.0) | (relative_s > 2.75)
    point_columns = passer.columns.drop(["frame", "time_s"])
    passer.loc[hidden, point_columns] = np.nan

    assert elbow_range_deg(passer) > elbow_range_deg(tracks[1])
    assert select_athlete_track([*tracks, passer], start_s, end_s) == 1


def test_body_height_is_the_median_vertical_extent() -> None:
    # Hauteurs par image : 100, 300 (pic isolé), 100 ; le genou manque parfois.
    track = pd.DataFrame(
        {
            "time_s": [0.0, 0.1, 0.2],
            "head_x_px": [0.0, 0.0, 0.0],
            "head_y_px": [100.0, 100.0, 100.0],
            "left_knee_y_px": [200.0, 400.0, np.nan],
            "left_hip_y_px": [150.0, 150.0, 200.0],
        }
    )
    assert body_height_px(track) == pytest.approx(100.0)
    assert np.isnan(body_height_px(track.iloc[:0]))


def test_small_background_track_is_ignored() -> None:
    tracks, start_s, end_s = competition_video()
    # Spectateur du fond, trois fois plus petit que l'athlète, visible sur
    # tout l'essai et dont le coude (bruité) varie davantage.
    spectator = dip_keypoints(rep_set(n_reps=2, bottom_deg=30.0))
    spectator["time_s"] = spectator["time_s"] + start_s
    point_columns = spectator.columns.drop(["frame", "time_s"])
    spectator[point_columns] = spectator[point_columns] / 3.0 + 800.0

    assert elbow_range_deg(spectator) > elbow_range_deg(tracks[1])
    assert body_height_px(spectator) < body_height_px(tracks[1]) / 2
    assert select_athlete_track([*tracks, spectator], start_s, end_s) == 1


def test_no_track_in_window_raises() -> None:
    tracks, _, _ = competition_video()
    with pytest.raises(ValueError, match="aucune piste"):
        select_athlete_track(tracks, 100.0, 110.0)


def test_keep_points_drops_unused_columns() -> None:
    keypoints = dip_keypoints(rep_set(n_reps=1))
    keypoints["left_big_toe_x_px"] = 0.0

    kept = keep_points(keypoints)

    assert "left_big_toe_x_px" not in kept
    assert {"frame", "time_s", "left_elbow_x_px", "head_y_px"} <= set(kept.columns)
    assert all(
        column.removesuffix("_x_px").removesuffix("_y_px") in KEPT_POINTS
        for column in kept.columns.drop(["frame", "time_s"])
    )


# --- Essai complet ------------------------------------------------------------


def test_build_attempt_finds_one_valid_rep_in_window() -> None:
    tracks, start_s, end_s = competition_video()

    attempt = build_attempt(tracks, make_clip(), start_s, end_s)

    assert attempt.track == 1
    assert attempt.n_tracks == 2
    assert attempt.visible_ratio == pytest.approx(1.0)
    assert len(attempt.analysis.reps) == 1
    assert attempt.keypoints["time_s"].iloc[0] == 0.0
    assert set(attempt.analysis.frames["phase"].dropna()) == {
        "lockout",
        "descent",
        "bottom",
        "ascent",
    }
    for verdicts in attempt.verdicts.values():
        assert [v.verdict for v in verdicts] == [Verdict.VALID]
    assert attempt_problems(attempt) == []


def test_problems_flag_extra_reps_and_refusals() -> None:
    # Fenêtre trop large (deux répétitions), la seconde trop haute.
    elbow_deg = np.concatenate(
        [rep_set(n_reps=1), rep_set(n_reps=1, bottom_deg=110.0)[1:]]
    )
    track = dip_keypoints(elbow_deg)

    attempt = build_attempt([track], make_clip(), 0.0, float(track["time_s"].max()))
    problems = attempt_problems(attempt)

    assert "2 répétition(s) détectée(s) au lieu d'une" in problems
    assert "ISF : répétition 2 refused" in problems


# --- Métadonnées et dossiers --------------------------------------------------


def test_source_record_round_trips_through_reference_directory(
    tmp_path: Path,
) -> None:
    tracks, start_s, end_s = competition_video()
    clip = make_clip(notes="Essai de test.")
    attempt = build_attempt(tracks, clip, start_s, end_s)
    source = source_record(attempt, dt.date(2026, 12, 19), offset_s=0.0)

    write_reference(attempt, source, tmp_path / clip.id)

    assert reference_directories(tmp_path) == [tmp_path / clip.id]
    assert load_source(tmp_path / clip.id) == source
    assert source.extraction.verdicts == {
        Federation.WSF: [Verdict.VALID],
        Federation.ISF: [Verdict.VALID],
    }
    assert source.extraction.n_frames == len(attempt.keypoints)
    for name in ("keypoints", "angles", "phases", "reps", "verdicts"):
        assert (tmp_path / clip.id / f"{name}.csv").is_file()
    assert len(pd.read_csv(tmp_path / clip.id / "reps.csv")) == 1


def test_reference_directories_ignore_folders_without_source(tmp_path: Path) -> None:
    (tmp_path / "empty").mkdir()
    assert reference_directories(tmp_path) == []


# --- Commande -----------------------------------------------------------------


def to_trc_text(keypoints: pd.DataFrame) -> str:
    """Écrit des points au format TRC 2D de Sports2D (inverse de `parse_trc`)."""
    points = [c.removesuffix("_x_px") for c in keypoints.columns if c.endswith("_x_px")]

    def trc_name(point: str) -> str:
        side, _, rest = point.partition("_")
        if side in ("left", "right"):
            return side[0].upper() + "".join(p.title() for p in rest.split("_"))
        return "".join(p.title() for p in point.split("_"))

    header = [
        "PathFileType\t4\t(X/Y/Z)\ttest.trc",
        "DataRate\tCameraRate\tNumFrames\tNumMarkers\tUnits",
        f"{FPS_HZ}\t{FPS_HZ}\t{len(keypoints)}\t{len(points)}\tm",
        "Frame#\tTime\t" + "".join(f"{trc_name(p)}\t\t\t" for p in points),
        "\t\t" + "\t".join(f"X{i}\tY{i}\tZ{i}" for i in range(1, len(points) + 1)),
    ]
    rows = []
    for row in keypoints.itertuples(index=False):
        values = row._asdict()
        cells = [str(values["frame"]), f"{values['time_s']:.6f}"]
        for point in points:
            cells += [
                f"{values[f'{point}_x_px']:.3f}",
                f"{values[f'{point}_y_px']:.3f}",
                "0",
            ]
        rows.append("\t".join(cells))
    return "\n".join(header + rows) + "\n"


@pytest.fixture
def fake_sports2d(tmp_path: Path, monkeypatch) -> Path:
    """Remplace Sports2D : ses « sorties » sont les pistes de `competition_video`."""
    tracks, _, _ = competition_video()
    trc_dir = tmp_path / "trc"
    trc_dir.mkdir()
    paths = []
    for index, track in enumerate(tracks):
        path = trc_dir / f"person{index:02d}.trc"
        path.write_text(to_trc_text(track), encoding="utf-8")
        paths.append(path)

    def run_sports2d(video_path: Path, result_dir: Path) -> Sports2DOutputs:
        Path(result_dir).mkdir(parents=True, exist_ok=True)
        return Sports2DOutputs(Path(result_dir), tuple(paths), None)

    monkeypatch.setattr(reference_cli, "run_sports2d", run_sports2d)
    return tmp_path


def test_extract_clip_writes_reference(fake_sports2d: Path) -> None:
    _, start_s, end_s = competition_video()
    # Copie locale = extrait qui commence 100 s après le début de la source.
    clip = make_clip(start_s + 100.0, end_s + 100.0)
    video = fake_sports2d / "clip.mp4"
    video.touch()

    attempt = reference_cli.extract_clip(
        clip,
        video,
        offset_s=100.0,
        work_dir=fake_sports2d / "work",
        reference_dir=fake_sports2d / "reference",
        reuse=False,
    )

    assert attempt.track == 1
    source = load_source(fake_sports2d / "reference" / clip.id)
    assert source.extraction.offset_s == 100.0
    assert source.extraction.n_reps == 1
    assert source.clip == clip
    assert "1 répétition(s)" in reference_cli.describe(attempt)


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        ([], "au moins un clip"),
        (["inconnu_dip_2026"], "clips inconnus"),
        (["--all", "--offset-s", "10"], "un seul clip"),
    ],
)
def test_main_rejects_bad_arguments(argv, message, capsys) -> None:
    with pytest.raises(SystemExit):
        reference_cli.main(argv)
    assert message in capsys.readouterr().err


def test_main_skips_clips_without_local_video(monkeypatch, tmp_path, capsys) -> None:
    monkeypatch.setattr(
        reference_cli, "raw_video_path", lambda clip: tmp_path / f"{clip.id}.mp4"
    )
    reference_cli.main(["zlat_dip_2022_moscow_190"])
    assert "vidéo absente" in capsys.readouterr().out
