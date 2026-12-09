"""Trust enums (pure; stored as their lowercase values). domain-entities.md section 1."""

from enum import StrEnum


class TrustAction(StrEnum):
    """Input to `can_trust_action` (BR-U3-2.1)."""

    upvote = "upvote"
    slides_flag = "slides_flag"
    endorse = "endorse"
    view_conflicts = "view_conflicts"
    resolve_conflict = "resolve_conflict"


class AgreementOutcome(StrEnum):
    """One per source per conflict (BR-U3-7.2)."""

    agreed = "agreed"
    disagreed = "disagreed"
