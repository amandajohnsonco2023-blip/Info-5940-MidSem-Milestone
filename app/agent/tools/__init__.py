"""The seven agent tools (BR-U4-2.4)."""

from app.agent.registry import ToolRegistry, ToolSpec
from app.agent.tools import conflicts, course, coverage, retrieval

ALL_SPECS: tuple[ToolSpec, ...] = (*course.SPECS, *retrieval.SPECS, *conflicts.SPECS,
                                   *coverage.SPECS)
TOOL_NAMES = frozenset(spec.name for spec in ALL_SPECS)


def build_registry() -> ToolRegistry:
    return ToolRegistry(ALL_SPECS)
