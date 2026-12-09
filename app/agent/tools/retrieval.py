"""`retrieve_passages` and `get_source_weights` (BR-U4-2.5, BR-U4-2.9)."""

from pydantic import BaseModel, Field
from sqlmodel import col, select

from app.agent import progress
from app.agent.citations import PASSAGE, format_marker
from app.agent.context import ToolContext
from app.agent.limits import (
    GET_WEIGHTS_MAX_IDS,
    QUERY_MAX_CHARS,
    RETRIEVE_TOP_K_DEFAULT,
    RETRIEVE_TOP_K_MAX,
)
from app.agent.registry import ToolError, ToolSpec
from app.agent.tools.common import Args, check_lectures, quoted
from app.llm.prompting import quote_content
from app.retrieval.service import RetrievalService
from app.sources.enums import SourceKind
from app.sources.models import Source
from app.trust.service import WeightService

# --- retrieve_passages -------------------------------------------------------------------------


class RetrieveArgs(Args):
    query: str = Field(min_length=1, max_length=QUERY_MAX_CHARS)
    lecture_ids: list[int] | None = Field(
        default=None, description="Lecture IDs to search; leave out to search the whole scope")
    top_k: int = Field(default=RETRIEVE_TOP_K_DEFAULT, ge=1, le=RETRIEVE_TOP_K_MAX)


class PassageOut(BaseModel):
    marker: str
    source_id: int
    source_title: str
    kind_label: str
    author_label: str
    lecture_numbers: list[int] = []
    text: str


class RetrieveResult(BaseModel):
    passages: list[PassageOut] = []


def scope_filter(ctx: ToolContext, requested: list[int] | None) -> tuple[int, ...] | None:
    chosen = check_lectures(ctx, requested)
    return chosen or ctx.scope_lecture_ids  # empty or missing: the whole scope


def retrieve_passages(ctx: ToolContext, args: RetrieveArgs) -> RetrieveResult:
    lectures = scope_filter(ctx, args.lecture_ids)
    found = RetrievalService(ctx.session, ctx.model).search(
        ctx.course_id, args.query, ctx.acting, lecture_ids=lectures, top_k=args.top_k)
    ctx.session.rollback()
    out = []
    for passage in found:
        ctx.run.retrieved[passage.passage_id] = passage
        source = passage.public_source
        out.append(PassageOut(
            marker=format_marker(PASSAGE, passage.passage_id), source_id=source.id,
            source_title=quoted(source.title), kind_label=source.kind_label,
            author_label=source.author_label,
            lecture_numbers=sorted(lec.number for lec in source.lectures),
            text=quote_content(source.title, passage.text)))
    return RetrieveResult(passages=out)


def _retrieve_progress(ctx: ToolContext, args: RetrieveArgs) -> str:
    return progress.retrieving(args.lecture_ids or ctx.scope_lecture_ids, ctx.lecture_labels)


# --- get_source_weights ------------------------------------------------------------------------


class WeightsArgs(Args):
    source_ids: list[int] = Field(min_length=1, max_length=GET_WEIGHTS_MAX_IDS)


class WeightOut(BaseModel):
    source_id: int
    weight: float
    upvotes: int
    endorsed: bool
    instructor_material: bool
    precedence: str


class WeightsResult(BaseModel):
    sources: list[WeightOut] = []


def precedence_text(kind: SourceKind, endorsed: bool) -> str:
    """FR-6.1 order, as far as one source shows it (majority is decided by comparing)."""
    if kind is SourceKind.professor_material:
        return "1. Instructor material"
    if endorsed:
        return "2. Endorsed by course staff"
    return "3. Note or website page: ranked by agreement, slides flags and upvotes"


def get_source_weights(ctx: ToolContext, args: WeightsArgs) -> WeightsResult:
    ids = list(dict.fromkeys(args.source_ids))
    kinds = dict(ctx.session.exec(select(Source.id, Source.kind).where(
        col(Source.id).in_(ids), Source.course_id == ctx.course_id)).all())
    missing = [i for i in ids if i not in kinds]
    if missing:
        ctx.session.rollback()
        raise ToolError(f"Source not found: {missing[0]}")
    weights = WeightService(ctx.session).get_weights(ids)
    ctx.session.rollback()
    out = []
    for source_id in ids:
        weight = weights[source_id]
        kind = SourceKind(kinds[source_id])
        out.append(WeightOut(source_id=source_id, weight=round(weight.weight, 3),
                             upvotes=weight.upvotes, endorsed=weight.endorsed,
                             instructor_material=kind is SourceKind.professor_material,
                             precedence=precedence_text(kind, weight.endorsed)))
    return WeightsResult(sources=out)


SPECS = (
    ToolSpec(
        "retrieve_passages",
        "Search the course's notes, instructor material and website pages. Returns passages "
        "with markers such as P12 to cite. Optionally limit to lecture IDs in scope.",
        RetrieveArgs, retrieve_passages, _retrieve_progress),
    ToolSpec(
        "get_source_weights",
        "How sources rank: instructor material first, then endorsed notes, then by agreement, "
        "slides flags and upvotes.",
        WeightsArgs, get_source_weights, lambda ctx, args: progress.WEIGHTS),
)
