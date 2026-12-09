"""What the guide pages see (domain-entities.md 3.6). Built per reader at view time, so names
and anonymity follow the reader (BR-U4-10.2)."""

from dataclasses import dataclass, field
from datetime import datetime

from app.coverage.report import CoverageReport
from app.trust.views import TrustSummary

REMOVED_NOTE = "(removed note)"
NO_LONGER_ON_WEBSITE = "(no longer on the course website)"


@dataclass(frozen=True)
class GenerationStart:
    """Result of `start_generation`: a job (new or already running) or an empty scope."""

    guide_id: int | None = None
    job_id: int | None = None
    already_running: bool = False
    empty_scope: CoverageReport | None = None


@dataclass(frozen=True)
class GuideSummary:
    guide_id: int
    group: str
    scope_label: str
    latest_version_id: int
    latest_version_number: int
    latest_version_at: datetime
    version_count: int
    generating: bool
    exam_missing: bool


@dataclass(frozen=True)
class GuideGroup:
    name: str
    guides: list[GuideSummary]


@dataclass(frozen=True)
class ResolvedCitation:
    """A source as this reader sees it; `href` is None for a removed note."""

    number: int
    title: str
    author_label: str
    href: str | None
    trust: TrustSummary | None = None

    @property
    def label(self) -> str:
        return f"{self.title} — {self.author_label}" if self.author_label else self.title

    @property
    def removed(self) -> bool:
        return self.href is None


@dataclass(frozen=True)
class SupportLine:
    source: ResolvedCitation  # number is 0: supports are not numbered
    excerpt: str


@dataclass(frozen=True)
class VersionLine:
    statement: str
    support_count: int
    labels: list[str]
    chosen: bool
    supports: list[SupportLine]


@dataclass(frozen=True)
class DisagreementView:
    conflict_id: int
    topic: str
    resolved: bool
    split: bool
    versions: list[VersionLine]

    @property
    def chosen(self) -> VersionLine | None:
        return next((v for v in self.versions if v.chosen), None)

    @property
    def others(self) -> list[VersionLine]:
        return [v for v in self.versions if not v.chosen]


@dataclass(frozen=True)
class ListItem:
    text: str
    depth: int
    cites: list[ResolvedCitation]
    no_source: bool


@dataclass(frozen=True)
class BlockView:
    """One part of a section: a heading, a paragraph, a list (consecutive list items) or a
    disagreement."""

    kind: str  # "heading", "paragraph", "list" or "disagreement"
    text: str = ""
    level: int = 0
    ordered: bool = False
    cites: list[ResolvedCitation] = field(default_factory=list)
    no_source: bool = False
    items: list[ListItem] = field(default_factory=list)
    disagreement: DisagreementView | None = None


@dataclass(frozen=True)
class SectionView:
    heading_path: list[str]
    blocks: list[BlockView]
    citations: list[ResolvedCitation]


@dataclass(frozen=True)
class VersionRef:
    id: int
    number: int
    created_at: datetime


@dataclass(frozen=True)
class GuideVersionView:
    guide_id: int
    course_id: int
    scope_label: str
    version_id: int
    number: int
    created_at: datetime
    sections: list[SectionView]
    coverage: CoverageReport
    notes: list[str]
    versions: list[VersionRef]  # newest first
    can_delete: bool
    can_regenerate: bool
    regenerate_blocked_reason: str | None
    generated_by: str | None  # course instructors only (BR-U4-10.3)
    generating_job_id: int | None
    previous_version_id: int | None


@dataclass(frozen=True)
class SectionChange:
    heading_path: list[str]
    lines: list[tuple[str, str]]  # ("added" | "removed" | "same", text)


@dataclass(frozen=True)
class VersionDiff:
    older: VersionRef
    newer: VersionRef
    added: list[list[str]]
    removed: list[list[str]]
    changed: list[SectionChange]
    unchanged_count: int

    @property
    def empty(self) -> bool:
        return not (self.added or self.removed or self.changed)
