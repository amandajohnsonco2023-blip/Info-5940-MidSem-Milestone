"""Pure modules import no database, framework or clock code (U1-MAINT-1, T2)."""

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PURE_MODULES = [
    "app/accounts/rules.py",
    "app/courses/rules.py",
    "app/courses/enums.py",
    "app/jobs/enums.py",
    "app/web/permissions.py",
    "app/web/timefmt.py",
    "app/web/markdown.py",
]
FORBIDDEN = ("sqlmodel", "sqlalchemy", "fastapi", "starlette", "app.clock", "app.db")


def imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text())
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


@pytest.mark.parametrize("module", PURE_MODULES)
def test_pure_module_has_no_framework_imports(module):
    for name in imported_modules(ROOT / module):
        assert not name.startswith(FORBIDDEN), f"{module} imports {name}"


# U2 pure modules: also no network or SDK imports (NFR design UT4; U2-MAINT-1).
U2_PURE_MODULES = [
    "app/llm/types.py",
    "app/llm/prompting.py",
    "app/ingestion/limits.py",
    "app/ingestion/parsing.py",
    "app/ingestion/chunking.py",
    "app/ingestion/suggest.py",
    "app/ingestion/vectors.py",
    "app/sources/enums.py",
    "app/sources/rules.py",
    "app/sources/presenter.py",
    "app/sources/views.py",
    "app/ingestion/site/limits.py",
    "app/ingestion/site/urls.py",
    "app/ingestion/site/robots.py",
    "app/ingestion/site/outline.py",
]
U2_FORBIDDEN = (*FORBIDDEN, "httpx", "google", "bs4")


@pytest.mark.parametrize("module", U2_PURE_MODULES)
def test_u2_pure_module_has_no_framework_or_network_imports(module):
    for name in imported_modules(ROOT / module):
        assert not name.startswith(U2_FORBIDDEN), f"{module} imports {name}"


# U3 pure modules (C7, C8, C11): same rule as U2's (plan Step 4).
U3_PURE_MODULES = [
    "app/trust/enums.py",
    "app/trust/weighting.py",
    "app/trust/rules.py",
    "app/trust/views.py",
    "app/retrieval/scoring.py",
    "app/retrieval/views.py",
    "app/conflicts/enums.py",
    "app/conflicts/decisions.py",
    "app/conflicts/grouping.py",
    "app/conflicts/views.py",
]


@pytest.mark.parametrize("module", U3_PURE_MODULES)
def test_u3_pure_module_has_no_framework_or_network_imports(module):
    for name in imported_modules(ROOT / module):
        assert not name.startswith(U2_FORBIDDEN), f"{module} imports {name}"


# U4 pure modules (plan Step 3): same rule as U2's and U3's.
U4_PURE_MODULES = [
    "app/coverage/gaps.py",
    "app/coverage/report.py",
    "app/agent/limits.py",
    "app/agent/errors.py",
    "app/agent/progress.py",
    "app/agent/citations.py",
    "app/agent/messages.py",
    "app/guides/scopes.py",
    "app/guides/document.py",
    "app/guides/compare.py",
    "app/guides/assembly.py",
]


@pytest.mark.parametrize("module", U4_PURE_MODULES)
def test_u4_pure_module_has_no_framework_or_network_imports(module):
    for name in imported_modules(ROOT / module):
        assert not name.startswith(U2_FORBIDDEN), f"{module} imports {name}"


def test_gaps_imports_nothing_from_the_app():
    """U4-MAINT-1: gaps.py is shared with U5 and the evaluation script."""
    assert not any(n.startswith("app") for n in imported_modules(ROOT / "app/coverage/gaps.py"))


@pytest.mark.parametrize("package", ["app/agent", "app/guides", "app/coverage"])
def test_u4_never_imports_the_gemini_sdk(package):
    """U4-MAINT-1: only app/llm/ talks to Gemini."""
    for path in (ROOT / package).rglob("*.py"):
        for name in imported_modules(path):
            assert not name.startswith("google"), f"{path} imports {name}"


# U5 pure modules (plan Step 7; U5-MAINT-1): same rule as U2-U4.
U5_PURE_MODULES = [
    "app/chat/outcome.py",
    "app/chat/history.py",
    "app/chat/titles.py",
    "app/chat/model_pair.py",
    "app/coverage/rows.py",
    "app/coverage/analysis_plan.py",
    "app/evaluation/manifest.py",
    "app/evaluation/generation.py",
    "app/evaluation/matching.py",
]


@pytest.mark.parametrize("module", U5_PURE_MODULES)
def test_u5_pure_module_has_no_framework_or_network_imports(module):
    for name in imported_modules(ROOT / module):
        assert not name.startswith(U2_FORBIDDEN), f"{module} imports {name}"


@pytest.mark.parametrize("package", ["app/chat", "app/coverage", "app/evaluation"])
def test_u5_never_imports_the_gemini_sdk(package):
    """Only app/llm/ talks to Gemini (U2-MAINT-1)."""
    for path in (ROOT / package).rglob("*.py"):
        for name in imported_modules(path):
            assert not name.startswith("google"), f"{path} imports {name}"
