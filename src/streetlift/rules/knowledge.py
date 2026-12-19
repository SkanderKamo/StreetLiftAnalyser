"""Chargement et validation de la base documentaire `knowledge/`.

Chaque critère de règlement est décrit dans un fichier YAML de
`knowledge/rules/`. Ce module les lit, les valide avec pydantic et vérifie
que chaque source citée figure dans `knowledge/sources.md`.
"""

import re
from collections.abc import Iterable
from datetime import date
from enum import StrEnum
from pathlib import Path
from typing import Literal, Self

import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    ValidationError,
    model_validator,
)

ROOT_DIR = Path(__file__).resolve().parents[3]
KNOWLEDGE_DIR = ROOT_DIR / "knowledge"
RULES_DIR = KNOWLEDGE_DIR / "rules"
SOURCES_FILE = KNOWLEDGE_DIR / "sources.md"

ID_PATTERN = r"^[a-z0-9]+(?:[_-][a-z0-9]+)*$"
_SOURCE_ROW = re.compile(r"^\|\s*`(?P<id>[^`]+)`\s*\|")


class Exercise(StrEnum):
    """Exercice concerné par un critère."""

    DIP = "dip"
    PULLUP = "pullup"


class Federation(StrEnum):
    """Fédération dont le règlement définit le critère."""

    WSF = "WSF"
    ISF = "ISF"


class CriterionKind(StrEnum):
    """Nature du critère."""

    PULLUP_TOP = "pullup_top"
    DEPTH = "depth"
    HIP_DEPTH = "hip_depth"
    LOCKOUT = "lockout"
    SHOULDER_DEPRESSION = "shoulder_depression"


class Phase(StrEnum):
    """Moment de la répétition où le critère est vérifié."""

    START = "start"
    BOTTOM = "bottom"
    TOP = "top"
    END = "end"


class ConfidenceLevel(StrEnum):
    """Niveau de confiance d'une source (voir `knowledge/sources.md`)."""

    REGLE = "regle"
    ETUDE = "etude"
    COACH = "coach"


class Status(StrEnum):
    """État de vérification du critère par rapport au texte officiel."""

    VERIFIE = "verifie"
    A_CONFIRMER = "a_confirmer"


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Measurement(_Frozen):
    """Grandeur mesurée sur la pose et seuil d'acceptation.

    `tolerance_source` dit d'où vient le seuil : `rule` s'il est écrit dans le
    règlement, `project` s'il s'agit d'un choix du projet (tolérance pour les
    erreurs de la pose et pour les pratiquants débutants).
    """

    metric: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    comparison: Literal[">=", ">", "<=", "<"]
    threshold: float
    unit: Literal["deg", "ratio"]
    tolerance_source: Literal["rule", "project"]
    rationale: str | None = None

    @model_validator(mode="after")
    def _check_consistency(self) -> Self:
        if not self.metric.endswith(f"_{self.unit}"):
            raise ValueError(
                f"le nom de la mesure '{self.metric}' doit finir par '_{self.unit}'"
            )
        if self.tolerance_source == "project" and not self.rationale:
            raise ValueError("un seuil choisi par le projet doit être justifié")
        return self

    def accepts(self, value: float) -> bool:
        """Indique si une valeur mesurée respecte le seuil."""
        match self.comparison:
            case ">=":
                return value >= self.threshold
            case ">":
                return value > self.threshold
            case "<=":
                return value <= self.threshold
            case "<":
                return value < self.threshold


class SourceRef(_Frozen):
    """Référence précise vers une source de `knowledge/sources.md`."""

    id: str = Field(pattern=ID_PATTERN)
    url: HttpUrl
    section: str = Field(min_length=1)
    quote: str = Field(min_length=1, max_length=200)
    accessed: date


class RuleCriterion(_Frozen):
    """Critère de validité d'une répétition, tiré d'un règlement.

    Un critère `advisory` est vérifié et affiché comme avertissement, mais ne
    compte pas dans le verdict : sa mesure n'est pas assez fiable pour
    refuser une répétition.
    """

    id: str = Field(pattern=r"^(wsf|isf)_(dip|pullup)_[a-z_]+$")
    exercise: Exercise
    federation: Federation
    criterion: CriterionKind
    phases: tuple[Phase, ...] = Field(min_length=1)
    description: str = Field(min_length=1)
    measurement: Measurement
    source: SourceRef
    level: ConfidenceLevel
    status: Status
    advisory: bool = False
    notes: str | None = None

    @model_validator(mode="after")
    def _check_consistency(self) -> Self:
        prefix = f"{self.federation.value.lower()}_{self.exercise.value}_"
        if not self.id.startswith(prefix):
            raise ValueError(f"l'identifiant '{self.id}' doit commencer par '{prefix}'")
        if len(set(self.phases)) != len(self.phases):
            raise ValueError("les phases ne doivent pas se répéter")
        return self


class KnowledgeError(ValueError):
    """Erreur de contenu dans la base documentaire."""


def parse_criterion(data: object, *, origin: str = "<données>") -> RuleCriterion:
    """Valide un critère déjà lu sous forme de dictionnaire."""
    try:
        return RuleCriterion.model_validate(data)
    except ValidationError as error:
        raise KnowledgeError(f"{origin} : critère invalide\n{error}") from error


def load_criterion(path: Path) -> RuleCriterion:
    """Lit et valide un fichier YAML de critère.

    L'identifiant du critère doit être égal au nom du fichier sans extension.
    """
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        raise KnowledgeError(f"{path.name} : YAML illisible\n{error}") from error
    criterion = parse_criterion(data, origin=path.name)
    if criterion.id != path.stem:
        raise KnowledgeError(
            f"{path.name} : l'identifiant '{criterion.id}' doit être '{path.stem}'"
        )
    return criterion


def parse_source_ids(markdown: str, section: str = "Liste") -> set[str]:
    """Extrait les identifiants de source du tableau de `sources.md`.

    Seules les lignes de la section `## {section}` comptent ; une ligne de
    source commence par `` | `identifiant` | ``.
    """
    source_ids: set[str] = set()
    in_section = False
    for line in markdown.splitlines():
        if line.startswith("## "):
            in_section = line[3:].strip() == section
        elif in_section and (match := _SOURCE_ROW.match(line.strip())):
            source_ids.add(match["id"])
    return source_ids


def check_sources(criteria: Iterable[RuleCriterion], source_ids: set[str]) -> None:
    """Vérifie que chaque critère cite une source déclarée."""
    missing = sorted(
        f"{criterion.id} -> {criterion.source.id}"
        for criterion in criteria
        if criterion.source.id not in source_ids
    )
    if missing:
        raise KnowledgeError("sources absentes de sources.md : " + ", ".join(missing))


def load_criteria(
    rules_dir: Path = RULES_DIR, sources_file: Path = SOURCES_FILE
) -> list[RuleCriterion]:
    """Charge tous les critères d'un dossier, triés par identifiant.

    Les identifiants sont uniques car chacun est égal au nom de son fichier.
    Vérifie aussi que chaque source citée est déclarée dans `sources.md`.
    """
    criteria = [load_criterion(path) for path in sorted(rules_dir.glob("*.yaml"))]
    if not criteria:
        raise KnowledgeError(f"aucun critère trouvé dans {rules_dir}")
    source_ids = parse_source_ids(sources_file.read_text(encoding="utf-8"))
    check_sources(criteria, source_ids)
    return criteria


def filter_criteria(
    criteria: Iterable[RuleCriterion],
    *,
    exercise: Exercise | None = None,
    federation: Federation | None = None,
    phase: Phase | None = None,
) -> list[RuleCriterion]:
    """Garde les critères qui correspondent à tous les filtres donnés."""
    return [
        criterion
        for criterion in criteria
        if (exercise is None or criterion.exercise == exercise)
        and (federation is None or criterion.federation == federation)
        and (phase is None or phase in criterion.phases)
    ]
