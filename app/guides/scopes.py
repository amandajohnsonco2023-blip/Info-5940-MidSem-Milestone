"""Guide scopes: keys, labels and groups (BR-U4-8.1, BR-U4-8.10). Pure.

`GuideScopeChoice` mirrors U1's `ExamScope | RangeScope | WholeCourseScope`; the service
converts it, so this module needs no database imports.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

WHOLE_KEY = "whole"
WHOLE_LABEL = "Whole course (by topic)"
GROUP_RANGE = "Custom range"
GROUP_WHOLE = "Whole course"


class GuideScopeKind(StrEnum):
    exam = "exam"
    range = "range"
    whole_course = "whole_course"


@dataclass(frozen=True)
class GuideScopeChoice:
    kind: GuideScopeKind
    exam_id: int | None = None
    first: int | None = None
    last: int | None = None

    def __post_init__(self) -> None:
        if self.kind is GuideScopeKind.exam:
            ok = self.exam_id is not None and self.exam_id >= 1 and self.first is None \
                and self.last is None
        elif self.kind is GuideScopeKind.range:
            ok = self.exam_id is None and self.first is not None and self.last is not None \
                and self.first >= 1 and self.last >= 1
        else:
            ok = self.exam_id is None and self.first is None and self.last is None
        if not ok:
            raise ValueError("Invalid guide scope")

    @classmethod
    def exam(cls, exam_id: int) -> "GuideScopeChoice":
        return cls(GuideScopeKind.exam, exam_id=exam_id)

    @classmethod
    def range(cls, first: int, last: int) -> "GuideScopeChoice":
        return cls(GuideScopeKind.range, first=first, last=last)

    @classmethod
    def whole(cls) -> "GuideScopeChoice":
        return cls(GuideScopeKind.whole_course)


def scope_key(choice: GuideScopeChoice) -> str:
    if choice.kind is GuideScopeKind.exam:
        return f"exam:{choice.exam_id}"
    if choice.kind is GuideScopeKind.range:
        return f"range:{choice.first}-{choice.last}"
    return WHOLE_KEY


def scope_from_key(key: str) -> GuideScopeChoice:
    """Inverse of `scope_key`; raises ValueError for anything else."""
    try:
        if key == WHOLE_KEY:
            return GuideScopeChoice.whole()
        kind, _, rest = key.partition(":")
        if kind == "exam" and rest.isdigit():
            return GuideScopeChoice.exam(int(rest))
        first, _, last = rest.partition("-")
        if kind == "range" and first.isdigit() and last.isdigit():
            return GuideScopeChoice.range(int(first), int(last))
    except ValueError:
        pass
    raise ValueError(f"Not a guide scope key: {key!r}")


def lectures_text(numbers: Sequence[int]) -> str:
    """ "Lecture 3", "Lectures 3-7" (first to last of the numbers given)."""
    if not numbers:
        return ""
    low, high = min(numbers), max(numbers)
    return f"Lecture {low}" if low == high else f"Lectures {low}-{high}"


def scope_label(choice: GuideScopeChoice, lecture_numbers: Sequence[int],
                exam_name: str | None = None) -> str:
    if choice.kind is GuideScopeKind.whole_course:
        return WHOLE_LABEL
    lectures = lectures_text(lecture_numbers)
    if choice.kind is GuideScopeKind.exam:
        name = exam_name or "Exam"
        return f"{name} ({lectures})" if lectures else name
    return lectures or lectures_text([choice.first or 1, choice.last or 1])
