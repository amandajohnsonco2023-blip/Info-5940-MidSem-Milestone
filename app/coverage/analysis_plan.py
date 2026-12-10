"""Rules for Analyze course (BR-U5-10.4, BR-U5-11.1, BR-U5-12.3, 12.4; P-U5-8, P-U5-9). Pure."""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

RETRY_PREFIX = "retry:"
MIN_SOURCES_TO_ANALYZE = 2

ANALYSIS_RUNNING = "Analysis is already running."
ANALYSIS_FAILED = "Analysis failed; try again."


class LectureAnalysisStatus(StrEnum):
    analyzed = "analyzed"
    analyzed_at_limit = "analyzed_at_limit"
    skipped = "skipped"
    not_analyzed = "not_analyzed"


@dataclass(frozen=True)
class LectureAnalysis:
    lecture_id: int
    number: int
    title: str
    status: LectureAnalysisStatus
    new_conflicts: int = 0


def encode_retry(lecture_ids: Sequence[int]) -> str:
    return RETRY_PREFIX + ",".join(str(i) for i in lecture_ids)


def decode_retry(text: str | None) -> list[int]:
    """Lecture IDs from a `result_ref`; anything that is not a retry list gives []."""
    if not text or not text.startswith(RETRY_PREFIX):
        return []
    ids = []
    for part in text[len(RETRY_PREFIX):].split(","):
        part = part.strip()
        if part.isdigit():
            ids.append(int(part))
    return ids


def should_skip(sources_in_scope: int) -> bool:
    """A lecture with fewer than two indexed sources in scope cannot have a disagreement."""
    return sources_in_scope < MIN_SOURCES_TO_ANALYZE


def analyzing_message(position: int, total: int, number: int, title: str) -> str:
    return f"Analyzing Lecture {position} of {total}: {title}" if title else \
        f"Analyzing Lecture {position} of {total}: Lecture {number}"


def at_limit_message(number: int) -> str:
    return f"Lecture {number}: reached the step limit; kept the disagreements found so far"


def skipped_message(number: int) -> str:
    return f"Skipped Lecture {number}: fewer than two sources"


def done_message(lectures: Sequence[LectureAnalysis]) -> str:
    analyzed = sum(1 for x in lectures if x.status in (
        LectureAnalysisStatus.analyzed, LectureAnalysisStatus.analyzed_at_limit))
    skipped = sum(1 for x in lectures if x.status is LectureAnalysisStatus.skipped)
    found = sum(x.new_conflicts for x in lectures)
    return (f"Analysis finished: {analyzed} lectures analyzed, {skipped} skipped, "
            f"{found} new disagreements.")


def stopped_message(stopped_at: int, analyzed: int, remaining: int) -> str:
    return (f"Analysis stopped at Lecture {stopped_at} because the AI service failed. "
            f"{analyzed} lectures were analyzed; {remaining} were not.")
