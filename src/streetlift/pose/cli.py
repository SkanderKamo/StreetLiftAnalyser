"""Commande `streetlift-pose` : vidéo → CSV de points, CSV d'angles, vidéo annotée.

Exemple :

    uv run streetlift-pose data/samples/dip_01.mp4 data/samples/pullup_01.mp4

Pour chaque vidéo, écrit dans `outputs/<nom>/` :

- `keypoints.csv` : points 2D par image (pixels), menton estimé compris ;
- `angles.csv` : angles du coude, de l'épaule et de la hanche, gauche et droite ;
- `annotated.mp4` : la vidéo avec le squelette détecté ;
- `sports2d/` : les sorties brutes de Sports2D.
"""

import argparse
import shutil
from collections.abc import Sequence
from pathlib import Path

import pandas as pd

from streetlift.pose.angles import compute_joint_angles, estimate_chin
from streetlift.pose.extract import find_sports2d_outputs, run_sports2d
from streetlift.pose.keypoints import read_trc, select_main_person, visible_frames_mask

DEFAULT_OUTPUT_DIR = Path("outputs")


def build_pose_tables(keypoints: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Ajoute le menton estimé aux points et calcule les angles par image."""
    keypoints = pd.concat([keypoints, estimate_chin(keypoints)], axis=1)
    return keypoints, compute_joint_angles(keypoints)


def process_video(video_path: Path, output_root: Path, *, reuse: bool) -> Path:
    """Traite une vidéo et renvoie le dossier où les résultats sont écrits."""
    video_path = Path(video_path)
    output_dir = output_root / video_path.stem
    sports2d_dir = output_dir / "sports2d"
    raw_dir = sports2d_dir / f"{video_path.stem}_Sports2D"

    if reuse and raw_dir.is_dir():
        outputs = find_sports2d_outputs(raw_dir)
    else:
        outputs = run_sports2d(video_path, sports2d_dir)

    tracks = [read_trc(path) for path in outputs.keypoints_trc_files]
    main = select_main_person(tracks)
    visible_pct = 100 * visible_frames_mask(tracks[main]).mean()
    print(
        f"{video_path.name} : pratiquant = piste {main} sur {len(tracks)}, "
        f"détecté sur {visible_pct:.0f} % des images"
    )

    keypoints, angles = build_pose_tables(tracks[main])
    keypoints.to_csv(output_dir / "keypoints.csv", index=False, float_format="%.2f")
    angles.to_csv(output_dir / "angles.csv", index=False, float_format="%.2f")
    if outputs.annotated_video is not None:
        shutil.copyfile(outputs.annotated_video, output_dir / "annotated.mp4")
    return output_dir


def main(argv: Sequence[str] | None = None) -> None:
    """Point d'entrée de la commande `streetlift-pose`."""
    parser = argparse.ArgumentParser(
        prog="streetlift-pose",
        description="Extrait les points et les angles d'une vidéo de profil.",
    )
    parser.add_argument("videos", nargs="+", type=Path, help="vidéos à analyser")
    parser.add_argument(
        "-o",
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="dossier des résultats (défaut : outputs/)",
    )
    parser.add_argument(
        "--reuse",
        action="store_true",
        help="réutilise les sorties Sports2D existantes au lieu de relancer la pose",
    )
    args = parser.parse_args(argv)

    for video in args.videos:
        output_dir = process_video(video, args.output_dir, reuse=args.reuse)
        print(f"{video} → {output_dir}/")


if __name__ == "__main__":
    main()
