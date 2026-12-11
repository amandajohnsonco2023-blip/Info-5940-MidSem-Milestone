"""The coverage report stored in guides and sent to the agent (BR-U4-7; US-7.3). Pure."""

from collections.abc import Mapping, Sequence

from pydantic import BaseModel

from app.coverage.gaps import GapStatus, find_coverage_gaps

MSG_NO_SCHEDULE = ("Coverage reporting is unavailable for this course because its website has "
                   "no lecture schedule.")


class GapEntry(BaseModel):
    lecture_id: int
    number: int
    title: str
    note_count: int
    status: GapStatus

    @property
    def label(self) -> str:
        return f"Lecture {self.number}: {self.title}"

    @property
    def count_text(self) -> str:
        if self.status is GapStatus.missing:
            return "no notes"
        return "1 note" if self.note_count == 1 else f"{self.note_count} notes"


class CoverageReport(BaseModel):
    available: bool
    thin_threshold: int
    lecture_count: int = 0
    gaps: list[GapEntry] = []

    @property
    def missing(self) -> list[GapEntry]:
        return [g for g in self.gaps if g.status is GapStatus.missing]

    @property
    def thin(self) -> list[GapEntry]:
        return [g for g in self.gaps if g.status is GapStatus.thin]

    @property
    def summary(self) -> str:
        """The sentence shown when there is nothing to list (BR-U4-7.4, BR-U4-7.5)."""
        if not self.available:
            return MSG_NO_SCHEDULE
        if not self.gaps:
            noun = "note" if self.thin_threshold == 1 else "notes"
            return f"Every lecture in this guide has at least {self.thin_threshold} {noun}."
        return ""


def build_report(has_schedule: bool, lectures: Sequence[tuple[int, int, str]],
                 note_counts: Mapping[int, int], thin_threshold: int) -> CoverageReport:
    """`lectures` are (lecture ID, number, title) in lecture order; `note_counts` counts tagged
    student notes per lecture ID (BR-U4-7.2)."""
    if not has_schedule:
        return CoverageReport(available=False, thin_threshold=thin_threshold)
    numbers = {lecture_id: number for lecture_id, number, _ in lectures}
    gaps = find_coverage_gaps([(lid, title) for lid, _, title in lectures], note_counts,
                              thin_threshold)
    return CoverageReport(
        available=True, thin_threshold=thin_threshold, lecture_count=len(lectures),
        gaps=[GapEntry(lecture_id=g.lecture_id, number=numbers[g.lecture_id], title=g.title,
                       note_count=g.note_count, status=g.status) for g in gaps])
