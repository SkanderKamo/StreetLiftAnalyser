import copy
from pathlib import Path

import pytest
import yaml

from streetlift.rules.knowledge import (
    RULES_DIR,
    SOURCES_FILE,
    ConfidenceLevel,
    CriterionKind,
    Exercise,
    Federation,
    KnowledgeError,
    Measurement,
    Phase,
    RuleCriterion,
    Status,
    check_sources,
    filter_criteria,
    load_criteria,
    load_criterion,
    parse_criterion,
    parse_source_ids,
)

VALID_DATA: dict = {
    "id": "isf_dip_depth",
    "exercise": "dip",
    "federation": "ISF",
    "criterion": "depth",
    "phases": ["bottom"],
    "description": "Épaule sous le coude.",
    "measurement": {
        "metric": "shoulder_below_elbow_ratio",
        "comparison": ">=",
        "threshold": 0.0,
        "unit": "ratio",
        "tolerance_source": "project",
        "rationale": "Marge pour l'erreur de la pose.",
    },
    "source": {
        "id": "isf-technical-rules-v6-1",
        "url": "https://example.org/isf.pdf",
        "section": "§ 4.2",
        "quote": "visibly below",
        "accessed": "2026-12-09",
    },
    "level": "regle",
    "status": "verifie",
}

SOURCES_MD = """# Sources

## Niveaux de confiance

| Niveau | Signification |
| --- | --- |
| `regle` | Règlement. |

## Liste

| Identifiant | Titre |
| --- | --- |
| `isf-technical-rules-v6-1` | ISF |
| `autre-source` | Autre |

## Après
| `hors-liste` | Ignorée |
"""


def with_changes(**changes: object) -> dict:
    data = copy.deepcopy(VALID_DATA)
    for dotted_key, value in changes.items():
        *parents, key = dotted_key.split("__")
        target = data
        for parent in parents:
            target = target[parent]
        if value is None:
            del target[key]
        else:
            target[key] = value
    return data


def write_yaml(directory: Path, name: str, data: dict) -> Path:
    path = directory / f"{name}.yaml"
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    return path


@pytest.fixture
def sources_file(tmp_path: Path) -> Path:
    path = tmp_path / "sources.md"
    path.write_text(SOURCES_MD, encoding="utf-8")
    return path


# --- Base réelle -----------------------------------------------------------


@pytest.fixture(scope="module")
def real_criteria() -> list[RuleCriterion]:
    return load_criteria(RULES_DIR, SOURCES_FILE)


def test_real_knowledge_base_loads_at_least_six_criteria(
    real_criteria: list[RuleCriterion],
) -> None:
    assert len(real_criteria) >= 6


@pytest.mark.parametrize("federation", list(Federation))
@pytest.mark.parametrize(
    ("exercise", "kind"),
    [
        (Exercise.PULLUP, CriterionKind.PULLUP_TOP),
        (Exercise.DIP, CriterionKind.DEPTH),
        (Exercise.DIP, CriterionKind.LOCKOUT),
    ],
)
def test_real_knowledge_base_covers_required_criteria(
    real_criteria: list[RuleCriterion],
    federation: Federation,
    exercise: Exercise,
    kind: CriterionKind,
) -> None:
    matches = [
        c
        for c in filter_criteria(
            real_criteria, exercise=exercise, federation=federation
        )
        if c.criterion == kind
    ]
    assert len(matches) == 1


def test_real_rule_criteria_come_from_rulebooks(
    real_criteria: list[RuleCriterion],
) -> None:
    assert all(c.level == ConfidenceLevel.REGLE for c in real_criteria)


def test_real_isf_criteria_are_verified_against_official_text(
    real_criteria: list[RuleCriterion],
) -> None:
    isf = filter_criteria(real_criteria, federation=Federation.ISF)
    assert all(c.status == Status.VERIFIE for c in isf)
    assert {c.source.id for c in isf} == {"isf-technical-rules-v6-1"}


def test_real_sources_file_lists_only_the_sources_table() -> None:
    source_ids = parse_source_ids(SOURCES_FILE.read_text(encoding="utf-8"))
    assert "isf-technical-rules-v6-1" in source_ids
    assert "regle" not in source_ids


# --- Validation d'un critère ----------------------------------------------


def test_parse_valid_criterion() -> None:
    criterion = parse_criterion(VALID_DATA)
    assert criterion.exercise == Exercise.DIP
    assert criterion.federation == Federation.ISF
    assert criterion.phases == (Phase.BOTTOM,)
    assert criterion.measurement.threshold == 0.0


@pytest.mark.parametrize(
    "changes",
    [
        {"level": "forum"},
        {"federation": "IPF"},
        {"exercise": "squat"},
        {"phases": []},
        {"phases": ["bottom", "bottom"]},
        {"description": None},
        {"source": None},
        {"source__url": "pas une url"},
        {"source__accessed": "hier"},
        {"measurement__comparison": "=="},
        {"measurement__unit": "cm"},
        {"measurement__metric": "elbow_angle_deg"},
        {"measurement__rationale": None},
        {"id": "isf_pullup_depth"},
        {"id": "ipf_dip_depth"},
        {"champ_inconnu": "x"},
    ],
    ids=lambda changes: next(iter(changes)),
)
def test_parse_rejects_invalid_criterion(changes: dict) -> None:
    with pytest.raises(KnowledgeError):
        parse_criterion(with_changes(**changes))


def test_rule_threshold_does_not_require_rationale() -> None:
    data = with_changes(
        measurement__tolerance_source="rule", measurement__rationale=None
    )
    assert parse_criterion(data).measurement.rationale is None


def test_criterion_is_immutable() -> None:
    criterion = parse_criterion(VALID_DATA)
    with pytest.raises(ValueError):
        criterion.status = Status.A_CONFIRMER  # type: ignore[misc]


@pytest.mark.parametrize(
    ("comparison", "value", "expected"),
    [
        (">=", 165.0, True),
        (">=", 164.9, False),
        (">", 165.0, False),
        ("<=", 165.0, True),
        ("<", 165.0, False),
        ("<", 120.0, True),
    ],
)
def test_measurement_accepts(comparison: str, value: float, expected: bool) -> None:
    measurement = Measurement(
        metric="elbow_angle_deg",
        comparison=comparison,  # type: ignore[arg-type]
        threshold=165.0,
        unit="deg",
        tolerance_source="rule",
    )
    assert measurement.accepts(value) is expected


def test_criterion_is_not_advisory_by_default() -> None:
    assert parse_criterion(VALID_DATA).advisory is False
    assert parse_criterion(with_changes(advisory=True)).advisory is True


# --- Lecture des fichiers ----------------------------------------------------


def test_load_criterion_reads_yaml(tmp_path: Path) -> None:
    path = write_yaml(tmp_path, "isf_dip_depth", VALID_DATA)
    assert load_criterion(path).id == "isf_dip_depth"


def test_load_criterion_requires_id_matching_file_name(tmp_path: Path) -> None:
    path = write_yaml(tmp_path, "isf_dip_profondeur", VALID_DATA)
    with pytest.raises(KnowledgeError, match="isf_dip_profondeur"):
        load_criterion(path)


def test_load_criterion_reports_unreadable_yaml(tmp_path: Path) -> None:
    path = tmp_path / "isf_dip_depth.yaml"
    path.write_text("id: [non fermé", encoding="utf-8")
    with pytest.raises(KnowledgeError, match="YAML illisible"):
        load_criterion(path)


def test_load_criteria_sorts_by_id(tmp_path: Path, sources_file: Path) -> None:
    rules_dir = tmp_path / "rules"
    rules_dir.mkdir()
    write_yaml(rules_dir, "isf_dip_depth", VALID_DATA)
    write_yaml(
        rules_dir,
        "isf_dip_lockout",
        with_changes(id="isf_dip_lockout", criterion="lockout"),
    )
    criteria = load_criteria(rules_dir, sources_file)
    assert [c.id for c in criteria] == ["isf_dip_depth", "isf_dip_lockout"]


def test_load_criteria_rejects_empty_directory(
    tmp_path: Path, sources_file: Path
) -> None:
    with pytest.raises(KnowledgeError, match="aucun critère"):
        load_criteria(tmp_path, sources_file)


def test_load_criteria_rejects_unknown_source(
    tmp_path: Path, sources_file: Path
) -> None:
    rules_dir = tmp_path / "rules"
    rules_dir.mkdir()
    write_yaml(rules_dir, "isf_dip_depth", with_changes(source__id="source-fantome"))
    with pytest.raises(KnowledgeError, match="source-fantome"):
        load_criteria(rules_dir, sources_file)


# --- Sources -----------------------------------------------------------------


def test_parse_source_ids_reads_only_list_section() -> None:
    assert parse_source_ids(SOURCES_MD) == {"isf-technical-rules-v6-1", "autre-source"}


def test_check_sources_accepts_declared_sources() -> None:
    check_sources([parse_criterion(VALID_DATA)], {"isf-technical-rules-v6-1"})


# --- Filtrage ----------------------------------------------------------------


def test_filter_criteria() -> None:
    dip_depth = parse_criterion(VALID_DATA)
    dip_lockout = parse_criterion(
        with_changes(id="isf_dip_lockout", criterion="lockout", phases=["start", "end"])
    )
    pullup_top = parse_criterion(
        with_changes(
            id="wsf_pullup_top",
            exercise="pullup",
            federation="WSF",
            criterion="pullup_top",
            phases=["top"],
        )
    )
    criteria = [dip_depth, dip_lockout, pullup_top]

    assert filter_criteria(criteria) == criteria
    assert filter_criteria(criteria, exercise=Exercise.DIP) == [dip_depth, dip_lockout]
    assert filter_criteria(criteria, federation=Federation.WSF) == [pullup_top]
    assert filter_criteria(criteria, phase=Phase.END) == [dip_lockout]
    assert (
        filter_criteria(criteria, exercise=Exercise.PULLUP, federation=Federation.ISF)
        == []
    )
