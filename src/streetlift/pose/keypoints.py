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
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pandas as pd

TRC_HEADER_LINES = 5
# Part minimale de points détectés pour qu'une image compte comme « présente ».
MIN_VISIBLE_POINTS_RATIO = 0.5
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


def visible_frames_mask(keypoints: pd.DataFrame) -> pd.Series:
    """Indique les images où la personne est détectée.

    Une image compte si au moins `MIN_VISIBLE_POINTS_RATIO` des points ont des
    coordonnées valides. Sports2D écrit des zéros pour une personne qu'il
    écarte : un point en (0, 0) est donc considéré comme absent.
    """
    x = keypoints.filter(regex=r"_x_px$").to_numpy(dtype=float)
    y = keypoints.filter(regex=r"_y_px$").to_numpy(dtype=float)
    if x.shape[1] == 0:
        return pd.Series(False, index=keypoints.index)
    valid = ~np.isnan(x) & ~np.isnan(y) & ~((x == 0) & (y == 0))
    return pd.Series(valid.mean(axis=1) >= MIN_VISIBLE_POINTS_RATIO, keypoints.index)


def select_main_person(tracks: Sequence[pd.DataFrame]) -> int:
    """Renvoie l'indice de la piste présente sur le plus d'images.

    Sur une vidéo filmée en salle, le pratiquant est la personne suivie le
    plus longtemps ; les passants et les pistes coupées sont plus brefs. En
    cas d'égalité, la première piste l'emporte.
    """
    if not tracks:
        raise ValueError("Aucune piste de personne à départager.")
    counts = [int(visible_frames_mask(track).sum()) for track in tracks]
    return int(np.argmax(counts))


def fill_short_gaps(keypoints: pd.DataFrame, max_gap_s: float) -> pd.DataFrame:
    """Comble par interpolation linéaire les trous de `max_gap_s` au plus.

    Chaque coordonnée est traitée seule. Seuls les trous encadrés par deux
    valeurs connues sont comblés : un trou plus long, ou en début ou fin de
    série, reste NaN pour ne pas inventer de mouvement. Sports2D compte sa
    limite en images ; la donner en secondes rend le comblement indépendant
    de la fréquence de la vidéo.
    """
    filled = keypoints.copy()
    time_s = keypoints["time_s"].to_numpy(dtype=float)
    for column in keypoints.filter(regex=r"_(x|y)_px$").columns:
        values = keypoints[column].to_numpy(dtype=float)
        known = np.flatnonzero(np.isfinite(values))
        if known.size < 2:
            continue
        result = values.copy()
        for before, after in zip(known[:-1], known[1:], strict=True):
            if after - before > 1 and time_s[after] - time_s[before] <= max_gap_s:
                gap = slice(before + 1, after)
                result[gap] = np.interp(
                    time_s[gap], time_s[[before, after]], values[[before, after]]
                )
        filled[column] = result
    return filled
