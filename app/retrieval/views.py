"""What retrieval returns (domain-entities 3.2). Pure."""

from dataclasses import dataclass

from app.sources.views import PublicSource


@dataclass(frozen=True)
class RetrievedPassage:
    """One ranked passage. `public_source` comes from U2's `present_source` for the viewer,
    so anonymous uploaders stay anonymous (BR-U3-4.9, NFR-7)."""

    passage_id: int
    text: str
    similarity: float  # raw cosine similarity, for U5's "not covered" decision (BR-U3-4.8)
    score: float
    public_source: PublicSource
    page_from: int | None = None
    page_to: int | None = None

    @property
    def source_id(self) -> int:
        return self.public_source.id
