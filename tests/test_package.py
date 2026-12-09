import importlib

import pytest

import streetlift


def test_package_exposes_version() -> None:
    assert isinstance(streetlift.__version__, str)
    assert streetlift.__version__.count(".") == 2


@pytest.mark.parametrize("subpackage", ["pose", "reps", "rules", "compare"])
def test_subpackages_are_importable(subpackage: str) -> None:
    module = importlib.import_module(f"streetlift.{subpackage}")
    assert module.__doc__
