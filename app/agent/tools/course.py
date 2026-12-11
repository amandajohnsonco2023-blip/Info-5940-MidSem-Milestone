"""`get_course_outline` and `list_sources_for_lecture` (BR-U4-2.9). Read only."""

from datetime import date as Date

from pydantic import BaseModel

from app.agent import progress
from app.agent.context import ToolContext
from app.agent.registry import ToolError, ToolSpec
from app.agent.tools.common import Args, NoArgs, check_lectures, quoted
from app.courses.enums import ExamRangeStatus
from app.courses.structure import CourseStructureService
from app.sources.service import SourceService
from app.trust.service import WeightService

# --- get_course_outline ------------------------------------------------------------------------


class OutlineLecture(BaseModel):
    lecture_id: int
    number: int
    title: str
    date: Date | None = None
    topics: list[str] = []


class OutlineExam(BaseModel):
    name: str
    first_lecture: int
    last_lecture: int


class OutlineResult(BaseModel):
    has_schedule: bool
    scope_label: str
    lectures: list[OutlineLecture] = []
    exams: list[OutlineExam] = []


def get_course_outline(ctx: ToolContext, args: NoArgs) -> OutlineResult:
    outline = CourseStructureService(ctx.session, ctx.clock).get_outline(ctx.course_id)
    ctx.session.rollback()  # end the read transaction (AR1)
    lectures = [
        OutlineLecture(lecture_id=lecture.id, number=lecture.number, title=quoted(lecture.title),
                       date=lecture.date, topics=[quoted(t) for t in lecture.topics])
        for lecture in outline.lectures if lecture.id is not None and ctx.in_scope(lecture.id)]
    exams = [OutlineExam(name=quoted(exam.name), first_lecture=exam.first_lecture,
                         last_lecture=exam.last_lecture)
             for exam in outline.exams
             if exam.range_status == ExamRangeStatus.complete
             and exam.first_lecture is not None and exam.last_lecture is not None]
    return OutlineResult(has_schedule=outline.has_schedule, scope_label=ctx.scope_label,
                         lectures=lectures, exams=exams)


# --- list_sources_for_lecture ------------------------------------------------------------------


class ListSourcesArgs(Args):
    lecture_id: int


class ListedSource(BaseModel):
    source_id: int
    title: str
    kind_label: str
    author_label: str
    endorsed: bool


class ListSourcesResult(BaseModel):
    lecture_id: int
    sources: list[ListedSource] = []


def list_sources_for_lecture(ctx: ToolContext, args: ListSourcesArgs) -> ListSourcesResult:
    check_lectures(ctx, [args.lecture_id])
    if args.lecture_id not in ctx.lecture_labels:
        raise ToolError(f"Lecture {args.lecture_id} is not in this guide's scope")
    material, notes = SourceService(ctx.session, ctx.clock).list_for_lecture(
        ctx.acting, args.lecture_id)
    sources = material + notes
    weights = WeightService(ctx.session).get_weights(s.id for s in sources)
    ctx.session.rollback()
    return ListSourcesResult(lecture_id=args.lecture_id, sources=[
        ListedSource(source_id=s.id, title=quoted(s.title), kind_label=s.kind_label,
                     author_label=s.author_label,
                     endorsed=bool(weights.get(s.id) and weights[s.id].endorsed))
        for s in sources])


SPECS = (
    ToolSpec(
        "get_course_outline",
        "The lectures in this guide's scope (IDs, numbers, titles, dates, topics) and the "
        "course's exams. Call this first.",
        NoArgs, get_course_outline, lambda ctx, args: progress.OUTLINE),
    ToolSpec(
        "list_sources_for_lecture",
        "The notes and instructor material tagged to one lecture in scope, with who wrote them "
        "and whether an instructor endorsed them.",
        ListSourcesArgs, list_sources_for_lecture,
        lambda ctx, args: progress.listing(args.lecture_id, ctx.lecture_labels)),
)
