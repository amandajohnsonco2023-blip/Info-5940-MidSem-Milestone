"""Similarity, ranking score, per-source cap and lecture filter (BR-U3-4; FR-6.5). Pure."""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np

from app.sources.enums import SourceKind
from app.trust.weighting import DEFAULT_WEIGHT_CONFIG, WeightConfig

QUERY_MAX_CHARS = 2000
TOP_K_DEFAULT = 12
TOP_K_MAX = 50
PER_SOURCE_CAP = 3  # Q11: A
ALPHA = 0.2  # Q9: A: score = 0.8 * similarity + 0.2 * normalized weight

MSG_QUERY = "Enter a question of up to 2,000 characters."


def clean_query(query: str | None) -> str | None:
    """The trimmed query, or None when it is empty or too long (BR-U3-4.1)."""
    text = (query or "").strip()
    if not text or len(text) > QUERY_MAX_CHARS:
        return None
    return text


def cosine_similarities(query: np.ndarray, matrix: np.ndarray) -> np.ndarray:
    """Cosine of `query` with each row of `matrix`; zero vectors give 0, never NaN (BR-U3-4.5)."""
    q = np.asarray(query, dtype=np.float64).ravel()
    m = np.asarray(matrix, dtype=np.float64)
    if m.size == 0:
        return np.zeros(0)
    m = m.reshape(-1, q.shape[0])
    denominators = np.linalg.norm(m, axis=1) * np.linalg.norm(q)
    safe = np.where(denominators > 0, denominators, 1.0)
    similarities = np.where(denominators > 0, (m @ q) / safe, 0.0)
    return np.clip(similarities, -1.0, 1.0)


def combine_scores(similarity: np.ndarray, weights: np.ndarray, alpha: float = ALPHA,
                   config: WeightConfig = DEFAULT_WEIGHT_CONFIG) -> np.ndarray:
    """(1 - alpha) * similarity + alpha * normalized weight (BR-U3-4.6)."""
    sims = np.asarray(similarity, dtype=np.float64)
    low, high = config.min_note_weight, config.professor_weight
    norm = np.clip((np.asarray(weights, dtype=np.float64) - low) / (high - low), 0.0, 1.0)
    return (1.0 - alpha) * sims + alpha * norm


@dataclass(frozen=True)
class Scored:
    passage_id: int
    source_id: int
    similarity: float
    score: float


def rank_passages(items: Iterable[Scored], top_k: int = TOP_K_DEFAULT,
                  per_source: int = PER_SOURCE_CAP) -> list[Scored]:
    """Score descending, then passage ID ascending; at most `per_source` per source (BR-U3-4.7)."""
    taken: Counter[int] = Counter()
    result: list[Scored] = []
    for item in sorted(items, key=lambda s: (-s.score, s.passage_id)):
        if len(result) >= top_k:
            break
        if taken[item.source_id] >= per_source:
            continue
        taken[item.source_id] += 1
        result.append(item)
    return result


def lecture_filter_allows(kind: SourceKind, tags: set[int] | frozenset[int],
                          lecture_ids: set[int] | frozenset[int] | None) -> bool:
    """BR-U3-4.3 (Q10: A): tagged to a lecture in the set, untagged, or a website source."""
    if not lecture_ids:
        return True
    if kind is SourceKind.website or not tags:
        return True
    return bool(set(tags) & set(lecture_ids))
