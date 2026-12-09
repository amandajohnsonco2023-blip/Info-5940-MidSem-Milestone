"""Coverage gaps (BR-U4-7.1; TechnicalEnvironment.md section 7).

Pure: imports nothing from the app, so U5's coverage view and the evaluation script can use it.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum


class GapStatus(StrEnum):
    missing = "missing"  # no tagged student notes
    thin = "thin"  # fewer than the threshold


@dataclass(frozen=True)
class CoverageGap:
    lecture_id: int
    title: str
    note_count: int
    status: GapStatus


def find_coverage_gaps(lectures: Sequence[tuple[int, str]], note_counts: Mapping[int, int],
                       thin_threshold: int = 2) -> list[CoverageGap]:
    """For each lecture, in the order given: a count of 0 is `missing`, a count from 1 to
    `thin_threshold - 1` is `thin`, and other lectures are left out. Lectures missing from
    `note_counts` count as 0."""
    if thin_threshold < 1:
        raise ValueError("thin_threshold must be at least 1")
    gaps: list[CoverageGap] = []
    for lecture_id, title in lectures:
        count = note_counts.get(lecture_id, 0)
        if count <= 0:
            gaps.append(CoverageGap(lecture_id, title, 0, GapStatus.missing))
        elif count < thin_threshold:
            gaps.append(CoverageGap(lecture_id, title, count, GapStatus.thin))
    return gaps
