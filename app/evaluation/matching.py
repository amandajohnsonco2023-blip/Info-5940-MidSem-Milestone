"""Decide which planted items the system found (BR-U5-15.2 to 15.6; P-U5-10). Pure.

The runner turns stored results into these small value objects keyed by lecture numbers and
manifest file names, so matching never touches the database.
"""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass

from app.evaluation.manifest import PlantedConflict, PlantedContradiction

AUTHORITATIVE = "authoritative"


@dataclass(frozen=True)
class StoredConflict:
    lecture: int | None
    versions: tuple[frozenset[str], ...]  # manifest file names supporting each version
    labels: tuple[frozenset[str], ...] = ()  # labels per version, same order


@dataclass(frozen=True)
class GapMatch:
    precision: float
    recall: float
    exact: bool


@dataclass(frozen=True)
class ItemResult:
    item_id: str
    kind: str
    found: bool
    detail: str = ""


def match_gaps(stored: Mapping[int, str], missing: Collection[int],
               thin: Collection[int]) -> GapMatch:
    """`stored` maps a lecture number to "missing" or "thin" from the guide's coverage report."""
    expected = {(n, "missing") for n in missing} | {(n, "thin") for n in thin}
    got = set(stored.items())
    hits = len(expected & got)
    precision = hits / len(got) if got else (1.0 if not expected else 0.0)
    recall = hits / len(expected) if expected else 1.0
    return GapMatch(precision, recall, got == expected)


def match_conflict(conflicts: Sequence[StoredConflict], planted: PlantedConflict) -> bool:
    """Found when one conflict on the planted lecture has both sources in different versions."""
    for conflict in conflicts:
        if conflict.lecture != planted.lecture:
            continue
        a = [i for i, v in enumerate(conflict.versions) if planted.source_a in v]
        b = [i for i, v in enumerate(conflict.versions) if planted.source_b in v]
        if any(i != j for i in a for j in b):
            return True
    return False


def match_contradiction(conflicts: Sequence[StoredConflict],
                        planted: PlantedContradiction) -> bool:
    """Found when a conflict on that lecture separates the two files and labels the
    instructor's version authoritative."""
    for conflict in conflicts:
        if conflict.lecture != planted.lecture:
            continue
        for i, version in enumerate(conflict.versions):
            if planted.instructor_file not in version or planted.note_file in version:
                continue
            labels = conflict.labels[i] if i < len(conflict.labels) else frozenset()
            others = [v for j, v in enumerate(conflict.versions) if j != i]
            if AUTHORITATIVE in labels and any(planted.note_file in v for v in others):
                return True
    return False


def citation_validity(cited_flags: Sequence[bool]) -> float:
    """Share of answers or guide sections with at least one valid citation."""
    return sum(1 for f in cited_flags if f) / len(cited_flags) if cited_flags else 1.0


def match_probe(expect: str, outcome: str) -> bool:
    if expect == "not_covered":
        return outcome == "not_covered"
    return outcome in ("cited", "partly_covered")
