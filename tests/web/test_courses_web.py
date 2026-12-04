"""US-2.1 to US-2.4 and the U1 part of US-3.4 and US-3.5 through the web layer."""

from datetime import date

from sqlmodel import select

from app.courses.enums import CourseRole, ExamRangeStatus, JoinCodeKind, OutlineStatus
from app.courses.models import Course, Exam, Lecture, Membership
from app.courses.rules import MSG_NO_MATCH, MSG_URL, format_join_code
from app.courses.structure import name_key
from app.services_base import MSG_COURSE_INSTRUCTORS_ONLY
from tests.helpers import add_member, make_course, make_user
from tests.web.conftest import HTMX, text

COURSE = {"name": "Applied ML", "code": "info 5940", "season": "Fall", "year": "2026",
          "website_url": "https://example.edu/info5940"}


def role_of(db, user, course_id):
    db.expire_all()
    m = db.exec(select(Membership).where(Membership.user_id == user.id,
                                         Membership.course_id == course_id)).first()
    return m.role if m else None


def codes(course):
    return [course.student_join_code, course.instructor_join_code,
            format_join_code(course.student_join_code),
            format_join_code(course.instructor_join_code)]


# --- US-2.1 Create a course -----------------------------------------------------------------


def test_instructor_creates_a_course_and_becomes_its_instructor(web, db):
    instructor = make_user(db, instructor=True)
    web.login(instructor)
    response = web.post("/courses/new", COURSE)
    assert response.status_code == 303
    [course] = db.exec(select(Course)).all()
    assert response.headers["location"] == f"/courses/{course.id}"
    assert course.code == "INFO 5940" and course.website_url == COURSE["website_url"]
    assert len(course.student_join_code) == len(course.instructor_join_code) == 8
    assert role_of(db, instructor, course.id) is CourseRole.course_instructor
    page = text(web.get(f"/courses/{course.id}"))
    assert "Course created" in page
    # The website import itself arrives with U2 (US-3.1); until then the outline waits for it.
    assert 'data-testid="outline-not-imported"' in page


def test_private_url_is_refused_and_no_course_is_created(web, db):
    web.login(make_user(db, instructor=True))
    for url in ("http://127.0.0.1/x", "file:///etc/passwd", "http://localhost/", "ftp://a.edu"):
        response = web.post("/courses/new", {**COURSE, "website_url": url})
        assert response.status_code == 422 and MSG_URL in text(response)
        assert f'value="{url}"' in text(response)
    assert db.exec(select(Course)).all() == []


def test_course_code_and_term_must_be_unique(web, db):
    web.login(make_user(db, instructor=True))
    web.post("/courses/new", COURSE)
    again = web.post("/courses/new", {**COURSE, "name": "Other"})
    assert again.status_code == 422 and "already exists" in text(again)
    assert len(db.exec(select(Course)).all()) == 1


def test_create_form_field_errors(web, db):
    web.login(make_user(db, instructor=True))
    response = web.post("/courses/new", {**COURSE, "name": "", "code": "!!", "season": "Monsoon"})
    assert response.status_code == 422
    for field in ("name", "code"):
        assert f'id="{field}-error"' in text(response)
    assert 'data-testid="term-error"' in text(response)


# --- US-2.2 Share and regenerate join codes -------------------------------------------------


def test_settings_show_both_codes_with_copy_buttons(web, db):
    instructor = make_user(db, instructor=True)
    course = make_course(db, instructor)
    web.login(instructor)
    page = text(web.get(f"/courses/{course.id}/settings"))
    for kind in JoinCodeKind:
        assert f'data-testid="join-code-copy-button-{kind.value}"' in page
    assert format_join_code(course.student_join_code) in page
    assert format_join_code(course.instructor_join_code) in page
    assert "join as students" in page and "become course instructors" in page


def test_regenerate_replaces_the_code_and_the_old_one_stops_working(web, db):
    instructor = make_user(db, instructor=True)
    course = make_course(db, instructor)
    old = course.student_join_code
    web.login(instructor)
    response = web.post(f"/courses/{course.id}/join-codes/student/regenerate")
    assert response.headers["location"] == f"/courses/{course.id}/settings"
    db.expire_all()
    new = db.get(Course, course.id).student_join_code
    assert new != old
    student = make_user(db)
    web.login(student)
    refused = web.post("/join", {"code": old})
    assert refused.status_code == 422 and MSG_NO_MATCH in text(refused)
    assert web.post("/join", {"code": new}).status_code == 303


def test_htmx_regenerate_returns_the_new_card(web, db):
    instructor = make_user(db, instructor=True)
    course = make_course(db, instructor)
    web.login(instructor)
    response = web.post(f"/courses/{course.id}/join-codes/instructor/regenerate", headers=HTMX)
    db.expire_all()
    new = db.get(Course, course.id).instructor_join_code
    assert response.status_code == 200 and "<html" not in text(response)
    assert format_join_code(new) in text(response) and "old code no longer works" in text(response)
    assert web.post(f"/courses/{course.id}/join-codes/teacher/regenerate").status_code == 404


def test_students_never_see_a_join_code(web, db):
    """BR-4.4: no student page or response contains either code."""
    instructor = make_user(db, instructor=True)
    course = make_course(db, instructor)
    lecture = Lecture(course_id=course.id, number=1, title="Intro", topics=["a"])
    db.add(lecture)
    db.commit()
    student = make_user(db)
    add_member(db, student, course, CourseRole.student)
    web.login(student)
    for url in ("/courses", f"/courses/{course.id}", f"/courses/{course.id}/lectures/{lecture.id}",
                f"/courses/{course.id}/settings", "/join", "/course-requests/new"):
        body = text(web.get(url))
        assert not any(code in body for code in codes(course)), url
    denied = web.post(f"/courses/{course.id}/join-codes/student/regenerate", headers=HTMX)
    assert denied.status_code == 403 and MSG_COURSE_INSTRUCTORS_ONLY in text(denied)
    db.expire_all()
    assert not any(code in text(denied) for code in codes(db.get(Course, course.id)))


# --- US-2.3 Join with a student code ---------------------------------------------------------


def test_valid_student_code_joins_and_lands_on_the_course(web, db):
    course = make_course(db, make_user(db, instructor=True))
    student = make_user(db)
    web.login(student)
    messy = " " + format_join_code(course.student_join_code).lower() + " "
    response = web.post("/join", {"code": messy})
    assert response.headers["location"] == f"/courses/{course.id}"
    assert role_of(db, student, course.id) is CourseRole.student
    again = web.post("/join", {"code": course.student_join_code})
    assert again.headers["location"] == f"/courses/{course.id}"
    assert "You're already in this course" in text(web.get(f"/courses/{course.id}"))


def test_invalid_code_changes_nothing(web, db):
    make_course(db, make_user(db, instructor=True))
    student = make_user(db)
    web.login(student)
    response = web.post("/join", {"code": "ZZZZ-ZZZZ"})
    assert response.status_code == 422 and MSG_NO_MATCH in text(response)
    assert 'value="ZZZZ-ZZZZ"' in text(response)
    db.expire_all()
    assert db.exec(select(Membership).where(Membership.user_id == student.id)).all() == []


def test_non_members_get_404_for_course_pages(web, db):
    course = make_course(db, make_user(db, instructor=True))
    web.login(make_user(db))
    for url in (f"/courses/{course.id}", f"/courses/{course.id}/settings",
                f"/courses/{course.id}/lectures/1", f"/courses/{course.id}/jobs/1/status",
                "/courses/999"):
        response = web.get(url)
        assert response.status_code == 404 and "Course not found" in text(response), url


# --- US-2.4 Join as a TA ----------------------------------------------------------------------


def test_instructor_code_makes_a_course_instructor_without_the_global_flag(web, db):
    course = make_course(db, make_user(db, instructor=True))
    ta = make_user(db)
    web.login(ta)
    web.post("/join", {"code": course.instructor_join_code})
    assert role_of(db, ta, course.id) is CourseRole.course_instructor
    assert "Course instructor" in text(web.get("/courses"))
    assert web.get(f"/courses/{course.id}/settings").status_code == 200
    assert web.get("/courses/new").status_code == 403


def test_student_upgraded_by_the_instructor_code(web, db):
    course = make_course(db, make_user(db, instructor=True))
    user = make_user(db)
    add_member(db, user, course, CourseRole.student)
    web.login(user)
    web.post("/join", {"code": course.instructor_join_code})
    assert role_of(db, user, course.id) is CourseRole.course_instructor


def test_course_instructor_in_one_course_is_a_student_in_another(web, db):
    owner = make_user(db, instructor=True)
    a, b = make_course(db, owner), make_course(db, owner)
    ta = make_user(db)
    add_member(db, ta, a, CourseRole.course_instructor)
    add_member(db, ta, b, CourseRole.student)
    web.login(ta)
    assert web.get(f"/courses/{a.id}/settings").status_code == 200
    assert web.get(f"/courses/{b.id}/settings").status_code == 403
    assert web.post(f"/courses/{b.id}/join-codes/student/regenerate").status_code == 403


# --- US-3.4 and US-3.5 (U1 part): outline pages ----------------------------------------------


def outline_course(db):
    owner = make_user(db, instructor=True)
    course = make_course(db, owner)
    course.outline_status = OutlineStatus.imported
    db.add(course)
    lectures = [Lecture(course_id=course.id, number=n, title=f"Lecture title {n}",
                        date=date(2026, 9, n + 1), topics=[f"topic {n}a", f"topic {n}b"])
                for n in (1, 2, 3)]
    db.add_all(lectures)
    db.add(Exam(course_id=course.id, name="Prelim 1", name_key=name_key("Prelim 1"),
                date=date(2026, 10, 8), first_lecture=1, last_lecture=2,
                range_status=ExamRangeStatus.complete))
    db.add(Exam(course_id=course.id, name="Final", name_key=name_key("Final"),
                range_status=ExamRangeStatus.not_listed))
    db.commit()
    return owner, course, lectures


def test_outline_lists_lectures_and_exams(web, db):
    owner, course, lectures = outline_course(db)
    student = make_user(db)
    add_member(db, student, course, CourseRole.student)
    web.login(student)
    page = text(web.get(f"/courses/{course.id}"))
    assert page.count('data-testid="lecture-row"') == 3
    assert "Lecture title 2" in page and "topic 2a, topic 2b" in page
    assert "Wed, Sep 2" in page  # calendar date, no time zone shift (U1-UX-5)
    assert "Lectures 1-2" in page
    assert ExamRangeStatus.not_listed.reason in page


def test_lecture_page_with_previous_and_next(web, db):
    owner, course, lectures = outline_course(db)
    web.login(owner)
    page = text(web.get(f"/courses/{course.id}/lectures/{lectures[1].id}"))
    assert "Lecture 2: Lecture title 2" in page
    assert f"/lectures/{lectures[0].id}" in page and f"/lectures/{lectures[2].id}" in page
    other = make_course(db, owner)
    assert web.get(f"/courses/{other.id}/lectures/{lectures[0].id}").status_code == 404


def test_no_schedule_message(web, db):
    owner = make_user(db, instructor=True)
    course = make_course(db, owner)
    course.outline_status = OutlineStatus.no_schedule
    db.add(course)
    db.commit()
    web.login(owner)
    page = text(web.get(f"/courses/{course.id}"))
    assert "No lecture schedule was found on the course website" in page
    assert "organized by topic" in page and "coverage reporting is off" in page
