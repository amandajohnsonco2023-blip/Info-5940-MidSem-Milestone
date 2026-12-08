"""CourseStructureExtractor: one structured model call turns site text into an outline
(BR-U2-11.11 to 11.13; FD Q21: A, Q22: A, Q23: A, Q24: A)."""

from app.courses.models import ExtractedOutline
from app.ingestion.site.outline import (
    SYSTEM,
    OutlinePage,
    RawOutline,
    build_outline,
    outline_messages,
)
from app.llm.types import ModelClient


class CourseStructureExtractor:
    def __init__(self, model: ModelClient) -> None:
        self.model = model

    def extract(self, pages: list[OutlinePage], term: str | None = None
                ) -> ExtractedOutline | None:
        """None means "no schedule found". Model errors propagate: the import then fails and
        keeps the previous outline (BR-U2-11.14). `term` (for example "Fall 2026") lets the
        model complete dates the site shows without a year."""
        raw = self.model.generate_structured(outline_messages(pages, term), RawOutline,
                                             system=SYSTEM)
        return build_outline(raw)
