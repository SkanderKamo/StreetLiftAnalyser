"""Commande `streetlift-reps` : CSV d'angles → répétitions et phases.

Exemple :

    uv run streetlift-reps outputs/dip_01/angles.csv --exercise dip

Pour chaque fichier d'angles, écrit dans le même dossier :

- `phases.csv` : une ligne par image, angle du coude lissé, numéro de
  répétition et phase ;
- `reps.csv` : une ligne par répétition, instants clés, amplitude et durée
  de chaque phase.
"""

import argparse
from collections.abc import Sequence
from pathlib import Path

import pandas as pd

from streetlift.reps.analysis import RepAnalysis, analyze_reps
from streetlift.rules.knowledge import Exercise


def describe(analysis: RepAnalysis) -> str:
    """Résume le découpage en une ligne par répétition, pour la console."""
    lines = [
        f"{len(analysis.reps)} répétition(s), coude {analysis.side}, "
        f"{analysis.fps_hz:.1f} images/s"
    ]
    for row in analysis.summary.itertuples():
        lines.append(
            f"  {row.rep} : {row.start_s:5.2f} s → {row.end_s:5.2f} s, "
            f"coude {row.top_elbow_angle_deg:.0f}° → {row.lowest_elbow_angle_deg:.0f}°"
        )
    return "\n".join(lines)


def process_angles_file(angles_path: Path, exercise: Exercise) -> RepAnalysis:
    """Découpe un fichier d'angles et écrit `phases.csv` et `reps.csv` à côté."""
    angles_path = Path(angles_path)
    analysis = analyze_reps(pd.read_csv(angles_path), exercise)
    output_dir = angles_path.parent
    analysis.frames.to_csv(output_dir / "phases.csv", index=False, float_format="%.2f")
    analysis.summary.to_csv(output_dir / "reps.csv", index=False, float_format="%.3f")
    return analysis


def main(argv: Sequence[str] | None = None) -> None:
    """Point d'entrée de la commande `streetlift-reps`."""
    parser = argparse.ArgumentParser(
        prog="streetlift-reps",
        description="Découpe une série en répétitions et en phases.",
    )
    parser.add_argument(
        "angles", nargs="+", type=Path, help="fichiers angles.csv de streetlift-pose"
    )
    parser.add_argument(
        "--exercise",
        required=True,
        choices=[exercise.value for exercise in Exercise],
        help="exercice filmé",
    )
    args = parser.parse_args(argv)
    for angles_path in args.angles:
        analysis = process_angles_file(angles_path, Exercise(args.exercise))
        print(f"{angles_path} : {describe(analysis)}")


if __name__ == "__main__":
    main()
