"""Pure source rules: permissions, upload checks, re-tag effects, duplicate hashes.

No database or framework imports (U1-MAINT-1). BR-U2-1.3, 1.4, BR-U2-2, BR-U2-6.3, BR-U2-9.1.
"""

import hashlib
from collections.abc import Mapping

from app.courses.enums import CourseRole
from app.ingestion.limits import UPLOAD_MAX_BYTES
from app.sources.enums import SourceAction, SourceKind

ALLOWED_EXTENSIONS = ("md", "txt", "pdf")
MSG_CHOOSE_FILE = "Choose a file to upload"
MSG_FILE_TYPE = "Only .md, .txt and .pdf files can be uploaded."
MSG_TOO_BIG = "Notes must be 5 MB or smaller."
MSG_EMPTY = "This file is empty."
MSG_NOT_ALLOWED = "You can't do this with this note."
MSG_LECTURES = "Choose lectures from this course"


def file_extension(filename: str) -> str:
    name = filename.strip()
    return name.rsplit(".", 1)[1].lower() if "." in name else ""


def validate_upload(filename: str, size: int) -> str | None:
    """BR-U2-1.3, 1.4: the extension first, then 1 byte to 5 MB (P-6.10). None means OK."""
    if file_extension(filename) not in ALLOWED_EXTENSIONS:
        return MSG_FILE_TYPE
    if size <= 0:
        return MSG_EMPTY
    if size > UPLOAD_MAX_BYTES:
        return MSG_TOO_BIG
    return None


def can_source_action(action: SourceAction, role: CourseRole | None, is_uploader: bool,
                      kind: SourceKind) -> bool:
    """The permission table in business rules section 2 (P-5.5). `role` None = not a member."""
    if role is None:
        return False
    if action is SourceAction.view:
        return True
    if kind is SourceKind.website:
        return action is SourceAction.retry and role is CourseRole.course_instructor
    if action is SourceAction.retry:
        return is_uploader or role is CourseRole.course_instructor
    if action is SourceAction.change_name:
        return is_uploader and kind is SourceKind.student_note
    return is_uploader  # edit_tags, replace, delete


def retag_effects(tags_by_source: Mapping[int, set[int]], removed: set[int]
                  ) -> tuple[dict[int, set[int]], set[int]]:
    """BR-U2-6.3 (P-5.3): (tags to delete per source, sources to flag "Re-tag needed").

    A source is flagged exactly when it had at least one tag and every tag was removed.
    """
    deleted: dict[int, set[int]] = {}
    flagged: set[int] = set()
    for source_id, tags in tags_by_source.items():
        gone = tags & removed
        if not gone:
            continue
        deleted[source_id] = gone
        if gone == tags:
            flagged.add(source_id)
    return deleted, flagged


def hash_key(text: str) -> str:
    """BR-U2-9.1: casefold, collapse whitespace, trim. Idempotent (P-5.4)."""
    return " ".join(text.casefold().split())


def content_hash(text: str) -> str:
    return hashlib.sha256(hash_key(text).encode("utf-8")).hexdigest()
