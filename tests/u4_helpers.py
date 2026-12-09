"""U4 test helpers: a course with a schedule and an exam, tool contexts, scripted agent turns
and the CP4 seed course (plan Step 7; U4-TEST-2)."""

from dataclasses import dataclass
from datetime import date
from itertools import count

from sqlmodel import Session, select

from app.agent.context import ToolContext, acting_context
from app.conflicts.grouping import VersionGrouping
from app.courses.models import (
    Exam,
    ExtractedExam,
    ExtractedLecture,
    ExtractedOutline,
    Lecture,
)
from app.courses.structure import CourseStructureService
from app.llm.fake import FakeModelClient
from app.llm.types import ModelTurn, ToolCall
from app.sources.enums import SourceKind
from app.trust.service import TrustService
from tests.u2_helpers import DIM, World, make_world
from tests.u3_helpers import add_source, first_passage, grouping

_calls = count(1)

TITLES = {1: "Intro", 2: "Regression", 3: "Trees", 4: "Graphs", 5: "Heaps"}


def set_schedule(session: Session, clock, course_id: int, numbers=(1, 2, 3, 4, 5),
                 exams=(("Prelim 1", 1, 3),)) -> None:
    outline = ExtractedOutline(
        lectures=[ExtractedLecture(number=n, date=date(2026, 9, n),
                                   title=TITLES.get(n, f"Topic {n}"), topics=["basics"])
                  for n in numbers],
        exams=[ExtractedExam(name=name, first_lecture=first, last_lecture=last)
               for name, first, last in exams])
    CourseStructureService(session, clock).replace_structure(course_id, outline)
    session.commit()


def lectures_by_number(session: Session, course_id: int) -> dict[int, Lecture]:
    rows = session.exec(select(Lecture).where(Lecture.course_id == course_id)).all()
    return {lecture.number: lecture for lecture in rows}


def exam_id(session: Session, course_id: int, name: str = "Prelim 1") -> int:
    return session.exec(select(Exam.id).where(Exam.course_id == course_id,
                                              Exam.name == name)).one()


def tool_context(session: Session, clock, model, world: World, numbers=None, *,
                 has_schedule: bool = True, thin_threshold: int = 2) -> ToolContext:
    """A context for the lectures with these numbers (all lectures when None; whole course
    when there is no schedule)."""
    lectures = lectures_by_number(session, world.course.id)
    chosen = [lectures[n] for n in sorted(lectures) if numbers is None or n in numbers]
    scope = tuple(lec.id for lec in chosen) if has_schedule else None
    return ToolContext(
        acting=acting_context(world.course), session=session, model=model, clock=clock,
        scope_lecture_ids=scope, scope_label="Test scope", has_schedule=has_schedule,
        thin_threshold=thin_threshold,
        lecture_labels={lec.id: (lec.number, lec.title) for lec in chosen} if has_schedule
        else {})


def call(name: str, **arguments) -> ToolCall:
    n = next(_calls)
    return ToolCall(f"call-{n}", name, arguments, signature=f"sig-{n}".encode())


def tools(*calls: ToolCall) -> ModelTurn:
    return ModelTurn(None, tuple(calls))


def text(value: str) -> ModelTurn:
    return ModelTurn(value)


def fake() -> FakeModelClient:
    return FakeModelClient(DIM)


@dataclass
class Seed:
    world: World
    lectures: dict[int, Lecture]
    exam_id: int
    a: int  # source IDs
    b: int
    c: int
    anon: int
    material: int


SECRET_NAME = "Priya Raman"  # the student in make_world; uploads the anonymous note


def seed_course(session: Session, clock, dim: int = DIM) -> Seed:
    """CP4 seed (U4-TEST-2): lectures 1-5, Prelim 1 = lectures 1-3. Lecture 1 has 2 notes,
    lecture 2 one note (thin), lecture 3 none (missing). Two notes and instructor material
    disagree about tree height; one note is anonymous; the instructor endorses note `a`."""
    world = make_world(session)
    set_schedule(session, clock, world.course.id)
    lectures = lectures_by_number(session, world.course.id)

    def add(body: str, **kwargs):
        return add_source(session, world.course.id, body, dim=dim, **kwargs)

    l1, l2 = lectures[1].id, lectures[2].id
    a = add("A balanced tree has height log n.", title="Tree notes A",
            uploader_id=world.other.id, lecture_ids=[l1]).id
    b = add("A balanced tree has height n.", title="Tree notes B", uploader_id=world.other.id,
            lecture_ids=[l1]).id
    anon = add("Regression fits a line to data points.", title="Regression notes",
               uploader_id=world.student.id, anonymous=True, lecture_ids=[l2]).id
    material = add("Balanced tree height is log n.", title="Slides",
                   kind=SourceKind.professor_material, uploader_id=world.instructor.id,
                   lecture_ids=[l1]).id
    c = add("Untagged notes about trees and height.", title="Loose notes",
            uploader_id=world.other.id).id
    TrustService(session, clock).set_endorsement(world.prof, a, True)
    return Seed(world, lectures, exam_id(session, world.course.id), a, b, c, anon, material)


def pids(session, seed):
    return {name: first_passage(session, getattr(seed, name)).id
            for name in ("a", "b", "c", "anon", "material")}


def script_success(model, session, seed, *, place_conflict: bool = False, secret: str = "",
                   resolved: bool = False):
    """Outline, one search, one comparison (or resolved conflicts), then the guide text."""
    p = pids(session, seed)
    model.queue_turn(tools(call("get_course_outline")))
    model.queue_turn(tools(call("retrieve_passages", query=f"balanced tree height {secret}",
                                top_k=12)))
    if resolved:
        model.queue_turn(tools(call("get_resolved_conflicts")))
    else:
        model.queue_structured(VersionGrouping, grouping(("log n", [p["a"], p["material"]]),
                                                         ("n", [p["b"]])))
        model.queue_turn(tools(call("compare_passages", topic="Tree height",
                                    passage_ids=[f"P{p['a']}", f"P{p['b']}",
                                                 f"P{p['material']}"],
                                    lecture_id=seed.lectures[1].id)))
    conflict = "\n[C1]\n" if place_conflict else ""
    model.queue_turn(text(
        f"## Lecture 1: Intro\n\n"
        f"- A balanced tree has height log n. [P{p['a']}][P{p['material']}]\n"
        f"- Trees have nodes.\n{conflict}\n"
        f"## Lecture 2: Regression\n\nRegression fits a line. [P{p['anon']}] {secret}\n\n"
        f"## Lecture 3: Trees\n\nAn unsupported claim.\n"))
