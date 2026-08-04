"""Loaders for the static data registries (``areas.json``, ``scenarios.json``).

The two registries live in the shared ``data/`` directory at the repository
root (the same folder the frontend fetches from). These helpers read those
files and turn each record into the corresponding dataclass from
:mod:`coastal_estimation.models`, so the rest of the Python code — and the
registry validation tests — work with typed objects rather than raw dicts.

Keeping the path resolution here (rather than sprinkled through the code) means
there is a single place that knows where the data lives.
"""

from __future__ import annotations

import json
from pathlib import Path

from .models import CoastalArea, SlrScenario

# ``registry.py`` lives at:
#   <repo>/estimation/src/coastal_estimation/registry.py
# The shared data directory is at <repo>/data, i.e. four parents up + "data".
_REPO_ROOT = Path(__file__).resolve().parents[3]
DATA_DIR = _REPO_ROOT / "data"


def _load_json(path: Path):
    """Read and parse a JSON file, raising a clear error if it is missing."""
    if not path.exists():
        raise FileNotFoundError(f"Expected data file not found: {path}")
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def load_areas(data_dir: Path | None = None) -> list[CoastalArea]:
    """Load ``areas.json`` into a list of :class:`CoastalArea` objects.

    Parameters
    ----------
    data_dir:
        Optional override for the directory containing ``areas.json`` (useful in
        tests). Defaults to the shared repo-level ``data/`` directory.
    """
    directory = data_dir or DATA_DIR
    records = _load_json(directory / "areas.json")
    return [CoastalArea.from_dict(r) for r in records]


def load_scenarios(data_dir: Path | None = None) -> list[SlrScenario]:
    """Load ``scenarios.json`` into a list of :class:`SlrScenario` objects."""
    directory = data_dir or DATA_DIR
    records = _load_json(directory / "scenarios.json")
    return [SlrScenario.from_dict(r) for r in records]
