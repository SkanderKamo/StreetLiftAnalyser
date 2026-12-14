"""Lecture des points 2D produits par Sports2D (fichiers TRC en pixels).

Sports2D écrit un fichier TRC par personne : cinq lignes d'en-tête (la
quatrième porte les noms des points), puis une ligne par image avec le
numéro d'image, le temps et les coordonnées X, Y, Z de chaque point. En 2D,
Z vaut 0 et X, Y sont en pixels, `y` vers le bas.

On convertit ce format en tableau « large » : `frame`, `time_s`, puis
`{point}_x_px` et `{point}_y_px` pour chaque point, avec des noms en
snake_case anglais (`RShoulder` devient `right_shoulder`).
"""

import io
import re
from pathlib import Path

import pandas as pd

TRC_HEADER_LINES = 5
_NAMES_LINE = 3
_SIDE_PREFIX = re.compile(r"^(?P<side>[LR])(?=[A-Z])")
_CAMEL_BOUNDARY = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")


def to_point_name(trc_name: str) -> str:
    """Convertit un nom de point Sports2D en snake_case anglais.

    Exemples : `RShoulder` → `right_shoulder`, `LBigToe` → `left_big_toe`,
    `Neck` → `neck`.
    """
    side = ""
    match = _SIDE_PREFIX.match(trc_name)
    if match:
        side = "right_" if match["side"] == "R" else "left_"
        trc_name = trc_name[1:]
    return side + _CAMEL_BOUNDARY.sub("_", trc_name).lower()


def parse_trc(text: str) -> pd.DataFrame:
    """Convertit le contenu d'un fichier TRC 2D en tableau large de points.

    Les coordonnées Z sont ignorées. Une valeur absente reste NaN.
    """
    lines = text.splitlines()
    if len(lines) < TRC_HEADER_LINES:
        raise ValueError("Fichier TRC incomplet : en-tête de 5 lignes attendu.")
    names = [n for n in lines[_NAMES_LINE].split("\t")[2:] if n.strip()]
    if not names:
        raise ValueError("Fichier TRC sans nom de point (ligne 4).")

    columns = ["frame", "time_s"]
    for name in names:
        point = to_point_name(name.strip())
        columns += [f"{point}_x_px", f"{point}_y_px", f"{point}_z"]

    body = "\n".join(lines[TRC_HEADER_LINES:])
    data = pd.read_csv(
        io.StringIO(body),
        sep="\t",
        header=None,
        names=columns,
        usecols=range(len(columns)),
        skip_blank_lines=True,
    )
    data = data.drop(columns=[c for c in columns if c.endswith("_z")])
    data["frame"] = data["frame"].astype(int)
    return data.reset_index(drop=True)


def read_trc(path: Path) -> pd.DataFrame:
    """Lit un fichier TRC de Sports2D et renvoie le tableau large de points."""
    return parse_trc(Path(path).read_text(encoding="utf-8"))
