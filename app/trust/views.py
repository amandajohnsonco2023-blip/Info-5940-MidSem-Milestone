"""What trust pages and later units see (domain-entities 3.1). Pure; never any user names."""

from dataclasses import dataclass


@dataclass(frozen=True)
class TrustSummary:
    """Badges and controls for one source as seen by one viewer (BR-U3-2.3: counts only)."""

    source_id: int
    course_id: int
    signals_apply: bool  # False for instructor material (BR-U3-1.1)
    own_source: bool
    upvotes: int
    upvoted_by_me: bool
    flags: int
    flagged_by_me: bool
    endorsed: bool
    can_upvote: bool
    can_flag: bool
    can_endorse: bool


@dataclass(frozen=True)
class SourceWeight:
    source_id: int
    weight: float
    upvotes: int
    flags: int
    endorsed: bool


@dataclass(frozen=True)
class RankingExplanation:
    """The "How sources are ranked" page, built from `WeightConfig` (FR-6.4)."""

    precedence: tuple[str, ...]
    lines: tuple[str, ...]
    search_line: str
