"""Catalogue des clips de compétition des athlètes de référence.

`data/reference/clips.yaml` sert à la fois de journal de recherche (chaque
clip trouvé, retenu ou écarté, avec la raison) et de métadonnées de source
pour les angles de référence extraits plus tard. Aucune vidéo n'est stockée :
seule l'URL de la page publique où l'essai est visible est notée.
"""

import datetime as dt
from collections import Counter
from collections.abc import Iterable
from enum import StrEnum
from pathlib import Path
from typing import Self

import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    ValidationError,
    model_validator,
)

from streetlift.rules.knowledge import Exercise

ROOT_DIR = Path(__file__).resolve().parents[3]
CLIPS_FILE = ROOT_DIR / "data" / "reference" / "clips.yaml"

CLIP_ID_PATTERN = r"^[a-z]+(?:_[a-z0-9]+)+$"


class View(StrEnum):
    """Angle de prise de vue de l'essai."""

    PROFILE = "profile"
    THREE_QUARTER = "three_quarter"
    FRONT = "front"
    UNKNOWN = "unknown"


class ClipStatus(StrEnum):
    """Étape du tri d'un clip."""

    CANDIDATE = "candidate"
    RETAINED = "retained"
    REJECTED = "rejected"


class Clip(BaseModel):
    """Essai de compétition repéré dans une vidéo publique.

    Un clip `candidate` peut avoir des champs inconnus (vue non vérifiée,
    moment de l'essai pas encore repéré). Un clip `retained` est complet et
    filmé de profil : c'est celui que le propriétaire récupère dans
    `data/raw/<id>.mp4`. Un clip `rejected` donne toujours sa raison.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(pattern=CLIP_ID_PATTERN)
    athlete: str = Field(min_length=1)
    exercise: Exercise
    load_kg: float | None = Field(default=None, gt=0)
    competition: str = Field(min_length=1)
    date: dt.date | None = None
    url: HttpUrl
    start_s: float | None = Field(default=None, ge=0)
    end_s: float | None = Field(default=None, gt=0)
    view: View
    status: ClipStatus
    reason: str | None = None
    notes: str | None = None

    @model_validator(mode="after")
    def _check_consistency(self) -> Self:
        if f"_{self.exercise.value}_" not in f"{self.id}_":
            raise ValueError(
                f"l'identifiant '{self.id}' doit contenir '_{self.exercise.value}'"
            )
        if (self.start_s is None) != (self.end_s is None):
            raise ValueError("start_s et end_s vont ensemble")
        if (
            self.start_s is not None
            and self.end_s is not None
            and (self.end_s <= self.start_s)
        ):
            raise ValueError("end_s doit être après start_s")
        if self.status == ClipStatus.REJECTED and not self.reason:
            raise ValueError("un clip écarté doit donner sa raison (reason)")
        if self.status == ClipStatus.RETAINED:
            missing = [
                name
                for name in ("load_kg", "date", "start_s", "end_s")
                if getattr(self, name) is None
            ]
            if missing:
                raise ValueError(
                    "un clip retenu doit être complet, il manque : "
                    + ", ".join(missing)
                )
            if self.view != View.PROFILE:
                raise ValueError("un clip retenu doit être filmé de profil")
        return self

    @property
    def duration_s(self) -> float | None:
        """Durée de l'essai dans la vidéo, si son moment est connu."""
        if self.start_s is None or self.end_s is None:
            return None
        return self.end_s - self.start_s


class ClipCatalog(BaseModel):
    """Contenu de `clips.yaml` : date de la recherche et liste des clips."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    searched: dt.date
    clips: tuple[Clip, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _check_unique_ids(self) -> Self:
        counts = Counter(clip.id for clip in self.clips)
        duplicates = sorted(clip_id for clip_id, n in counts.items() if n > 1)
        if duplicates:
            raise ValueError("identifiants en double : " + ", ".join(duplicates))
        return self


class ClipCatalogError(ValueError):
    """Erreur de contenu dans le catalogue des clips."""


def parse_catalog(data: object, *, origin: str = "<données>") -> ClipCatalog:
    """Valide un catalogue déjà lu sous forme de dictionnaire."""
    try:
        return ClipCatalog.model_validate(data)
    except ValidationError as error:
        raise ClipCatalogError(f"{origin} : catalogue invalide\n{error}") from error


def load_catalog(path: Path = CLIPS_FILE) -> ClipCatalog:
    """Lit et valide le fichier YAML du catalogue."""
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        raise ClipCatalogError(f"{path.name} : YAML illisible\n{error}") from error
    return parse_catalog(data, origin=path.name)


def filter_clips(
    clips: Iterable[Clip],
    *,
    athlete: str | None = None,
    exercise: Exercise | None = None,
    status: ClipStatus | None = None,
) -> list[Clip]:
    """Garde les clips qui correspondent à tous les filtres donnés."""
    return [
        clip
        for clip in clips
        if (athlete is None or clip.athlete == athlete)
        and (exercise is None or clip.exercise == exercise)
        and (status is None or clip.status == status)
    ]


def raw_video_path(clip: Clip, raw_dir: Path = ROOT_DIR / "data" / "raw") -> Path:
    """Chemin où le propriétaire range la vidéo d'un clip retenu (hors Git)."""
    return raw_dir / f"{clip.id}.mp4"
