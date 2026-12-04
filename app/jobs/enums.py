"""Job enums (pure; stored as their lowercase values)."""

from enum import StrEnum


class JobKind(StrEnum):
    site_import = "site_import"
    source_processing = "source_processing"
    guide_generation = "guide_generation"
    course_analysis = "course_analysis"

    @property
    def exclusive(self) -> bool:
        """At most one active job per course for these kinds (BR-8.4)."""
        return self in (JobKind.site_import, JobKind.course_analysis)


class JobStatus(StrEnum):
    queued = "queued"
    running = "running"
    succeeded = "succeeded"
    failed = "failed"

    @property
    def is_final(self) -> bool:
        return self in (JobStatus.succeeded, JobStatus.failed)

    @property
    def is_active(self) -> bool:
        return not self.is_final


# Allowed transitions (BR-8.1).
ALLOWED_TRANSITIONS: frozenset[tuple[JobStatus, JobStatus]] = frozenset(
    {
        (JobStatus.queued, JobStatus.running),
        (JobStatus.running, JobStatus.succeeded),
        (JobStatus.running, JobStatus.failed),
        (JobStatus.queued, JobStatus.failed),
    }
)


def can_transition(old: JobStatus, new: JobStatus) -> bool:
    return (old, new) in ALLOWED_TRANSITIONS
