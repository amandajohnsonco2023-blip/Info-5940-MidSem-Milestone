"""US-1.1, US-1.2, US-1.3 acceptance scenarios through the web layer (PBT-10 examples)."""

from sqlmodel import select

from app.accounts.models import User
from app.accounts.rules import MSG_EMAIL_TAKEN, MSG_LOGIN_FAILED
from app.courses.enums import CourseRole
from tests.helpers import TEST_PASSWORD, add_member, make_course, make_user
from tests.web.conftest import text

SIGNUP = {"email": "New.Student@Example.EDU", "display_name": "Nia", "password": "longenough1"}


def users(db):
    db.expire_all()
    return db.exec(select(User)).all()


# --- US-1.1 Sign up -------------------------------------------------------------------------


def test_sign_up_creates_a_student_account_and_signs_in(web, db):
    response = web.post("/signup", SIGNUP)
    assert (response.status_code, response.headers["location"]) == (303, "/courses")
    [user] = users(db)
    assert user.email == "new.student@example.edu" and not user.is_instructor
    assert user.password_hash.startswith("$2b$") and "longenough1" not in user.password_hash
    page = web.get("/courses")
    assert page.status_code == 200 and "My courses" in text(page)


def test_sign_up_with_a_taken_email_creates_no_second_account(web, db):
    web.post("/signup", SIGNUP)
    web.logout()
    response = web.post("/signup", {**SIGNUP, "email": "new.student@example.edu"})
    assert response.status_code == 422 and MSG_EMAIL_TAKEN in text(response)
    assert len(users(db)) == 1


def test_sign_up_field_errors_keep_other_inputs_but_never_the_password(web, db):
    response = web.post("/signup", {**SIGNUP, "display_name": "x" * 51})
    assert response.status_code == 422
    assert 'id="display_name-error"' in text(response)
    assert 'aria-describedby="display_name-error"' in text(response)
    assert 'value="New.Student@Example.EDU"' in text(response)
    assert "longenough1" not in text(response)
    empty = web.post("/signup", {**SIGNUP, "email": ""})
    assert empty.status_code == 422 and 'id="email-error"' in text(empty)
    assert users(db) == []


def test_sign_up_never_grants_the_instructor_flag(web, db):
    web.post("/signup", {**SIGNUP, "is_instructor": "true"})
    assert not users(db)[0].is_instructor


def test_signed_in_users_skip_the_sign_up_and_login_pages(web, db):
    web.login(make_user(db))
    assert web.get("/signup").headers["location"] == "/courses"
    assert web.get("/login").headers["location"] == "/courses"


# --- US-1.2 Log in and out ------------------------------------------------------------------


def test_login_lists_every_course_with_my_role(web, db):
    user = make_user(db)
    other = make_user(db, instructor=True)
    mine = make_course(db, user, name="Taught By Me")
    joined = make_course(db, other, name="Joined Course")
    add_member(db, user, joined, CourseRole.student)
    make_course(db, other, name="Not Mine")
    response = web.login(user)
    assert response.headers["location"] == "/courses"
    assert "margins_session=" in response.headers["set-cookie"]
    page = text(web.get("/courses"))
    assert mine.name in page and joined.name in page and "Not Mine" not in page
    assert "Course instructor" in page and "Student" in page


def test_wrong_password_and_unknown_email_get_one_generic_message(web, db):
    user = make_user(db)
    wrong = web.post("/login", {"email": user.email, "password": "wrong-password"})
    unknown = web.post("/login", {"email": "nobody@example.edu", "password": TEST_PASSWORD})
    for response in (wrong, unknown):
        assert response.status_code == 422 and MSG_LOGIN_FAILED in text(response)
        assert "wrong-password" not in text(response) and TEST_PASSWORD not in text(response)
    assert f'value="{user.email}"' in text(wrong)


def test_logout_ends_the_session(web, db):
    user = make_user(db)
    course = make_course(db, user)
    web.login(user)
    response = web.post("/logout")
    assert (response.status_code, response.headers["location"]) == (303, "/login")
    page = web.get(f"/courses/{course.id}")
    assert page.status_code == 303 and page.headers["location"].startswith("/login")


def test_signed_out_course_url_redirects_to_login_with_next(web, db):
    course = make_course(db, make_user(db))
    response = web.get(f"/courses/{course.id}?tab=outline")
    assert response.status_code == 303
    assert response.headers["location"] == f"/login?next=/courses/{course.id}%3Ftab%3Doutline"


def test_login_follows_a_safe_next_and_ignores_an_unsafe_one(web, db):
    user = make_user(db)
    course = make_course(db, user)
    ok = web.post("/login", {"email": user.email, "password": TEST_PASSWORD,
                             "next": f"/courses/{course.id}"})
    assert ok.headers["location"] == f"/courses/{course.id}"
    web.logout()
    for unsafe in ("//evil.example", "https://evil.example/", "/\t/evil.example"):
        bad = web.post("/login", {"email": user.email, "password": TEST_PASSWORD, "next": unsafe})
        assert bad.headers["location"] == "/courses"
        web.logout()


def test_login_page_keeps_a_safe_next_in_the_form(web):
    page = web.get("/login?next=/courses/3")
    assert 'name="next" value="/courses/3"' in text(page)
    unsafe = text(web.get("/login?next=//evil.example"))
    assert "evil.example" not in unsafe and 'name="next" value="/courses"' in unsafe


# --- US-1.3 Seeded instructor account -------------------------------------------------------


def test_instructor_sees_create_course_and_requested_courses(web, db):
    web.login(make_user(db, instructor=True))
    page = text(web.get("/courses"))
    assert 'data-testid="nav-create-course-link"' in page
    assert 'data-testid="nav-requested-courses-link"' in page
    assert web.get("/courses/new").status_code == 200
    assert web.get("/course-requests").status_code == 200


def test_student_sees_neither_and_gets_403(web, db):
    web.login(make_user(db))
    page = text(web.get("/courses"))
    assert "nav-create-course-link" not in page and "nav-requested-courses-link" not in page
    assert web.get("/courses/new").status_code == 403
    assert web.get("/course-requests").status_code == 403
    assert web.post("/courses/new", {"name": "X"}).status_code == 403
