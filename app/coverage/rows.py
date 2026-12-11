"""Coverage rows and endorsement candidates (BR-U5-8.3 to 8.5, BR-U5-9.1 to 9.2; P-U5-6, P-U5-7).

Pure. The service gathers counts with grouped queries (PF2) and passes them in.
"""

import datetime as dt
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum

from app.coverage.gaps import GapStatus, find_coverage_gaps

CANDIDATE_LIMIT = 10


class CoverageStatus(StrEnum):
    missing = "missing"
    thin = "thin"
    covered = "covered"


STATUS_LABELS = {CoverageStatus.missing: "Missing", CoverageStatus.thin: "Thin",
                 CoverageStatus.covered: "Covered"}


@dataclass(frozen=True)
class LectureInfo:
    lecture_id: int
    number: int
    title: str
    date: dt.date | None = None


@dataclass(frozen=True)
class CoverageRow:
    lecture_id: int
    number: int
    title: str
    date: dt.date | None
    tagged_notes: int
    endorsed_notes: int
    has_instructor_material: bool
    open_conflicts: int
    resolved_conflicts: int
    status: CoverageStatus

    @property
    def status_label(self) -> str:
        return STATUS_LABELS[self.status]


def build_rows(lectures: Sequence[LectureInfo], note_counts: Mapping[int, int],
               endorsed_counts: Mapping[int, int], instructor_counts: Mapping[int, int],
               conflict_counts: Mapping[int, tuple[int, int]],
               thin_threshold: int) -> list[CoverageRow]:
    """One row per lecture, in the order given. `conflict_counts` maps a lecture ID to
    (open, resolved). Endorsed counts are capped at the tagged count."""
    gaps = {g.lecture_id: g.status for g in find_coverage_gaps(
        [(lec.lecture_id, lec.title) for lec in lectures], note_counts, thin_threshold)}
    rows = []
    for lecture in lectures:
        tagged = max(note_counts.get(lecture.lecture_id, 0), 0)
        gap = gaps.get(lecture.lecture_id)
        status = (CoverageStatus.missing if gap is GapStatus.missing
                  else CoverageStatus.thin if gap is GapStatus.thin
                  else CoverageStatus.covered)
        open_count, resolved = conflict_counts.get(lecture.lecture_id, (0, 0))
        rows.append(CoverageRow(
            lecture.lecture_id, lecture.number, lecture.title, lecture.date, tagged,
            min(max(endorsed_counts.get(lecture.lecture_id, 0), 0), tagged),
            instructor_counts.get(lecture.lecture_id, 0) > 0, open_count, resolved, status))
    return rows


@dataclass(frozen=True)
class CandidateInput:
    source_id: int
    is_student_note: bool
    indexed: bool
    endorsed: bool
    weight: float
    created_at: dt.datetime


def is_candidate(source: CandidateInput) -> bool:
    return source.is_student_note and source.indexed and not source.endorsed


def pick_candidates(sources: Sequence[CandidateInput],
                    limit: int = CANDIDATE_LIMIT) -> list[CandidateInput]:
    """Eligible sources ordered by weight (highest first), then newest, then higher ID."""
    eligible = [s for s in sources if is_candidate(s)]
    eligible.sort(key=lambda s: (-s.weight, -s.created_at.timestamp(), -s.source_id))
    return eligible[:max(limit, 0)]
