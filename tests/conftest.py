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


# --- No network in tests (U2-TEST-1; U1 consistency check r1) -------------------------------

import ipaddress as _ipaddress  # noqa: E402
import socket as _socket  # noqa: E402

_real_connect = _socket.socket.connect
_real_getaddrinfo = _socket.getaddrinfo
_LOCAL_NAMES = {"localhost", "testserver", "127.0.0.1", "::1"}


def _is_loopback(host) -> bool:
    if host in _LOCAL_NAMES:
        return True
    try:
        return _ipaddress.ip_address(str(host).split("%")[0]).is_loopback
    except ValueError:
        return False


def _guarded_connect(self, address):
    host = address[0] if isinstance(address, tuple) else address
    if self.family in (_socket.AF_INET, _socket.AF_INET6) and not _is_loopback(host):
        raise RuntimeError(f"Tests must not use the network (connect to {host!r})")
    return _real_connect(self, address)


def _guarded_getaddrinfo(host, *args, **kwargs):
    if host is not None and not _is_loopback(host):
        raise RuntimeError(f"Tests must not use the network (DNS lookup of {host!r})")
    return _real_getaddrinfo(host, *args, **kwargs)


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    monkeypatch.setattr(_socket.socket, "connect", _guarded_connect)
    monkeypatch.setattr(_socket, "getaddrinfo", _guarded_getaddrinfo)
