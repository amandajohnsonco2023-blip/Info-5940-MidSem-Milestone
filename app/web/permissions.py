"""The permission matrix as one pure function (BR-7.5, business rules 7.1)."""

from enum import StrEnum

from app.courses.enums import CourseRole


class Action(StrEnum):
    view_my_courses = "view_my_courses"
    join_course = "join_course"
    submit_course_request = "submit_course_request"
    create_course = "create_course"
    list_course_requests = "list_course_requests"
    act_on_course_request = "act_on_course_request"
    view_course = "view_course"
    poll_job = "poll_job"
    manage_course = "manage_course"  # settings, see and regenerate join codes


ANY_SIGNED_IN = {Action.view_my_courses, Action.join_course, Action.submit_course_request}
INSTRUCTOR_FLAG = {Action.create_course, Action.list_course_requests, Action.act_on_course_request}
MEMBER = {Action.view_course, Action.poll_job}
COURSE_INSTRUCTOR = {Action.manage_course}
COURSE_ACTIONS = MEMBER | COURSE_INSTRUCTOR


def can(action: Action, role: CourseRole | None, is_instructor: bool) -> bool:
    """May a signed-in user with `role` in the course (None = not a member) do `action`?

    Course actions depend only on the role in that course (BR-7.6); the global instructor
    flag adds only "create course" and the course-request actions.
    """
    if action in ANY_SIGNED_IN:
        return True
    if action in INSTRUCTOR_FLAG:
        return is_instructor
    if action in MEMBER:
        return role is not None
    if action in COURSE_INSTRUCTOR:
        return role is CourseRole.course_instructor
    return False
