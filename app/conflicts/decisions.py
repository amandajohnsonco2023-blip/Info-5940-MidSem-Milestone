"""Deterministic conflict decisions: topic key, majority, labels, agreement, order (BR-U3-6, 7).

Pure. The model only groups passages into versions; everything decided here is plain code
(FR-8.2, A3). Versions are identified by their `index`, so results never depend on order.
"""

import re
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from app.conflicts.enums import VersionLabel
from app.trust.enums import AgreementOutcome

TOPIC_MAX = 200
MSG_TOPIC = "Enter a topic of up to 200 characters."
_SPACES = re.compile(r"\s+")


def normalize_topic(topic: str) -> str:
    """BR-U3-6.6: NFKC, lowercase, punctuation removed, whitespace collapsed, trimmed."""
    text = unicodedata.normalize("NFKC", topic).lower()
    text = "".join(" " if unicodedata.category(ch).startswith("P") else ch for ch in text)
    return _SPACES.sub(" ", text).strip()


@dataclass(frozen=True)
class VersionSupport:
    """The distinct sources behind one version (domain-entities 3.3)."""

    index: int
    source_ids: frozenset[int]
    instructor_source_ids: frozenset[int] = frozenset()

    @property
    def count(self) -> int:
        return len(self.source_ids)

    @property
    def has_instructor_material(self) -> bool:
        return bool(self.instructor_source_ids & self.source_ids)


@dataclass(frozen=True)
class MajorityDecision:
    majority_index: int | None
    counts: Mapping[int, int]

    @property
    def tie(self) -> bool:
        return self.majority_index is None and bool(self.counts)


def decide_majority(versions: Iterable[VersionSupport]) -> MajorityDecision:
    """BR-U3-6.1, A3: a majority needs strictly more distinct sources than every other version.

    Instructor material counts as one source like any other (BR-U3-6.2, Q12: A).
    """
    counts = {v.index: v.count for v in versions}
    if not counts:
        return MajorityDecision(None, counts)
    best = max(counts.values())
    leaders = [index for index, count in counts.items() if count == best]
    return MajorityDecision(leaders[0] if len(leaders) == 1 else None, counts)


def label_versions(versions: Iterable[VersionSupport], decision: MajorityDecision,
                   chosen_index: int | None = None) -> dict[int, tuple[VersionLabel, ...]]:
    """BR-U3-6.3, 6.5: authoritative on every version with instructor material; more common on
    the majority version; resolved on the version course staff chose."""
    labels: dict[int, tuple[VersionLabel, ...]] = {}
    for version in versions:
        found: list[VersionLabel] = []
        if version.index == chosen_index:
            found.append(VersionLabel.resolved)
        if version.has_instructor_material:
            found.append(VersionLabel.authoritative)
        if version.index == decision.majority_index:
            found.append(VersionLabel.more_common)
        labels[version.index] = tuple(found)
    return labels


def is_split(decision: MajorityDecision, chosen_index: int | None) -> bool:
    """"Sources are split": a tie and no staff choice (US-8.1)."""
    return decision.tie and chosen_index is None


def agreement_outcomes(versions: Iterable[VersionSupport], winner_index: int | None
                       ) -> dict[int, AgreementOutcome]:
    """BR-U3-7.1 to 7.3: with a winner (staff choice, else the majority), each non-instructor
    source gets "agreed" if it is in the winning version, else "disagreed". No winner: none."""
    if winner_index is None:
        return {}
    outcomes: dict[int, AgreementOutcome] = {}
    for version in versions:
        for source_id in version.source_ids - version.instructor_source_ids:
            outcomes[source_id] = (AgreementOutcome.agreed if version.index == winner_index
                                   else AgreementOutcome.disagreed)
    return outcomes


def winner(decision: MajorityDecision, chosen_index: int | None) -> int | None:
    """The version agreement follows: the staff choice overrides the majority (Q19: A)."""
    return chosen_index if chosen_index is not None else decision.majority_index


def order_versions(versions: Iterable[VersionSupport], chosen_index: int | None,
                   best_rank: Mapping[int, tuple] | None = None) -> list[int]:
    """BR-U3-6.9: chosen first, then support count descending, then the best precedence rank
    of a version's sources (higher first), then index for a stable order."""
    ranks = best_rank or {}

    def key(version: VersionSupport):
        rank = ranks.get(version.index, ())
        return (version.index != chosen_index, -version.count, _negate(rank), version.index)

    return [v.index for v in sorted(versions, key=key)]


def _negate(rank: tuple) -> tuple:
    return tuple(-float(part) for part in rank)
