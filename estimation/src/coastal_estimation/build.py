"""Offline batch build — precompute the static JSON for the frontend.

Stub for Task 11. Will orchestrate the full offline build: for all 20 areas x 5
years x 3 scenarios, resolve the DEM, compute the water level, run the
inundation estimate + uncertainty, and write ``areas.json``, ``estimates.json``,
and ``observations.json`` into the shared ``data/`` directory.

The ``main`` function below is the entry point registered as the
``coastal-build`` console script in ``pyproject.toml``.
"""

from __future__ import annotations


def main() -> None:
    """Run the offline batch build.

    Not implemented yet — filled in by Task 11.
    """
    raise NotImplementedError(
        "The offline batch build is implemented in Task 11 of the plan."
    )


if __name__ == "__main__":
    main()
