"""Source enums (pure; stored as their lowercase values). domain-entities.md section 1."""

from enum import StrEnum


class SourceKind(StrEnum):
    student_note = "student_note"
    professor_material = "professor_material"
    website = "website"

    @property
    def label(self) -> str:
        return _KIND_LABELS[self]


_KIND_LABELS = {
    SourceKind.student_note: "Note",
    SourceKind.professor_material: "Instructor material",
    SourceKind.website: "Course website",
}


class IndexingStatus(StrEnum):
    processing = "processing"
    indexed = "indexed"
    pending = "pending"

    @property
    def label(self) -> str:
        return {"processing": "Indexing...", "indexed": "Indexed",
                "pending": "Indexing pending"}[self.value]


class FileType(StrEnum):
    md = "md"
    txt = "txt"
    pdf = "pdf"
    html = "html"


class SourceAction(StrEnum):
    view = "view"
    edit_tags = "edit_tags"
    change_name = "change_name"
    replace = "replace"
    delete = "delete"
    retry = "retry"
