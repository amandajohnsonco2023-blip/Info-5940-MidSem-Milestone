"""Shared test setup: Hypothesis profiles (PBT-08) and fixtures used by every unit."""

import os

from hypothesis import HealthCheck, settings

# Profiles from tech-stack-decisions.md 4.2. Shrinking is never disabled.
settings.register_profile("dev", max_examples=100)
settings.register_profile(
    "ci",
    max_examples=200,
    derandomize=True,
    print_blob=True,
    suppress_health_check=[HealthCheck.too_slow],
)
settings.load_profile(os.getenv("HYPOTHESIS_PROFILE", "dev"))
