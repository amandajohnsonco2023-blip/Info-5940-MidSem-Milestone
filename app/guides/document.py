"""The stored guide (`GuideVersion.content`; domain-entities.md section 3.4). Pure.

Saved versions never change (Q18: A): disagreement blocks are snapshots, and sources are kept as
IDs so names are worked out for each reader at view time (BR-U4-10.2).
"""

from pydantic import BaseModel

from app.agent.citations import BlockKind
from app.coverage.report import CoverageReport

OTHER_DISAGREEMENTS = "Other disagreements"


class SupportSnapshot(BaseModel):
    source_id: int
    excerpt: str = ""


class VersionSnapshot(BaseModel):
    statement: str
    support_count: int
    labels: list[str] = []
    chosen: bool = False
    supports: list[SupportSnapshot] = []


class DisagreementSnapshot(BaseModel):
    conflict_id: int
    topic: str
    resolved: bool = False
    split: bool = False
    versions: list[VersionSnapshot] = []

    @property
    def chosen(self) -> VersionSnapshot | None:
        return next((v for v in self.versions if v.chosen), None)

    @property
    def others(self) -> list[VersionSnapshot]:
        return [v for v in self.versions if not v.chosen]

    @property
    def source_ids(self) -> set[int]:
        return {s.source_id for v in self.versions for s in v.supports}


class StoredBlock(BaseModel):
    kind: BlockKind
    text: str = ""
    level: int = 0
    depth: int = 0
    ordered: bool = False
    cites: list[int] = []
    no_source: bool = False
    disagreement: DisagreementSnapshot | None = None


class StoredSection(BaseModel):
    heading_path: list[str] = []
    lecture_id: int | None = None
    blocks: list[StoredBlock] = []

    @property
    def title(self) -> str:
        return self.heading_path[-1] if self.heading_path else ""


class GuideDocument(BaseModel):
    sections: list[StoredSection] = []
    coverage: CoverageReport
    notes: list[str] = []

    def disagreement_ids(self) -> list[int]:
        return [b.disagreement.conflict_id for s in self.sections for b in s.blocks
                if b.disagreement is not None]

    def source_ids(self) -> set[int]:
        return {i for s in self.sections for b in s.blocks if b.disagreement
                for i in b.disagreement.source_ids}
