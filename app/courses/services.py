"""Courses and membership (C3): create, list, join codes, joining. R5, S6, BR-3, BR-4."""

import logging
import secrets
from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, or_, select

from app.accounts.models import User
from app.clock import Clock
from app.courses import rules
from app.courses.enums import CourseRole, JoinCodeKind, Season
from app.courses.forms import CourseForm
from app.courses.models import Course, CourseContext, CourseWithRole, Membership
from app.errors import NotFound, ValidationFailed
from app.rerun import Collision, run_with_rerun
from app.services_base import integrity_mentions, require
from app.web.permissions import Action

log = logging.getLogger(__name__)

MAX_CODE_DRAWS = 10  # BR-4.2
JOIN_CODE_COLUMNS = ("courses.student_join_code", "courses.instructor_join_code")
COURSE_IDENTITY_COLUMNS = ("courses.code",)
# Within one year: Winter (January) comes first, Fall last.
SEASON_ORDER = {Season.Winter: 0, Season.Spring: 1, Season.Summer: 2, Season.Fall: 3}


class CourseExists(ValidationFailed):
    def __init__(self, code: str, season: Season, year: int) -> None:
        super().__init__({"code": f"{code} already exists for {season.value} {year}"})


class JoinCodeExhausted(RuntimeError):
    """No unused join code after 10 draws (BR-4.2); shown as the 500 page."""


@dataclass(frozen=True)
class JoinResult:
    course: Course
    membership: Membership
    message: str


class CourseService:
    def __init__(
        self,
        session: Session,
        clock: Clock,
        choice: Callable[[str], str] = secrets.choice,
        on_course_created: Callable[[Course, User], None] | None = None,
    ) -> None:
        self.session = session
        self.clock = clock
        self.choice = choice  # injectable random source for join codes (tests force collisions)
        # Called once after a course is committed; U2 registers its site import here
        # (U2 BR-U2-12, NFR design Q10: A). U1 itself never imports U2.
        self.on_course_created = on_course_created

    def notify_created(self, course: Course, creator: User) -> None:
        """Run the course-created hook; a failure is logged and never undoes the course."""
        if self.on_course_created is None:
            return
        try:
            self.on_course_created(course, creator)
        except Exception:
            log.error("Course-created hook failed for course %s", course.id, exc_info=True)

    # --- join codes -----------------------------------------------------------------------

    def _code_in_use(self, code: str) -> bool:
        statement = select(Course.id).where(
            or_(Course.student_join_code == code, Course.instructor_join_code == code)
        )
        return self.session.exec(statement).first() is not None

    def new_join_code(self, exclude: set[str] | None = None) -> str:
        """A code not used in either column of any course (BR-4.2), up to 10 draws."""
        exclude = exclude or set()
        for _ in range(MAX_CODE_DRAWS):
            code = rules.generate_join_code(self.choice)
            if code not in exclude and not self._code_in_use(code):
                return code
        raise JoinCodeExhausted("Could not find an unused join code after 10 draws")

    # --- create ---------------------------------------------------------------------------

    def insert_course(self, creator: User, form: CourseForm) -> Course:
        """Insert course, creator membership and codes WITHOUT committing (shared with C3 requests).

        Raises CourseExists when (code, term) is taken (BR-3.2).
        """
        exists = self.session.exec(
            select(Course.id).where(
                Course.code == form.code,
                Course.term_season == form.season,
                Course.term_year == form.year,
            )
        ).first()
        if exists is not None:
            raise CourseExists(form.code, form.season, form.year)
        student_code = self.new_join_code()
        instructor_code = self.new_join_code(exclude={student_code})
        now = self.clock.now()
        course = Course(
            name=form.name,
            code=form.code,
            term_season=form.season,
            term_year=form.year,
            website_url=form.website_url,
            student_join_code=student_code,
            instructor_join_code=instructor_code,
            created_by=creator.id,
            created_at=now,
        )
        self.session.add(course)
        self.session.flush()
        self.session.add(
            Membership(
                user_id=creator.id,
                course_id=course.id,
                role=CourseRole.course_instructor,
                joined_at=now,
            )
        )
        self.session.flush()
        return course

    def handle_integrity_error(self, error: IntegrityError, form: CourseForm) -> None:
        """Roll back, then turn a uniqueness failure into a rerun or the user's message."""
        self.session.rollback()
        if integrity_mentions(error, *JOIN_CODE_COLUMNS):
            raise Collision() from error
        if integrity_mentions(error, *COURSE_IDENTITY_COLUMNS):
            raise CourseExists(form.code, form.season, form.year) from error
        raise error

    def create_course(self, creator: User, form: CourseForm) -> Course:
        """BR-3.1 to BR-3.3: course, creator membership and both codes in one use case."""
        require(Action.create_course, None, creator.is_instructor)

        def use_case() -> Course:
            try:
                course = self.insert_course(creator, form)
                self.session.commit()
                return course
            except IntegrityError as error:
                self.handle_integrity_error(error, form)
                raise
            except BaseException:
                self.session.rollback()
                raise

        course = run_with_rerun(use_case)
        log.info("Course created: course %s by user %s", course.id, creator.id)
        self.notify_created(course, creator)
        return course

    # --- read -----------------------------------------------------------------------------

    def get_course(self, course_id: int) -> Course:
        course = self.session.get(Course, course_id)
        if course is None:
            raise NotFound("Course not found")
        return course

    def list_my_courses(self, user: User) -> list[CourseWithRole]:
        """Newest term first, then code (business logic 3.2)."""
        rows = self.session.exec(
            select(Course, Membership.role)
            .join(Membership, Membership.course_id == Course.id)
            .where(Membership.user_id == user.id)
        ).all()
        items = [CourseWithRole(course, role) for course, role in rows]
        items.sort(key=lambda c: c.course.code)
        items.sort(
            key=lambda c: (c.course.term_year, SEASON_ORDER[c.course.term_season]), reverse=True
        )
        return items

    # --- regenerate -----------------------------------------------------------------------

    def regenerate_join_code(self, ctx: CourseContext, kind: JoinCodeKind) -> str:
        """BR-4.3: replace one code at once; the old code stops matching."""
        require(Action.manage_course, ctx.role, ctx.user.is_instructor)
        course_id = ctx.course.id

        def use_case() -> str:
            try:
                course = self.get_course(course_id)
                code = self.new_join_code()
                if kind is JoinCodeKind.student:
                    course.student_join_code = code
                else:
                    course.instructor_join_code = code
                self.session.add(course)
                self.session.commit()
                return code
            except IntegrityError as error:
                self.session.rollback()
                if integrity_mentions(error, *JOIN_CODE_COLUMNS):
                    raise Collision() from error
                raise
            except BaseException:
                self.session.rollback()
                raise

        code = run_with_rerun(use_case)
        log.info("Join code regenerated: course %s, kind %s", course_id, kind.value)
        return code


class MembershipService:
    def __init__(self, session: Session, clock: Clock) -> None:
        self.session = session
        self.clock = clock

    def get_membership(self, user: User, course_id: int) -> Membership | None:
        return self.session.exec(
            select(Membership).where(
                Membership.user_id == user.id, Membership.course_id == course_id
            )
        ).first()

    def get_role(self, user: User, course_id: int) -> CourseRole | None:
        membership = self.get_membership(user, course_id)
        return membership.role if membership else None

    def join_by_code(self, user: User, code: str) -> JoinResult:
        """BR-4.5 to BR-4.9. A simultaneous join by the same user is rerun (BR-11.1)."""
        require(Action.join_course, None, user.is_instructor)
        code = rules.normalize_join_code(code)

        def use_case() -> JoinResult:
            try:
                result = self._join_once(user, code)
                self.session.commit()
                return result
            except IntegrityError as error:
                self.session.rollback()
                if integrity_mentions(error, "memberships.user_id"):
                    raise Collision() from error
                raise
            except BaseException:
                self.session.rollback()
                raise

        result = run_with_rerun(use_case)
        log.info(
            "Join: user %s, course %s, role %s",
            user.id,
            result.course.id,
            result.membership.role.value,
        )
        return result

    def _join_once(self, user: User, code: str) -> JoinResult:
        course = self.session.exec(
            select(Course).where(
                or_(Course.student_join_code == code, Course.instructor_join_code == code)
            )
        ).first()
        if course is None:
            raise ValidationFailed({"code": rules.MSG_NO_MATCH})
        kind = (
            JoinCodeKind.student if course.student_join_code == code else JoinCodeKind.instructor
        )
        membership = self.get_membership(user, course.id)
        outcome = rules.resolve_join(membership.role if membership else None, kind.role)
        now = self.clock.now()
        if membership is None:
            membership = Membership(
                user_id=user.id, course_id=course.id, role=outcome.role, joined_at=now
            )
            self.session.add(membership)
        elif outcome.change == "upgraded":
            membership.role = outcome.role
            membership.role_changed_at = now
            self.session.add(membership)
        self.session.flush()
        return JoinResult(course, membership, rules.join_message(outcome, course.name))
