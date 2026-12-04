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
