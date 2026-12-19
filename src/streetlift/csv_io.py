"""Écriture des tableaux du projet en CSV."""

from pathlib import Path
from typing import Final

import pandas as pd

# Les instants gardent plus de décimales que les mesures : à 60 images/s, un
# arrondi au centième ferait alterner des pas de 0,01 et 0,02 s et fausserait
# la fréquence d'images estimée ensuite.
TIME_DECIMALS: Final = 4
VALUE_DECIMALS: Final = 2


def round_for_csv(
    table: pd.DataFrame,
    decimals: int = VALUE_DECIMALS,
    time_decimals: int = TIME_DECIMALS,
) -> pd.DataFrame:
    """Arrondit les colonnes décimales.

    Les colonnes en secondes (`*_s`) gardent `time_decimals` chiffres.
    """
    rounding = {
        column: time_decimals if column.endswith("_s") else decimals
        for column in table.select_dtypes("float").columns
    }
    return table.round(rounding)


def write_csv(table: pd.DataFrame, path: Path, decimals: int = VALUE_DECIMALS) -> None:
    """Écrit un tableau en CSV, sans index, avec les arrondis de `round_for_csv`."""
    round_for_csv(table, decimals).to_csv(path, index=False)
