"""Settings read from a copied `.env.example` (U2 fix made on the U3 branch, for U2-owner
review). Before the fix, GEMINI_EMBEDDING_DIM=3072 in `.env` stopped startup because
`Literal[768, 1536, 3072]` rejects the text "3072"; earlier tests passed numbers directly."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.config import get_settings

ROOT = Path(__file__).resolve().parents[2]
SECRET = "z" * 40


def env_keys() -> list[str]:
    lines = (ROOT / ".env.example").read_text().splitlines()
    return [line.split("=", 1)[0] for line in lines if "=" in line and not line.startswith("#")]


@pytest.fixture
def from_dotenv(monkeypatch, tmp_path):
    """Run get_settings() in a folder holding `.env`, with no overriding environment variables."""
    for key in env_keys():
        monkeypatch.delenv(key, raising=False)
    monkeypatch.chdir(tmp_path)

    def load(text: str):
        (tmp_path / ".env").write_text(text)
        get_settings.cache_clear()
        try:
            return get_settings()
        finally:
            get_settings.cache_clear()

    return load


def copied_example() -> str:
    lines = []
    for line in (ROOT / ".env.example").read_text().splitlines():
        if line.startswith("SESSION_SECRET="):
            line = f"SESSION_SECRET={SECRET}"
        elif line.startswith("GEMINI_API_KEY="):
            line = "GEMINI_API_KEY="
        lines.append(line)
    return "\n".join(lines) + "\n"


def test_a_copied_env_example_starts(from_dotenv):
    settings = from_dotenv(copied_example())
    assert settings.gemini_embedding_dim == 3072
    assert settings.gemini_api_key is None


@pytest.mark.parametrize("text, expected", [("768", 768), (" 1536 ", 1536), ("3072", 3072)])
def test_embedding_dimension_from_text(from_dotenv, text, expected):
    env = copied_example().replace("GEMINI_EMBEDDING_DIM=3072", f"GEMINI_EMBEDDING_DIM={text}")
    assert from_dotenv(env).gemini_embedding_dim == expected


@pytest.mark.parametrize("text", ["1000", "abc", ""])
def test_other_dimensions_are_refused(from_dotenv, text):
    env = copied_example().replace("GEMINI_EMBEDDING_DIM=3072", f"GEMINI_EMBEDDING_DIM={text}")
    with pytest.raises(ValidationError):
        from_dotenv(env)


def test_u4_settings_from_a_copied_env_example(from_dotenv):
    """U4 tech-stack-decisions 2.1: timeout 60 (U4-REL-2), thin threshold 2, budget 150 s."""
    settings = from_dotenv(copied_example())
    assert settings.gemini_timeout_seconds == 60
    assert settings.thin_threshold == 2
    assert settings.guide_time_budget_seconds == 150


@pytest.mark.parametrize("line", ["THIN_THRESHOLD=0", "GUIDE_TIME_BUDGET_SECONDS=10"])
def test_u4_settings_limits(from_dotenv, line):
    key = line.split("=")[0]
    env = "\n".join(row for row in copied_example().splitlines() if not row.startswith(key + "="))
    with pytest.raises(ValidationError):
        from_dotenv(env + "\n" + line + "\n")


def test_u5_settings_from_a_copied_env_example(from_dotenv):
    """U5 tech-stack-decisions 2: chat time budget 15 s (U5-PERF-4), chat timeout 30 s
    (U5-REL-1)."""
    settings = from_dotenv(copied_example())
    assert settings.chat_time_budget_seconds == 15
    assert settings.chat_model_timeout_seconds == 30


@pytest.mark.parametrize(
    "line",
    [
        "CHAT_TIME_BUDGET_SECONDS=4",
        "CHAT_TIME_BUDGET_SECONDS=61",
        "CHAT_MODEL_TIMEOUT_SECONDS=4",
        "CHAT_MODEL_TIMEOUT_SECONDS=121",
    ],
)
def test_u5_settings_limits(from_dotenv, line):
    key = line.split("=")[0]
    env = "\n".join(row for row in copied_example().splitlines() if not row.startswith(key + "="))
    with pytest.raises(ValidationError):
        from_dotenv(env + "\n" + line + "\n")


def test_reports_folder_is_ignored():
    """U5-EVAL-2: evaluation reports are git-ignored unless added explicitly."""
    from pathlib import Path

    ignored = Path(__file__).resolve().parents[2].joinpath(".gitignore").read_text().splitlines()
    assert "reports/" in ignored
