"""Commande `streetlift-judge` : verdict de chaque répétition d'une vidéo.

Exemple :

    uv run streetlift-judge outputs/dip_01 --exercise dip --federation ISF

Chaque dossier doit contenir `keypoints.csv` et `angles.csv` de
`streetlift-pose`. La commande découpe la série (comme `streetlift-reps`),
juge chaque répétition et écrit `verdicts.csv` dans le dossier : une ligne
par répétition, critère et tenue, avec la valeur mesurée, le seuil, la
raison et la source du critère.
"""

import argparse
from collections.abc import Sequence
from pathlib import Path

import pandas as pd

from streetlift.csv_io import write_csv
from streetlift.reps.analysis import analyze_reps
from streetlift.rules.engine import (
    VERDICT_LABELS,
    CriterionResult,
    RepVerdict,
    judge_set,
    verdicts_table,
)
from streetlift.rules.knowledge import Exercise, Federation, RuleCriterion, Status


def _source_text(criterion: RuleCriterion) -> str:
    status = ", à confirmer" if criterion.status == Status.A_CONFIRMER else ""
    return (
        f"{criterion.id} : {criterion.source.id}, {criterion.source.section} "
        f"[{criterion.level.value}{status}]"
    )


def describe(verdicts: Sequence[RepVerdict], federation: Federation) -> str:
    """Résume les verdicts pour la console, sources des critères cités en fin."""
    lines = [f"{federation.value} : {len(verdicts)} répétition(s)"]
    cited: dict[str, RuleCriterion] = {}

    def add(prefix: str, results: list[CriterionResult]) -> None:
        for result in results:
            lines.append(f"      {prefix}{result.reason} ({result.criterion.id})")
            cited[result.criterion.id] = result.criterion

    for verdict in verdicts:
        lines.append(f"  {verdict.rep} : {VERDICT_LABELS[verdict.verdict]}")
        add("", verdict.refusals)
        add("", verdict.unmeasured)
        add("avertissement : ", verdict.warnings)
    if cited:
        lines.append("  Sources :")
        lines.extend(f"    {_source_text(c)}" for c in cited.values())
    return "\n".join(lines)


def judge_directory(
    directory: Path, exercise: Exercise, federations: Sequence[Federation]
) -> dict[Federation, list[RepVerdict]]:
    """Juge la vidéo d'un dossier de sorties et écrit `verdicts.csv` dans ce dossier."""
    directory = Path(directory)
    keypoints = pd.read_csv(directory / "keypoints.csv")
    analysis = analyze_reps(pd.read_csv(directory / "angles.csv"), exercise)
    verdicts = {
        federation: judge_set(analysis, keypoints, exercise, federation)
        for federation in federations
    }
    table = pd.concat(
        [
            verdicts_table(federation_verdicts)
            for federation_verdicts in verdicts.values()
        ],
        ignore_index=True,
    )
    write_csv(table, directory / "verdicts.csv")
    return verdicts


def main(argv: Sequence[str] | None = None) -> None:
    """Point d'entrée de la commande `streetlift-judge`."""
    parser = argparse.ArgumentParser(
        prog="streetlift-judge",
        description="Juge chaque répétition selon les règlements WSF et ISF.",
    )
    parser.add_argument(
        "directories",
        nargs="+",
        type=Path,
        help="dossiers de streetlift-pose (keypoints.csv et angles.csv)",
    )
    parser.add_argument(
        "--exercise",
        required=True,
        choices=[exercise.value for exercise in Exercise],
        help="exercice filmé",
    )
    parser.add_argument(
        "--federation",
        choices=[federation.value for federation in Federation],
        help="règlement à appliquer (défaut : tous)",
    )
    args = parser.parse_args(argv)
    federations = [Federation(args.federation)] if args.federation else list(Federation)
    for directory in args.directories:
        verdicts = judge_directory(directory, Exercise(args.exercise), federations)
        for federation, federation_verdicts in verdicts.items():
            print(f"{directory} — {describe(federation_verdicts, federation)}")


if __name__ == "__main__":
    main()
