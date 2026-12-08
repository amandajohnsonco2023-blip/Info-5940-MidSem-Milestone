"""Course requests (C3; US-2.5, US-2.6; business rules 5)."""

import logging
from collections.abc import Callable

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.accounts.models import User
from app.clock import Clock
from app.courses import rules
from app.courses.enums import CourseRequestStatus
from app.courses.forms import CourseForm, CourseRequestForm
from app.courses.models import Course, CourseRequest
from app.courses.services import CourseService
from app.errors import NotFound, ValidationFailed
from app.rerun import run_with_rerun
from app.services_base import require
from app.web.permissions import Action

log = logging.getLogger(__name__)

MSG_REQUEST_SENT = "Request sent to Margins instructors"
MSG_DUPLICATE_REQUEST = "You've already requested this course"
MSG_ALREADY_HANDLED = "This request was already handled"
MSG_DISMISSED = "Request dismissed"


class DuplicateRequest(ValidationFailed):
    def __init__(self) -> None:
        super().__init__({"website_url": MSG_DUPLICATE_REQUEST})


class RequestAlreadyHandled(ValidationFailed):
    def __init__(self) -> None:
        super().__init__({"_form": MSG_ALREADY_HANDLED})


class CourseRequestService:
    def __init__(self, session: Session, clock: Clock, courses: CourseService | None = None,
                 on_course_created: Callable[[Course, User], None] | None = None):
        self.session = session
        self.clock = clock
        self.courses = courses or CourseService(session, clock,
                                                on_course_created=on_course_created)

    def submit(self, user: User, form: CourseRequestForm) -> CourseRequest:
        """BR-5.1 to BR-5.3. A duplicate open request gives the user's message (no rerun)."""
        require(Action.submit_course_request, None, user.is_instructor)
        key = rules.url_compare_key(form.website_url)
        try:
            duplicate = self.session.exec(
                select(CourseRequest.id).where(
                    CourseRequest.submitted_by == user.id,
                    CourseRequest.website_url_key == key,
                    CourseRequest.status == CourseRequestStatus.open,
                )
            ).first()
            if duplicate is not None:
                raise DuplicateRequest()
            request = CourseRequest(
                submitted_by=user.id,
                course_name=form.course_name,
                website_url=form.website_url,
                website_url_key=key,
                instructor_email=form.instructor_email,
                created_at=self.clock.now(),
            )
            self.session.add(request)
            self.session.commit()
        except IntegrityError:
            self.session.rollback()
            raise DuplicateRequest() from None
        except BaseException:
            self.session.rollback()
            raise
        log.info("Course request submitted: request %s by user %s", request.id, user.id)
        return request

    def list_open(self, viewer: User) -> list[CourseRequest]:
        """BR-5.4: open requests, oldest first, for instructor accounts only."""
        require(Action.list_course_requests, None, viewer.is_instructor)
        return list(
            self.session.exec(
                select(CourseRequest)
                .where(CourseRequest.status == CourseRequestStatus.open)
                .order_by(CourseRequest.created_at, CourseRequest.id)
            ).all()
        )

    def list_mine(self, user: User) -> list[CourseRequest]:
        """BR-5.9: the submitter's own requests, newest first."""
        return list(
            self.session.exec(
                select(CourseRequest)
                .where(CourseRequest.submitted_by == user.id)
                .order_by(CourseRequest.created_at.desc(), CourseRequest.id.desc())
            ).all()
        )

    def get_open(self, viewer: User, request_id: int) -> CourseRequest:
        """For prefilling the course form (BR-5.6). Resolved: RequestAlreadyHandled."""
        require(Action.act_on_course_request, None, viewer.is_instructor)
        request = self.session.get(CourseRequest, request_id)
        if request is None:
            raise NotFound()
        if request.status is not CourseRequestStatus.open:
            raise RequestAlreadyHandled()
        return request

    def create_from_request(self, viewer: User, request_id: int, form: CourseForm) -> Course:
        """BR-5.6: create the course and mark the request created, in one transaction."""
        require(Action.act_on_course_request, None, viewer.is_instructor)
        require(Action.create_course, None, viewer.is_instructor)

        def use_case() -> Course:
            try:
                request = self.get_open(viewer, request_id)
                course = self.courses.insert_course(viewer, form)
                request.status = CourseRequestStatus.created
                request.resolved_by = viewer.id
                request.resolved_at = self.clock.now()
                request.course_id = course.id
                self.session.add(request)
                self.session.commit()
                return course
            except IntegrityError as error:
                self.courses.handle_integrity_error(error, form)
                raise
            except BaseException:
                self.session.rollback()
                raise

        course = run_with_rerun(use_case)
        log.info("Course request %s created as course %s", request_id, course.id)
        self.courses.notify_created(course, viewer)
        return course

    def dismiss(self, viewer: User, request_id: int) -> None:
        """BR-5.7, BR-5.8."""
        require(Action.act_on_course_request, None, viewer.is_instructor)
        try:
            request = self.get_open(viewer, request_id)
            request.status = CourseRequestStatus.dismissed
            request.resolved_by = viewer.id
            request.resolved_at = self.clock.now()
            self.session.add(request)
            self.session.commit()
        except BaseException:
            self.session.rollback()
            raise
        log.info("Course request %s dismissed by user %s", request_id, viewer.id)
