"""Shared pytest + Hypothesis configuration.

Registers a Hypothesis profile that runs at least 100 examples per property
test, as required by the design (each of the 10 correctness properties runs a
minimum of 100 iterations). The profile is activated by default; override with
the ``HYPOTHESIS_PROFILE`` environment variable if needed.
"""

import os

from hypothesis import HealthCheck, settings

# Minimum 100 iterations per property test (design requirement).
settings.register_profile(
    "ci",
    max_examples=100,
    deadline=None,  # DEM/raster operations can be slow; don't fail on per-example time.
    suppress_health_check=[HealthCheck.too_slow],
)

# A quicker profile for local iteration; still meets the >= 100 example floor.
settings.register_profile("dev", max_examples=100, deadline=None)

settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "ci"))
