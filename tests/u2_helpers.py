"""U2 test helpers: a course with an instructor and students, outlines, runners, uploads."""

from dataclasses import dataclass
from datetime import date

from sqlmodel import Session, select

from app.courses.enums import CourseRole
from app.courses.models import (
    CourseContext,
    ExtractedExam,
    ExtractedLecture,
    ExtractedOutline,
    Lecture,
)
from app.courses.structure import CourseStructureService
from app.ingestion.models import Passage
from app.jobs.models import Job
from app.jobs.runner import InlineExecutor, JobRunner
from app.llm.fake import FakeModelClient
from app.sources.models import Source, SourceLectureTag
from app.sources.service import SourceService, UploadedFile
from tests.helpers import add_member, context, make_course, make_user

NOTE = (b"# Linked lists\n\nA node holds a value and a reference to the next node. "
        b"Inserting at the head is constant time.\n")
DIM = 16


@dataclass
class World:
    course: object
    instructor: object
    student: object
    other: object

    @property
    def prof(self) -> CourseContext:
        return context(self.instructor, self.course, CourseRole.course_instructor)

    @property
    def me(self) -> CourseContext:
        return context(self.student, self.course, CourseRole.student)

    @property
    def classmate(self) -> CourseContext:
        return context(self.other, self.course, CourseRole.student)


def make_world(session: Session, website_url: str | None = None) -> World:
    instructor = make_user(session, instructor=True, name="Prof Rivera")
    student = make_user(session, name="Priya Raman")
    other = make_user(session, name="Jordan Lee")
    course = make_course(session, instructor)
    if website_url:
        course.website_url = website_url
        session.add(course)
        session.commit()
    add_member(session, student, course, CourseRole.student)
    add_member(session, other, course, CourseRole.student)
    return World(course, instructor, student, other)


def set_outline(session: Session, clock, course_id: int, numbers=(1, 2, 3), exams=()):
    outline = ExtractedOutline(
        lectures=[ExtractedLecture(number=n, date=date(2026, 9, n), title=f"Lecture {n} topic",
                                   topics=["nodes"]) for n in numbers],
        exams=[ExtractedExam(name=name) for name in exams])
    return CourseStructureService(session, clock).replace_structure(course_id, outline)


def lecture_ids(session: Session, course_id: int) -> dict[int, int]:
    rows = session.exec(select(Lecture).where(Lecture.course_id == course_id)).all()
    return {lecture.number: lecture.id for lecture in rows}


def inline_runner(session_factory, clock) -> JobRunner:
    return JobRunner(InlineExecutor(), session_factory, clock)


def services(session, session_factory, clock, model: FakeModelClient | None = None):
    model = model or FakeModelClient(DIM)
    return SourceService(session, clock, model, inline_runner(session_factory, clock)), model


def upload(service: SourceService, ctx, data: bytes = NOTE, name: str = "notes.md",
           title: str = "Lecture 5", display: str = "anonymous"):
    return service.upload(ctx, UploadedFile(name, data), {"title": title,
                                                          "name_display": display})


def passages_of(session: Session, source_id: int) -> list[Passage]:
    return list(session.exec(select(Passage).where(Passage.source_id == source_id)
                             .order_by(Passage.ordinal)).all())


def tags_of(session: Session, source_id: int) -> set[int]:
    return set(session.exec(select(SourceLectureTag.lecture_id)
                            .where(SourceLectureTag.source_id == source_id)).all())


def fresh(session: Session, model, ident):
    session.expire_all()
    return session.get(model, ident)


def job(session: Session, job_id: int) -> Job:
    session.expire_all()
    return session.get(Job, job_id)


def source(session: Session, source_id: int) -> Source | None:
    session.expire_all()
    return session.get(Source, source_id)
