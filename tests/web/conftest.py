"""Web fixtures: a real app on a temporary SQLite file, a fixed clock and inline jobs."""

import html
from collections.abc import Iterator
from dataclasses import dataclass

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.accounts.models import User
from app.config import Settings
from app.factory import create_app
from app.jobs.runner import InlineExecutor
from app.llm.fake import FakeModelClient
from tests.helpers import TEST_BCRYPT_ROUNDS, TEST_PASSWORD, TEST_SECRET, FixedClock
from tests.ingestion.site.fakes import FakeInternet

HTMX = {"HX-Request": "true"}


def text(response) -> str:
    """The page as a user reads it (autoescape turns ' into &#39;)."""
    return html.unescape(response.text)
TEST_GEMINI_KEY = "test-gemini-key-never-logged-0123456789"


def make_settings(tmp_path, **overrides) -> Settings:
    values = {
        "session_secret": TEST_SECRET,
        "bcrypt_rounds": TEST_BCRYPT_ROUNDS,
        "database_url": f"sqlite:///{tmp_path / 'web.db'}",
        "gemini_api_key": TEST_GEMINI_KEY,
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


@dataclass
class Web:
    app: FastAPI
    client: TestClient
    clock: FixedClock
    model: FakeModelClient  # U2: every test app uses the fake model (consistency check r1)
    internet: FakeInternet  # U2: and a fake internet; an empty one makes every fetch fail

    def db(self) -> Session:
        return self.app.state.session_factory()

    def login(self, user: User, password: str = TEST_PASSWORD):
        self.client.post("/logout")
        response = self.client.post(
            "/login", data={"email": user.email, "password": password}, follow_redirects=False
        )
        assert response.status_code == 303, response.text
        return response

    def logout(self) -> None:
        self.client.post("/logout")

    def get(self, url: str, **kwargs):
        return self.client.get(url, follow_redirects=False, **kwargs)

    def post(self, url: str, data: dict | None = None, **kwargs):
        return self.client.post(url, data=data or {}, follow_redirects=False, **kwargs)


def start(tmp_path, clock: FixedClock, *, raise_errors: bool = True, **settings) -> Iterator[Web]:
    config = make_settings(tmp_path, **settings)
    model = FakeModelClient(config.gemini_embedding_dim)
    internet = FakeInternet()
    # U5: chat answers use the same fake, so a test scripts one queue (U5 NFR Design 2).
    app = create_app(config, clock, InlineExecutor(), model_client=model,
                     fetcher_factory=internet.factory(), chat_model_client=model)
    with TestClient(app, raise_server_exceptions=raise_errors) as client:
        yield Web(app, client, clock, model, internet)


@pytest.fixture
def web(tmp_path, clock) -> Iterator[Web]:
    yield from start(tmp_path, clock)


@pytest.fixture
def db(web) -> Iterator[Session]:
    session = web.db()
    yield session
    session.close()
