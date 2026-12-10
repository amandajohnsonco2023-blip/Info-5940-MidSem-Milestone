"""What the coverage page shows (U5 domain-entities.md 3.2-3.3; frontend-components.md 2)."""

from dataclasses import dataclass, field
from datetime import datetime

from app.coverage.rows import CoverageRow
from app.jobs.enums import JobStatus
from app.sources.views import PublicSource
from app.trust.views import TrustSummary


@dataclass(frozen=True)
class EndorsementCandidate:
    source: PublicSource
    weight: float
    trust: TrustSummary | None


@dataclass(frozen=True)
class LectureRef:
    lecture_id: int
    number: int
    title: str


@dataclass(frozen=True)
class AnalysisPanel:
    has_schedule: bool
    active_job_id: int | None = None
    last_job_id: int | None = None
    last_status: JobStatus | None = None
    last_finished_at: datetime | None = None
    last_message: str | None = None
    not_analyzed: list[LectureRef] = field(default_factory=list)
    full_retry: bool = False  # a failed job without a retry list (BR-U5-12.5)

    @property
    def can_retry(self) -> bool:
        return self.last_status is JobStatus.failed and (bool(self.not_analyzed)
                                                         or self.full_retry)


@dataclass(frozen=True)
class CoverageView:
    has_schedule: bool
    rows: list[CoverageRow]
    untagged_notes: int
    unassigned_open_conflicts: int
    unassigned_resolved_conflicts: int
    thin_threshold: int
    candidates: list[EndorsementCandidate]
    analysis: AnalysisPanel
