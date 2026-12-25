"""Commande `streetlift-reference` : essai d'un athlète → profil de référence.

Exemples :

    uv run streetlift-reference zlat_dip_2022_moscow_190
    uv run streetlift-reference --all
    uv run streetlift-reference heurteux_dip_2026_fnsl_180 --offset-s 13000

Pour chaque clip `retained` de `data/reference/clips.yaml`, lit la copie
locale de la vidéo (par défaut `data/raw/<id>.mp4`, hors Git), lance la
pose, isole l'athlète et la fenêtre de l'essai, puis écrit dans
`data/reference/<id>/` : `keypoints.csv`, `angles.csv`, `phases.csv`,
`reps.csv`, `verdicts.csv` et `source.yaml`. Les sorties brutes de Sports2D
et la vidéo annotée restent dans `outputs/reference/<id>/`, hors Git.

`--offset-s` donne l'instant de la vidéo source où commence la copie locale,
quand le propriétaire n'en a gardé qu'un extrait.
"""

import argparse
import datetime as dt
import shutil
from collections.abc import Sequence
from pathlib import Path

from streetlift.compare.clips import (
    Clip,
    ClipStatus,
    filter_clips,
    load_catalog,
    raw_video_path,
)
from streetlift.compare.reference import (
    REFERENCE_DIR,
    ReferenceAttempt,
    attempt_problems,
    build_attempt,
    source_record,
    video_window_s,
    write_reference,
)
from streetlift.pose.extract import find_sports2d_outputs, run_sports2d
from streetlift.pose.keypoints import read_trc
from streetlift.rules.engine import VERDICT_LABELS

DEFAULT_WORK_DIR = Path("outputs") / "reference"


def describe(attempt: ReferenceAttempt) -> str:
    """Résume un essai extrait pour la console."""
    analysis = attempt.analysis
    lines = [
        f"{attempt.clip.id} : piste {attempt.track} sur {attempt.n_tracks}, "
        f"détectée sur {attempt.visible_ratio:.0%} de l'essai, coude "
        f"{analysis.side}, {analysis.fps_hz:.1f} images/s, "
        f"{len(analysis.reps)} répétition(s)"
    ]
    for row in analysis.summary.itertuples():
        lines.append(
            f"  {row.rep} : coude {row.top_elbow_angle_deg:.0f}° → "
            f"{row.lowest_elbow_angle_deg:.0f}°, descente "
            f"{row.descent_duration_s:.2f} s, montée {row.ascent_duration_s:.2f} s"
        )
    for federation, verdicts in attempt.verdicts.items():
        labels = ", ".join(VERDICT_LABELS[v.verdict] for v in verdicts) or "aucune"
        lines.append(f"  {federation.value} : {labels}")
    problems = attempt_problems(attempt)
    if problems:
        lines.append("  À vérifier sur la vidéo annotée : " + " ; ".join(problems))
    return "\n".join(lines)


def extract_clip(
    clip: Clip,
    video_path: Path,
    *,
    offset_s: float,
    work_dir: Path,
    reference_dir: Path,
    reuse: bool,
) -> ReferenceAttempt:
    """Extrait l'essai d'un clip et écrit son dossier de référence."""
    sports2d_dir = work_dir / clip.id / "sports2d"
    raw_dir = sports2d_dir / f"{video_path.stem}_Sports2D"
    if reuse and raw_dir.is_dir():
        outputs = find_sports2d_outputs(raw_dir)
    else:
        outputs = run_sports2d(video_path, sports2d_dir)
    if outputs.annotated_video is not None:
        shutil.copyfile(outputs.annotated_video, work_dir / clip.id / "annotated.mp4")

    tracks = [read_trc(path) for path in outputs.keypoints_trc_files]
    duration_s = max(float(track["time_s"].max()) for track in tracks)
    start_s, end_s = video_window_s(clip, duration_s, offset_s)
    attempt = build_attempt(tracks, clip, start_s, end_s)
    source = source_record(attempt, dt.date.today(), offset_s)
    write_reference(attempt, source, reference_dir / clip.id)
    return attempt


def main(argv: Sequence[str] | None = None) -> None:
    """Point d'entrée de la commande `streetlift-reference`."""
    parser = argparse.ArgumentParser(
        prog="streetlift-reference",
        description="Extrait les angles d'un essai d'athlète de référence.",
    )
    parser.add_argument("clip_ids", nargs="*", help="identifiants de clips.yaml")
    parser.add_argument(
        "--all", action="store_true", help="tous les clips retenus du catalogue"
    )
    parser.add_argument(
        "--video",
        type=Path,
        help="copie locale de la vidéo (un seul clip ; défaut : data/raw/<id>.mp4)",
    )
    parser.add_argument(
        "--offset-s",
        type=float,
        default=0.0,
        help="instant de la vidéo source où commence la copie locale (défaut : 0)",
    )
    parser.add_argument(
        "--reuse",
        action="store_true",
        help="réutilise les sorties Sports2D existantes au lieu de relancer la pose",
    )
    args = parser.parse_args(argv)

    retained = filter_clips(load_catalog().clips, status=ClipStatus.RETAINED)
    by_id = {clip.id: clip for clip in retained}
    if args.all:
        clips = retained
    else:
        unknown = [clip_id for clip_id in args.clip_ids if clip_id not in by_id]
        if unknown:
            parser.error("clips inconnus ou non retenus : " + ", ".join(unknown))
        clips = [by_id[clip_id] for clip_id in args.clip_ids]
    if not clips:
        parser.error("indique au moins un clip, ou --all")
    if (args.video or args.offset_s) and len(clips) != 1:
        parser.error("--video et --offset-s ne valent que pour un seul clip")

    for clip in clips:
        video_path = args.video or raw_video_path(clip)
        if not video_path.is_file():
            print(f"{clip.id} : vidéo absente ({video_path}), clip ignoré")
            continue
        attempt = extract_clip(
            clip,
            video_path,
            offset_s=args.offset_s,
            work_dir=DEFAULT_WORK_DIR,
            reference_dir=REFERENCE_DIR,
            reuse=args.reuse,
        )
        print(describe(attempt))


if __name__ == "__main__":
    main()
