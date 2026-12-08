"""The ONLY place uploader names are exposed (BR-U2-10, NFR-7, AD-13; P-5.1, P-5.2).

Pure: works on any object with the Source attributes, so U3-U5 can call it too.
"""

from typing import Protocol

from app.courses.enums import CourseRole
from app.sources.enums import SourceAction, SourceKind
from app.sources.rules import can_source_action
from app.sources.views import LectureRef, PublicSource, PublicSourceDetail


class _User(Protocol):
    id: int | None


class Viewer(Protocol):
    """Anything with the viewer's user and course role, such as U1's CourseContext."""

    @property
    def user(self) -> _User: ...

    @property
    def role(self) -> CourseRole: ...


ANONYMOUS = "Anonymous classmate"
COURSE_WEBSITE = "Course website"
YOU_ANONYMOUS = "You (shown as Anonymous classmate)"


def author_label(kind: SourceKind, anonymous: bool, uploader_name: str | None,
                 viewer_role: CourseRole, viewer_is_uploader: bool) -> str:
    if kind is SourceKind.website:
        return COURSE_WEBSITE
    name = uploader_name or "Unknown"
    if kind is SourceKind.professor_material or not anonymous:
        return name
    if viewer_is_uploader:
        return YOU_ANONYMOUS
    if viewer_role is CourseRole.course_instructor:
        return f"{name} (shown to students as {ANONYMOUS})"
    return ANONYMOUS


def present_source(source, uploader_name: str | None, viewer: Viewer,
                   lectures: tuple[LectureRef, ...] = ()) -> PublicSource:
    is_mine = source.uploader_id is not None and source.uploader_id == viewer.user.id
    kind = SourceKind(source.kind)
    return PublicSource(
        id=source.id,
        course_id=source.course_id,
        kind=kind,
        kind_label=kind.label,
        title=source.title,
        author_label=author_label(kind, source.anonymous, uploader_name, viewer.role, is_mine),
        is_mine=is_mine,
        lectures=tuple(sorted(lectures, key=lambda lec: lec.number)),
        indexing_status=source.indexing_status,
        retag_needed=bool(source.retag_needed) and is_mine,
        created_at=source.created_at,
        updated_at=source.updated_at,
        origin_label=f"{COURSE_WEBSITE}: {source.title}" if kind is SourceKind.website else None,
    )


def present_detail(source, uploader_name: str | None, viewer: Viewer,
                   lectures: tuple[LectureRef, ...], has_schedule: bool) -> PublicSourceDetail:
    public = present_source(source, uploader_name, viewer, lectures)
    kind = SourceKind(source.kind)

    def allowed(action: SourceAction) -> bool:
        return can_source_action(action, viewer.role, public.is_mine, kind)

    return PublicSourceDetail(
        source=public,
        text=source.text,
        original_filename=source.original_filename,
        origin_url=source.origin_url,
        can_edit_tags=allowed(SourceAction.edit_tags) and has_schedule,
        can_change_name=allowed(SourceAction.change_name),
        can_replace=allowed(SourceAction.replace),
        can_delete=allowed(SourceAction.delete),
        can_retry=allowed(SourceAction.retry) and source.indexing_status == "pending",
        anonymous=bool(source.anonymous),
        processing_job_id=source.processing_job_id,
    )
