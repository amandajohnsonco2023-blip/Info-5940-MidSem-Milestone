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


# --- Fixtures shared by every unit -----------------------------------------------------------

import pytest  # noqa: E402

from tests.helpers import FixedClock, new_engine  # noqa: E402


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock()


@pytest.fixture
def engine(tmp_path):
    engine = new_engine(tmp_path)
    yield engine
    engine.dispose()


@pytest.fixture
def session_factory(engine):
    from app.db import make_session_factory

    return make_session_factory(engine)


@pytest.fixture
def session(session_factory):
    session = session_factory()
    yield session
    session.close()
