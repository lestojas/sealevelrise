"""Smoke test for the package scaffolding.

Confirms the package and its module structure import correctly and that the
Hypothesis min-100-examples profile is active. Real behavior is tested by the
tasks that implement each module.
"""

import importlib

from hypothesis import settings


def test_package_imports():
    pkg = importlib.import_module("coastal_estimation")
    assert pkg.__version__ == "0.1.0"


def test_expected_modules_exist():
    for module in (
        "models",
        "water_level",
        "inundation",
        "uncertainty",
        "observed",
        "dem",
        "build",
    ):
        importlib.import_module(f"coastal_estimation.{module}")


def test_hypothesis_profile_runs_at_least_100_examples():
    # The active profile must satisfy the design's >= 100 iterations rule.
    assert settings().max_examples >= 100
