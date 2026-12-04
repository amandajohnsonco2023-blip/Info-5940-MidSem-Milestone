"""`seed-demo`: one demo course with an outline and three logins (U1-MAINT-4).

Goes through the existing services only: the instructor flag is set by the seeding code
(US-1.3), the course by CourseService, joins by MembershipService, the outline by
replace_structure (the only outline writer, BR-6.1). Running it again changes nothing.
"""

from dataclasses import dataclass
from datetime import date, timedelta

from sqlmodel import Session, select

from app.accounts.forms import SignUpForm
from app.accounts.models import User
from app.accounts.passwords import DEFAULT_ROUNDS
from app.accounts.seed import SeedRow, seed_instructor_rows
from app.accounts.services import AccountService
from app.clock import Clock
from app.courses.enums import OutlineStatus, Season
from app.courses.forms import CourseForm
from app.courses.models import Course, ExtractedExam, ExtractedLecture, ExtractedOutline
from app.courses.services import CourseService, MembershipService
from app.courses.structure import CourseStructureService

# LOCAL DEMO PASSWORDS ONLY. Never use them for a real account.
DEMO_WARNING = "These are local demo passwords only. Never use them for a real account."
INSTRUCTOR = ("demo.instructor@margins.example", "Dana Demo (Instructor)", "demo-instructor-pw")
STUDENTS = [
    ("demo.student1@margins.example", "Sam Student", "demo-student-pw"),
    ("demo.student2@margins.example", "Riley Student", "demo-student-pw"),
]
COURSE_NAME = "Applied Machine Learning (Demo)"
COURSE_CODE = "DEMO 5940"
COURSE_SEASON, COURSE_YEAR = Season.Fall, 2026

_TOPICS = [
    ("Course overview", ["syllabus", "what is machine learning"]),
    ("Linear regression", ["least squares", "gradient descent"]),
    ("Logistic regression", ["sigmoid", "cross-entropy loss"]),
    ("Regularization", ["L1", "L2", "bias-variance tradeoff"]),
    ("Decision trees", ["entropy", "information gain"]),
    ("Ensembles", ["bagging", "random forests", "boosting"]),
    ("Support vector machines", ["margins", "kernels"]),
    ("Neural networks", ["perceptron", "backpropagation"]),
    ("Convolutional networks", ["convolutions", "pooling"]),
    ("Language models", ["tokens", "embeddings", "attention"]),
    ("Clustering", ["k-means", "hierarchical clustering"]),
    ("Evaluation", ["cross-validation", "precision and recall"]),
]


def demo_outline() -> ExtractedOutline:
    start = date(2026, 8, 27)
    lectures = [
        # Two lectures a week, Thursday and the following Tuesday.
        ExtractedLecture(
            number=i,
            date=start + timedelta(days=7 * ((i - 1) // 2) + 5 * ((i - 1) % 2)),
            title=title,
            topics=topics,
        )
        for i, (title, topics) in enumerate(_TOPICS, start=1)
    ]
    exams = [
        ExtractedExam(name="Prelim 1", date=date(2026, 10, 6), first_lecture=1, last_lecture=6),
        # The site lists where Prelim 2 starts but not where it ends.
        ExtractedExam(name="Prelim 2", date=date(2026, 11, 10), first_lecture=7),
        ExtractedExam(name="Final", date=date(2026, 12, 15)),
    ]
    return ExtractedOutline(lectures=lectures, exams=exams)


@dataclass(frozen=True)
class DemoReport:
    course: Course
    logins: list[tuple[str, str, str]]  # (role, email, password)
    created_anything: bool


def _ensure_account(accounts: AccountService, email: str, name: str, password: str) -> bool:
    if accounts.find_by_email(email) is not None:
        return False
    accounts.sign_up(SignUpForm(email=email, display_name=name, password=password))
    return True


def seed_demo(session: Session, clock: Clock, bcrypt_rounds: int = DEFAULT_ROUNDS) -> DemoReport:
    accounts = AccountService(session, clock, bcrypt_rounds)
    created = False

    created |= _ensure_account(accounts, *INSTRUCTOR)
    report = seed_instructor_rows(
        session, [SeedRow(1, INSTRUCTOR[0], INSTRUCTOR[1])], clock, bcrypt_rounds
    )
    created |= bool(report.created or report.flagged)
    instructor = accounts.find_by_email(INSTRUCTOR[0])
    assert instructor is not None

    courses = CourseService(session, clock)
    course = session.exec(
        select(Course).where(
            Course.code == COURSE_CODE,
            Course.term_season == COURSE_SEASON,
            Course.term_year == COURSE_YEAR,
        )
    ).first()
    if course is None:
        course = courses.create_course(
            instructor,
            CourseForm(name=COURSE_NAME, code=COURSE_CODE, season=COURSE_SEASON,
                       year=COURSE_YEAR),
        )
        created = True
    if course.outline_status is not OutlineStatus.imported:
        CourseStructureService(session, clock).replace_structure(course.id, demo_outline())
        created = True

    memberships = MembershipService(session, clock)
    for email, name, password in STUDENTS:
        created |= _ensure_account(accounts, email, name, password)
        student = session.exec(select(User).where(User.email == email)).one()
        if memberships.get_role(student, course.id) is None:
            memberships.join_by_code(student, course.student_join_code)
            created = True

    logins = [("Instructor", INSTRUCTOR[0], INSTRUCTOR[2])] + [
        ("Student", email, password) for email, _, password in STUDENTS
    ]
    session.refresh(course)
    return DemoReport(course=course, logins=logins, created_anything=created)
