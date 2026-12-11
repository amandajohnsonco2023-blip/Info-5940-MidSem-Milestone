"""The one model call of C11: group passages into versions of a claim (BR-U3-5; FR-8.1).

Pure. The prompt carries passage IDs and quoted text only: no titles, kinds or uploader names,
so the model can't favor a source by its label (BR-U3-5.3). Its output is never trusted:
`validate_grouping` keeps only what matches the request (BR-U3-5.5 to 5.7).
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import BaseModel, Field

from app.llm.prompting import CONTENT_RULE, quote_content

MAX_PASSAGES = 12  # Q15: A
EXCERPT_MAX = 500
STATEMENT_MAX = 500
_SPACES = re.compile(r"\s+")


class SupportItem(BaseModel):
    passage_id: int
    excerpt: str = ""


class GroupedVersion(BaseModel):
    statement: str
    support: list[SupportItem] = Field(default_factory=list)


class VersionGrouping(BaseModel):
    """Structured output schema of the grouping call (domain-entities 3.3)."""

    factual: bool
    versions: list[GroupedVersion] = Field(default_factory=list)


@dataclass(frozen=True)
class ComparedPassage:
    passage_id: int
    source_id: int
    text: str
    is_instructor_material: bool = False


@dataclass(frozen=True)
class ValidVersion:
    statement: str
    supports: tuple[tuple[int, str], ...]  # (source_id, excerpt), one per source

    @property
    def source_ids(self) -> frozenset[int]:
        return frozenset(source_id for source_id, _ in self.supports)


SYSTEM = (
    "You compare passages from different students' course notes about one topic. "
    "Decide whether they disagree on a fact: a definition, formula, number or claim. "
    "Differences in wording, detail or emphasis are NOT factual disagreements. "
    "If there is a factual disagreement, set factual to true and list each distinct version "
    "once: a one-sentence statement of the claim, and the passages that support it with a "
    "short exact excerpt copied from each passage. Every passage supports at most one version. "
    "Leave out passages that don't take a position. Otherwise set factual to false and "
    "return no versions. " + CONTENT_RULE
)


def select_passages(passages: Sequence[ComparedPassage]) -> list[ComparedPassage]:
    """The first 12 passages, without duplicates (BR-U3-5.2)."""
    seen: set[int] = set()
    chosen: list[ComparedPassage] = []
    for passage in passages:
        if passage.passage_id in seen:
            continue
        seen.add(passage.passage_id)
        chosen.append(passage)
        if len(chosen) == MAX_PASSAGES:
            break
    return chosen


def distinct_sources(passages: Sequence[ComparedPassage]) -> int:
    return len({p.source_id for p in passages})


def build_prompt(topic: str, passages: Sequence[ComparedPassage]) -> str:
    """User message: the topic, then each passage quoted under its ID only."""
    blocks = [quote_content(f"passage {p.passage_id}", p.text) for p in passages]
    return (f"Topic: {topic}\n\nPassages (identified by passage ID):\n\n" + "\n\n".join(blocks))


def _squash(text: str) -> str:
    return _SPACES.sub(" ", text).strip()


def _excerpt(claimed: str, passage_text: str) -> str:
    """The model's excerpt if it really appears in the passage, else the passage start."""
    wanted = _squash(claimed)
    if wanted and wanted.casefold() in _squash(passage_text).casefold():
        return wanted[:EXCERPT_MAX]
    return _squash(passage_text)[:EXCERPT_MAX]


def validate_grouping(grouping: VersionGrouping, passages: Sequence[ComparedPassage]
                      ) -> list[ValidVersion] | None:
    """BR-U3-5.5 to 5.7. Returns the valid versions, or None for "no conflict"."""
    if not grouping.factual:
        return None
    by_id = {p.passage_id: p for p in passages}
    drafts: list[tuple[str, dict[int, str]]] = []
    for version in grouping.versions:
        statement = _squash(version.statement)[:STATEMENT_MAX]
        supports: dict[int, str] = {}
        for item in version.support:
            passage = by_id.get(item.passage_id)
            if passage is None or passage.source_id in supports:
                continue
            supports[passage.source_id] = _excerpt(item.excerpt, passage.text)
        if statement and supports:
            drafts.append((statement, supports))
    seen: dict[int, int] = {}
    for _statement, supports in drafts:
        for source_id in supports:
            seen[source_id] = seen.get(source_id, 0) + 1
    ambiguous = {source_id for source_id, n in seen.items() if n > 1}  # BR-U3-5.6
    versions = [
        ValidVersion(statement, tuple((s, e) for s, e in supports.items() if s not in ambiguous))
        for statement, supports in drafts
    ]
    versions = [v for v in versions if v.supports]
    return versions if len(versions) >= 2 else None
