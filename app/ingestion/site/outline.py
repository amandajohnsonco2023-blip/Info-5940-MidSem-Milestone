"""Outline extraction: model schema, prompt and `build_outline` (BR-U2-11.11 to 11.13). Pure.

The model reports what the site says; `build_outline` alone decides what Margins stores, and
its output always passes U1's outline validation (P-4.7, P-4.8).
"""

from dataclasses import dataclass
from datetime import date
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, Field

from app.courses.models import ExtractedExam, ExtractedLecture, ExtractedOutline
from app.ingestion.site.limits import (
    OUTLINE_EXTRA_PAGES,
    OUTLINE_PAGE_CHARS,
    SCHEDULE_KEYWORDS,
    SCHEDULE_SEGMENTS,
)
from app.llm.prompting import CONTENT_RULE, quote_content
from app.llm.types import Message

NUMBER_MIN, NUMBER_MAX = 1, 999
TITLE_MAX, TOPICS_MAX, TOPIC_MAX, EXAM_NAME_MAX = 200, 20, 100, 100
MIN_SCHEDULE_LECTURES = 2  # FD Q22: A

EntryKind = Literal["lecture", "exam", "review", "holiday", "other"]


class RawOutlineEntry(BaseModel):
    kind: EntryKind
    number: int | None = None
    date: str | None = Field(default=None, description="ISO date YYYY-MM-DD if the site shows one")
    title: str | None = None
    topics: list[str] = Field(default_factory=list)
    exam_first_lecture: int | None = None
    exam_last_lecture: int | None = None


class RawOutline(BaseModel):
    entries: list[RawOutlineEntry] = Field(default_factory=list)


@dataclass(frozen=True)
class OutlinePage:
    url: str
    title: str
    text: str
    link_text: str | None
    is_entry: bool


SYSTEM = (
    "You read a university course website and list its lecture schedule and exams exactly "
    "as the site states them. Return one entry per schedule row or listed item, in the order "
    "they appear. kind is 'lecture' for a class meeting with content, 'exam' for an exam or "
    "prelim, 'review' for a review session, 'holiday' for a break, otherwise 'other'. Give a "
    "lecture number only if the site shows one, a date (YYYY-MM-DD) only if the site shows one, "
    "and an exam's first and last lecture numbers only if the site states that range. Never "
    "guess or infer missing numbers, dates or ranges. If there is no schedule, return no "
    "entries. " + CONTENT_RULE
)


def _one_line(value: str | None) -> str:
    return " ".join((value or "").split())


def _name_key(name: str) -> str:
    """Same as U1 `name_key` (checked by a test): casefolded, whitespace collapsed."""
    return " ".join(name.split()).casefold()


def _number(value: int | None) -> int | None:
    return value if value is not None and NUMBER_MIN <= value <= NUMBER_MAX else None


def _date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value.strip()[:10])
    except ValueError:
        return None


def _topics(topics: list[str]) -> list[str]:
    cleaned = [_one_line(t)[:TOPIC_MAX] for t in topics]
    return [t for t in cleaned if t][:TOPICS_MAX]


def _lecture(number: int, entry: RawOutlineEntry) -> ExtractedLecture:
    title = _one_line(entry.title)[:TITLE_MAX] or f"Lecture {number}"
    return ExtractedLecture(number=number, date=_date(entry.date), title=title,
                            topics=_topics(entry.topics))


def _numbered(entries: list[RawOutlineEntry]) -> list[ExtractedLecture]:
    seen: dict[int, ExtractedLecture] = {}
    for entry in entries:
        number = _number(entry.number)
        if number is not None and number not in seen:
            seen[number] = _lecture(number, entry)
    return list(seen.values())


def build_outline(raw: RawOutline) -> ExtractedOutline | None:
    """BR-U2-11.12, 11.13. None means "no schedule found" (FR-3.5)."""
    lectures_raw = [e for e in raw.entries if e.kind == "lecture"]
    candidates = [e for e in lectures_raw
                  if _number(e.number) is not None or _date(e.date) is not None]
    if len(candidates) < MIN_SCHEDULE_LECTURES:
        return None
    site_numbers = True
    if all(_number(e.number) is not None for e in candidates):  # rule (a)
        lectures = _numbered(candidates)
    elif all(_date(e.date) is not None for e in candidates):  # rule (b): FD Q23: A
        site_numbers = False
        ordered = sorted(enumerate(candidates), key=lambda p: (_date(p[1].date), p[0]))
        lectures = [_lecture(i, entry) for i, (_, entry) in enumerate(ordered, start=1)]
    else:  # rules (c) and (d)
        lectures = _numbered(candidates)
    if len(lectures) < MIN_SCHEDULE_LECTURES:
        return None
    return ExtractedOutline(lectures=lectures, exams=_exams(raw, site_numbers))


def _exams(raw: RawOutline, site_numbers: bool) -> list[ExtractedExam]:
    exams: dict[str, ExtractedExam] = {}
    for entry in raw.entries:
        if entry.kind != "exam":
            continue
        name = _one_line(entry.title)[:EXAM_NAME_MAX]
        if not name or _name_key(name) in exams:
            continue
        first = _number(entry.exam_first_lecture) if site_numbers else None
        last = _number(entry.exam_last_lecture) if site_numbers else None
        exams[_name_key(name)] = ExtractedExam(name=name, date=_date(entry.date),
                                               first_lecture=first, last_lecture=last)
    return list(exams.values())


def _schedule_like(page: OutlinePage) -> bool:
    text = (page.link_text or "").lower()
    last = urlsplit(page.url).path.rstrip("/").rsplit("/", 1)[-1].lower()
    last = last.removesuffix(".html").removesuffix(".htm").removesuffix(".php")
    return any(word in text for word in SCHEDULE_KEYWORDS) or last in SCHEDULE_SEGMENTS


def choose_outline_pages(pages: list[OutlinePage]) -> list[OutlinePage]:
    """BR-U2-11.11 (FD Q21: A): the entry page plus up to 3 schedule-like pages, each URL
    once (two links can redirect to the same page)."""
    unique = list({page.url: page for page in reversed(pages)}.values())[::-1]
    entry = [p for p in unique if p.is_entry]
    extra = [p for p in unique if not p.is_entry and _schedule_like(p)][:OUTLINE_EXTRA_PAGES]
    return entry[:1] + extra


def outline_messages(pages: list[OutlinePage], term: str | None = None) -> list[Message]:
    blocks = [quote_content(f"{page.title} ({page.url})", page.text[:OUTLINE_PAGE_CHARS])
              for page in choose_outline_pages(pages)]
    context = (f"This course runs in {term}. When the site shows a date without a year, use "
               "the year of this term.\n\n") if term else ""
    return [Message.user(context + "Course website pages:\n\n" + "\n\n".join(blocks))]
