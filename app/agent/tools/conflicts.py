"""`compare_passages` and `get_resolved_conflicts` (BR-U4-2.6, BR-U4-2.8; US-6.2, US-8.1)."""

from pydantic import BaseModel, Field, field_validator

from app.agent import progress
from app.agent.citations import CONFLICT, PASSAGE, format_marker, parse_marker
from app.agent.context import ToolContext
from app.agent.limits import COMPARE_PASSAGES_MAX, COMPARE_PASSAGES_MIN, TOPIC_MAX_CHARS
from app.agent.registry import ToolError, ToolSpec
from app.agent.tools.common import Args, check_lectures, quoted
from app.conflicts.enums import ConflictStatus
from app.conflicts.service import ConflictService
from app.retrieval.views import RetrievedPassage

# --- compare_passages --------------------------------------------------------------------------


class CompareArgs(Args):
    topic: str = Field(min_length=1, max_length=TOPIC_MAX_CHARS)
    passage_ids: list[int | str] = Field(
        min_length=COMPARE_PASSAGES_MIN, max_length=COMPARE_PASSAGES_MAX,
        description="Markers of retrieved passages, such as P12")
    lecture_id: int | None = Field(
        default=None, description="The lecture these passages are about, when there is one")

    @field_validator("passage_ids")
    @classmethod
    def _markers(cls, values: list[int | str]) -> list[int | str]:
        for value in values:
            parse_marker(value, PASSAGE)  # ValueError becomes a validation error
        return values

    def ids(self) -> list[int]:
        return list(dict.fromkeys(parse_marker(v, PASSAGE) for v in self.passage_ids))


class VersionOut(BaseModel):
    statement: str
    support_count: int
    labels: list[str] = []


class CompareResult(BaseModel):
    found: bool
    marker: str | None = None
    resolved: bool = False
    versions: list[VersionOut] = []


def shared_lecture(ctx: ToolContext, passages: list[RetrievedPassage]) -> int | None:
    """The one in-scope lecture every compared passage's source is tagged with, if there is
    exactly one. Used when the model names no lecture, so the disagreement can be shown under
    that lecture (BR-U4-5.5)."""
    common: set[int] | None = None
    for passage in passages:
        tags = {lecture.id for lecture in passage.public_source.lectures}
        common = tags if common is None else common & tags
    if ctx.scope_lecture_ids is not None:
        common = (common or set()) & set(ctx.scope_lecture_ids)
    return next(iter(common)) if common and len(common) == 1 else None


def compare_passages(ctx: ToolContext, args: CompareArgs) -> CompareResult:
    ids = args.ids()
    for passage_id in ids:
        if passage_id not in ctx.run.retrieved:
            raise ToolError(f"Passage P{passage_id} was not retrieved in this run")
    if args.lecture_id is not None:
        check_lectures(ctx, [args.lecture_id])
    passages = [ctx.run.retrieved[i] for i in ids]
    lecture_id = args.lecture_id if args.lecture_id is not None else shared_lecture(ctx, passages)
    # U3 stores the conflict and agreement records and commits them itself (AR1).
    result = ConflictService(ctx.session, ctx.clock, ctx.model).compare(
        ctx.acting, args.topic, passages, lecture_id)
    if not result.found or result.conflict is None:
        return CompareResult(found=False)
    view = result.conflict
    ctx.run.found_conflicts[view.id] = view
    return CompareResult(
        found=True, marker=format_marker(CONFLICT, view.id),
        resolved=view.status is ConflictStatus.resolved,
        versions=[VersionOut(statement=quoted(v.statement, "statement"), support_count=v.count,
                             labels=list(v.label_texts)) for v in view.versions])


# --- get_resolved_conflicts --------------------------------------------------------------------


class ResolvedArgs(Args):
    lecture_ids: list[int] | None = None


class ResolvedOut(BaseModel):
    marker: str
    topic: str
    lecture_number: int | None = None
    chosen_statement: str
    other_statements: list[str] = []


class ResolvedResult(BaseModel):
    conflicts: list[ResolvedOut] = []


def get_resolved_conflicts(ctx: ToolContext, args: ResolvedArgs) -> ResolvedResult:
    lectures = check_lectures(ctx, args.lecture_ids) or ctx.scope_lecture_ids
    resolved = ConflictService(ctx.session, ctx.clock).resolved_for_lectures(ctx.acting, lectures)
    ctx.session.rollback()
    out = []
    for conflict in resolved:
        ctx.run.resolved_conflicts[conflict.conflict_id] = conflict
        number = ctx.lecture_labels.get(conflict.lecture_id or -1, (None, ""))[0]
        out.append(ResolvedOut(
            marker=format_marker(CONFLICT, conflict.conflict_id),
            topic=quoted(conflict.topic, "topic"), lecture_number=number,
            chosen_statement=quoted(conflict.chosen.statement, "statement"),
            other_statements=[quoted(v.statement, "statement") for v in conflict.others]))
    return ResolvedResult(conflicts=out)


SPECS = (
    ToolSpec(
        "compare_passages",
        "Check whether 2-12 retrieved passages (markers such as P12) disagree about a topic. "
        "Pass lecture_id when the passages are about one lecture. When they disagree, returns "
        "a marker such as C4: put it on its own line, after a blank line, where that "
        "disagreement belongs.",
        CompareArgs, compare_passages, lambda ctx, args: progress.COMPARING),
    ToolSpec(
        "get_resolved_conflicts",
        "Disagreements in scope that course staff have resolved, with markers such as C4 to "
        "place on their own line.",
        ResolvedArgs, get_resolved_conflicts, lambda ctx, args: progress.RESOLVED),
)
