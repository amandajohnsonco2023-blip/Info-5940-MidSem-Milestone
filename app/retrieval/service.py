"""RetrievalService (C8; business-logic-model section 4; FR-6.5).

Loads the course's passage embeddings from SQLite per query (application design Q12: A),
scores them with numpy, and presents each source with U2's `present_source` (NFR-7).
"""

import logging
from collections import defaultdict
from collections.abc import Iterable

import numpy as np
from sqlmodel import Session, col, select

from app.errors import ValidationFailed
from app.ingestion.models import Passage
from app.ingestion.vectors import unpack_vector
from app.llm.types import EmbedTask, ModelClient
from app.retrieval.scoring import (
    ALPHA,
    MSG_QUERY,
    PER_SOURCE_CAP,
    TOP_K_DEFAULT,
    TOP_K_MAX,
    Scored,
    clean_query,
    combine_scores,
    cosine_similarities,
    lecture_filter_allows,
    rank_passages,
)
from app.retrieval.views import RetrievedPassage
from app.sources.enums import IndexingStatus, SourceKind
from app.sources.models import Source, SourceLectureTag
from app.sources.presenter import Viewer
from app.sources.service import SourceService
from app.trust.weighting import DEFAULT_WEIGHT_CONFIG, WeightConfig

log = logging.getLogger(__name__)

MSG_TOP_K = "top_k must be between 1 and 50"


class RetrievalService:
    def __init__(self, session: Session, model: ModelClient,
                 config: WeightConfig = DEFAULT_WEIGHT_CONFIG, alpha: float = ALPHA) -> None:
        self.session = session
        self.model = model
        self.config = config
        self.alpha = alpha

    def _candidates(self, course_id: int, lecture_ids: Iterable[int] | None,
                    kinds: Iterable[SourceKind] | None) -> list[tuple[int, int, bytes, float]]:
        """(passage_id, source_id, embedding, weight) of indexed sources passing the filters
        (BR-U3-4.2 to 4.4)."""
        query = (select(Passage.id, Passage.source_id, Passage.embedding, Source.weight,
                        Source.kind)
                 .join(Source, Source.id == Passage.source_id)
                 .where(Source.course_id == course_id,
                        Source.indexing_status == IndexingStatus.indexed))
        if kinds is not None:
            wanted = [SourceKind(k) for k in kinds]
            if not wanted:
                return []
            query = query.where(col(Source.kind).in_(wanted))
        rows = list(self.session.exec(query).all())
        lectures = set(lecture_ids or ())
        if not lectures or not rows:
            return [(p, s, e, w) for p, s, e, w, _ in rows]
        source_ids = list({row[1] for row in rows})
        tags: dict[int, set[int]] = defaultdict(set)
        for source_id, lecture_id in self.session.exec(
                select(SourceLectureTag.source_id, SourceLectureTag.lecture_id)
                .where(col(SourceLectureTag.source_id).in_(source_ids))):
            tags[source_id].add(lecture_id)
        return [(p, s, e, w) for p, s, e, w, kind in rows
                if lecture_filter_allows(SourceKind(kind), tags[s], lectures)]

    def search(self, course_id: int, query: str, viewer: Viewer,
               lecture_ids: Iterable[int] | None = None,
               kinds: Iterable[SourceKind] | None = None,
               top_k: int = TOP_K_DEFAULT) -> list[RetrievedPassage]:
        """BR-U3-4. Raises ValidationFailed for a bad query; ModelUnavailableError propagates."""
        text = clean_query(query)
        if text is None:
            raise ValidationFailed({"query": MSG_QUERY})
        if not 1 <= top_k <= TOP_K_MAX:
            raise ValidationFailed({"top_k": MSG_TOP_K})
        candidates = self._candidates(course_id, lecture_ids, kinds)
        if not candidates:
            return []  # BR-U3-4.8: no model call
        query_vector = np.asarray(self.model.embed([text], EmbedTask.query)[0], dtype=np.float64)
        kept, vectors = [], []
        for passage_id, source_id, embedding, weight in candidates:
            vector = unpack_vector(embedding)
            if len(vector) != query_vector.shape[0]:
                log.warning("Skipped passage %s: embedding length %d, query length %d",
                            passage_id, len(vector), query_vector.shape[0])
                continue
            kept.append((passage_id, source_id, weight))
            vectors.append(vector)
        if not kept:
            return []
        similarities = cosine_similarities(query_vector, np.asarray(vectors))
        scores = combine_scores(similarities, np.asarray([w for _, _, w in kept]), self.alpha,
                                self.config)
        ranked = rank_passages(
            (Scored(p, s, float(similarities[i]), float(scores[i]))
             for i, (p, s, _) in enumerate(kept)),
            top_k=top_k, per_source=PER_SOURCE_CAP)
        return self._present(ranked, viewer)

    def _present(self, ranked: list[Scored], viewer: Viewer) -> list[RetrievedPassage]:
        if not ranked:
            return []
        passages = {p.id: p for p in self.session.exec(
            select(Passage).where(col(Passage.id).in_([r.passage_id for r in ranked])))}
        source_ids = list(dict.fromkeys(r.source_id for r in ranked))
        sources = list(self.session.exec(select(Source).where(col(Source.id).in_(source_ids))))
        # U2's presenter path: names and lecture tags in three queries (UP3). The clock is unused.
        public = {s.id: s for s in SourceService(self.session, None).present_many(viewer, sources)}
        return [
            RetrievedPassage(
                passage_id=r.passage_id, text=passages[r.passage_id].text,
                similarity=r.similarity, score=r.score, public_source=public[r.source_id],
                page_from=passages[r.passage_id].page_from,
                page_to=passages[r.passage_id].page_to)
            for r in ranked if r.passage_id in passages and r.source_id in public
        ]
