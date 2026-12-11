"""U3 test helpers: sources with one embedded passage, trust actions, scripted comparisons.

Sources are inserted directly (no upload job) so tests control the text, kind, tags and
embedding exactly. Embeddings use the FakeModelClient's bag-of-words vectors, so a query
shares words with the passages it should find.
"""

from collections.abc import Iterable
from itertools import count

from sqlmodel import Session, select

from app.conflicts.grouping import GroupedVersion, SupportItem, VersionGrouping
from app.ingestion.models import Passage
from app.ingestion.vectors import pack_vector
from app.llm.fake import FakeModelClient, fake_vector
from app.sources.enums import FileType, IndexingStatus, SourceKind
from app.sources.models import Source, SourceLectureTag
from app.sources.rules import content_hash
from app.trust.models import AgreementRecord
from app.trust.weighting import initial_weight
from tests.helpers import START
from tests.u2_helpers import DIM

_n = count(1)


def add_source(session: Session, course_id: int, text: str, *,
               kind: SourceKind = SourceKind.student_note, uploader_id: int | None = None,
               title: str | None = None, anonymous: bool = False,
               lecture_ids: Iterable[int] = (), status: IndexingStatus = IndexingStatus.indexed,
               passages: Iterable[str] | None = None, dim: int = DIM) -> Source:
    """A source with its passages embedded like `FakeModelClient(dim)` would embed them."""
    source = Source(
        course_id=course_id, kind=kind, title=title or f"Source {next(_n)}",
        uploader_id=None if kind is SourceKind.website else uploader_id,
        anonymous=anonymous and kind is SourceKind.student_note,
        file_type=FileType.html if kind is SourceKind.website else FileType.md,
        origin_url="https://example.edu/page" if kind is SourceKind.website else None,
        text=text, content_hash=content_hash(text), indexing_status=status,
        created_at=START, updated_at=START, weight=initial_weight(kind))
    session.add(source)
    session.flush()
    offset = 0
    for ordinal, chunk in enumerate(list(passages) if passages is not None else [text]):
        session.add(Passage(source_id=source.id, course_id=course_id, ordinal=ordinal,
                            text=chunk, char_start=offset, char_end=offset + len(chunk),
                            embedding=pack_vector(fake_vector(chunk, dim))))
        offset += len(chunk)
    for lecture_id in lecture_ids:
        session.add(SourceLectureTag(source_id=source.id, lecture_id=lecture_id,
                                     created_at=START))
    session.commit()
    return source


def grouping(*versions: tuple[str, list[int]], factual: bool = True) -> VersionGrouping:
    """A scripted model answer: (statement, [passage IDs]) per version."""
    return VersionGrouping(factual=factual, versions=[
        GroupedVersion(statement=statement,
                       support=[SupportItem(passage_id=pid, excerpt="") for pid in ids])
        for statement, ids in versions])


def first_passage(session: Session, source_id: int) -> Passage:
    return session.exec(select(Passage).where(Passage.source_id == source_id)
                        .order_by(Passage.ordinal)).first()


def weight_of(session: Session, source_id: int) -> float:
    session.expire_all()
    return session.get(Source, source_id).weight


def records(session: Session, conflict_id: int | None = None) -> dict[tuple[int, int], str]:
    session.expire_all()
    query = select(AgreementRecord)
    if conflict_id is not None:
        query = query.where(AgreementRecord.conflict_id == conflict_id)
    return {(r.conflict_id, r.source_id): r.outcome.value for r in session.exec(query)}


def model() -> FakeModelClient:
    return FakeModelClient(DIM)
