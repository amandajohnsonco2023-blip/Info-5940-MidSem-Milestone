"""Conflict enums (pure; stored as their lowercase values). domain-entities.md section 1."""

from enum import StrEnum


class ConflictStatus(StrEnum):
    open = "open"
    resolved = "resolved"  # can change version later, never returns to open by a user (Q20: A)

    @property
    def label(self) -> str:
        return "Open" if self is ConflictStatus.open else "Resolved"


class VersionLabel(StrEnum):
    authoritative = "authoritative"
    more_common = "more_common"
    resolved = "resolved"

    @property
    def label(self) -> str:
        return _LABELS[self]


_LABELS = {
    VersionLabel.authoritative: "Authoritative (instructor material)",
    VersionLabel.more_common: "More commonly reported",
    VersionLabel.resolved: "Resolved by course staff",
}

SPLIT_LABEL = "Sources are split"
