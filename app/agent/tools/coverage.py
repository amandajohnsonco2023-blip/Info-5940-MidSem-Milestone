"""`find_coverage_gaps` (BR-U4-2.7, BR-U4-7)."""

from collections.abc import Mapping

from sqlmodel import Session

from app.agent import progress
from app.agent.context import ToolContext
from app.agent.registry import ToolSpec
from app.agent.tools.common import NoArgs
from app.clock import Clock
from app.coverage.report import CoverageReport, build_report
from app.sources.service import SourceService


def compute_coverage(session: Session, clock: Clock, course_id: int, has_schedule: bool,
                     lecture_labels: Mapping[int, tuple[int, str]],
                     thin_threshold: int) -> CoverageReport:
    """Tagged student notes per lecture in scope (BR-U4-7.2); used by the tool, by the guide
    service when the agent did not call it (BR-U4-7.4), and for an empty scope (BR-U4-8.5)."""
    counts = SourceService(session, clock).list_lecture_counts(course_id)
    lectures = sorted(((lid, number, title) for lid, (number, title) in lecture_labels.items()),
                      key=lambda row: row[1])
    report = build_report(has_schedule, lectures,
                          {lid: c.notes for lid, c in counts.items()}, thin_threshold)
    session.rollback()
    return report


def find_coverage_gaps(ctx: ToolContext, args: NoArgs) -> CoverageReport:
    report = compute_coverage(ctx.session, ctx.clock, ctx.course_id, ctx.has_schedule,
                              ctx.lecture_labels, ctx.thin_threshold)
    ctx.run.gaps = report
    return report


SPECS = (
    ToolSpec(
        "find_coverage_gaps",
        "Which lectures in scope have no notes or too few. Call it once. Do not write a "
        "coverage section: the app adds it.",
        NoArgs, find_coverage_gaps, lambda ctx, args: progress.COVERAGE),
)
