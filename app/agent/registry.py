"""The only place tools run (BR-U4-2.1, BR-U4-2.10; NFR Design AR4).

`ToolRegistry.call` never raises for bad arguments or tool failures: it returns a tool error the
model can read and correct. Only model errors (`ModelUnavailableError`, `ModelOutputError`) are
re-raised, because they end the run (BR-U4-1.6).
"""

import logging
import time
from collections.abc import Callable, Collection
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ValidationError

from app.agent.context import ToolContext
from app.errors import NotFound, ValidationFailed
from app.llm.types import ModelOutputError, ModelUnavailableError, ToolDeclaration

log = logging.getLogger(__name__)

MSG_UNKNOWN_TOOL = "Unknown tool"
MSG_TOOL_FAILED = "The tool failed; try a different approach"
MSG_BUDGET_USED = "Tool budget used up; write your answer now"


class ToolError(Exception):
    """Raised by a tool for a problem the model can fix (scope, unretrieved passages)."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    args_model: type[BaseModel]
    fn: Callable[[ToolContext, Any], BaseModel]
    progress: Callable[[ToolContext, Any], str]

    def declaration(self) -> ToolDeclaration:
        return ToolDeclaration(self.name, self.description, self.args_model.model_json_schema())


@dataclass(frozen=True)
class ToolOutcome:
    content: dict[str, Any]
    error: str | None = None
    progress: str | None = None

    @classmethod
    def failed(cls, message: str) -> "ToolOutcome":
        return cls({"error": message}, error=message)


def describe_errors(error: ValidationError) -> str:
    """Field names and reasons, never the values the model sent (BR-U4-2.1)."""
    parts = []
    for item in error.errors(include_input=False, include_url=False):
        where = ".".join(str(part) for part in item.get("loc", ())) or "arguments"
        parts.append(f"{where}: {item.get('msg', 'invalid')}")
    return "Invalid arguments: " + "; ".join(parts)


class ToolRegistry:
    def __init__(self, specs: Collection[ToolSpec]) -> None:
        self.specs = {spec.name: spec for spec in specs}

    def declarations(self, allowed: Collection[str]) -> list[ToolDeclaration]:
        return [self.specs[name].declaration() for name in sorted(allowed) if name in self.specs]

    def call(self, name: str, raw_args: Any, ctx: ToolContext,
             allowed: Collection[str] | None = None) -> ToolOutcome:
        spec = self.specs.get(name)
        if spec is None or (allowed is not None and name not in allowed):
            return ToolOutcome.failed(MSG_UNKNOWN_TOOL)
        try:
            args = spec.args_model.model_validate(raw_args if raw_args is not None else {})
        except ValidationError as error:
            return ToolOutcome.failed(describe_errors(error))
        started = time.monotonic()
        try:
            result = spec.fn(ctx, args)
        except (ModelUnavailableError, ModelOutputError):
            ctx.session.rollback()
            self._log(name, "model_error", started)
            raise
        except ToolError as error:
            ctx.session.rollback()
            self._log(name, "error", started)
            return ToolOutcome.failed(error.message)
        except ValidationFailed as error:
            ctx.session.rollback()
            self._log(name, "error", started)
            return ToolOutcome.failed("; ".join(error.errors.values()) or MSG_TOOL_FAILED)
        except NotFound as error:
            ctx.session.rollback()
            self._log(name, "error", started)
            return ToolOutcome.failed(error.message)
        except Exception:
            ctx.session.rollback()
            log.exception("Tool %s failed", name)  # the traceback, never the arguments
            return ToolOutcome.failed(MSG_TOOL_FAILED)
        self._log(name, "ok", started)
        return ToolOutcome(result.model_dump(mode="json"), progress=spec.progress(ctx, args))

    @staticmethod
    def _log(name: str, outcome: str, started: float) -> None:
        """U4-SEC-3: tool name, outcome and duration only."""
        log.info("Tool %s: %s in %.2fs", name, outcome, time.monotonic() - started)
