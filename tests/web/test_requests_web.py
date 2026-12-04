"""US-2.5 and US-2.6 through the web layer."""

from sqlmodel import select

from app.courses.enums import CourseRequestStatus
from app.courses.models import Course, CourseRequest
from app.courses.requests import MSG_ALREADY_HANDLED, MSG_DISMISSED, MSG_REQUEST_SENT
from tests.helpers import make_user
from tests.web.conftest import HTMX, text

REQUEST = {"course_name": "Algorithms", "website_url": "https://example.edu/cs4820",
           "instructor_email": "Prof@Example.edu"}
COURSE = {"name": "Algorithms", "code": "CS 4820", "season": "Fall", "year": "2026",
          "website_url": "https://example.edu/cs4820"}


def requests(db):
    db.expire_all()
    return db.exec(select(CourseRequest)).all()


def submit(web, db):
    student = make_user(db)
    web.login(student)
    response = web.post("/course-requests/new", REQUEST)
    assert response.headers["location"] == "/courses"
    [request] = requests(db)
    return student, request


def test_student_submits_a_request_and_sees_its_status(web, db):
    student, request = submit(web, db)
    page = text(web.get("/courses"))
    assert MSG_REQUEST_SENT in page
    assert 'data-testid="my-request-row"' in page and "Algorithms" in page and "Open" in page
    assert request.instructor_email == "prof@example.edu"
    instructor = make_user(db, instructor=True)
    web.login(instructor)
    listed = text(web.get("/course-requests"))
    for value in ("Algorithms", REQUEST["website_url"], "prof@example.edu", "Tue, Sep 1"):
        assert value in listed


def test_request_field_errors(web, db):
    web.login(make_user(db))
    response = web.post("/course-requests/new", {"course_name": "", "website_url": "http://10.0.0.1",
                                                 "instructor_email": "not-an-email"})
    assert response.status_code == 422
    for field in ("course_name", "website_url", "instructor_email"):
        assert f'id="{field}-error"' in text(response)
    assert requests(db) == []


def test_create_from_a_request_prefills_and_marks_it_created(web, db):
    _, request = submit(web, db)
    web.login(make_user(db, instructor=True))
    form = text(web.get(f"/courses/new?request_id={request.id}"))
    assert 'value="Algorithms"' in form and f'value="{REQUEST["website_url"]}"' in form
    assert f'name="request_id" value="{request.id}"' in form
    response = web.post("/courses/new", {**COURSE, "request_id": str(request.id)})
    assert response.status_code == 303
    assert requests(db)[0].status is CourseRequestStatus.created
    assert len(db.exec(select(Course)).all()) == 1
    assert "Algorithms" not in text(web.get("/course-requests"))
    handled = web.get(f"/courses/new?request_id={request.id}")
    assert handled.headers["location"] == "/course-requests"
    assert MSG_ALREADY_HANDLED in text(web.get("/course-requests"))


def test_dismiss_removes_it_from_the_open_list(web, db):
    _, request = submit(web, db)
    web.login(make_user(db, instructor=True))
    response = web.post(f"/course-requests/{request.id}/dismiss", headers=HTMX)
    assert response.status_code == 200 and MSG_DISMISSED in text(response)
    assert 'data-testid="request-row-done"' in text(response)
    assert requests(db)[0].status is CourseRequestStatus.dismissed
    assert 'data-testid="requests-empty"' in text(web.get("/course-requests"))
    again = web.post(f"/course-requests/{request.id}/dismiss", headers=HTMX)
    assert again.status_code == 422 and MSG_ALREADY_HANDLED in text(again)


def test_dismiss_without_javascript(web, db):
    _, request = submit(web, db)
    web.login(make_user(db, instructor=True))
    response = web.post(f"/course-requests/{request.id}/dismiss")
    assert response.headers["location"] == "/course-requests"
    assert MSG_DISMISSED in text(web.get("/course-requests"))


def test_students_cannot_act_on_requests(web, db):
    _, request = submit(web, db)
    assert web.post(f"/course-requests/{request.id}/dismiss").status_code == 403
    assert web.get(f"/courses/new?request_id={request.id}").status_code == 403
    assert requests(db)[0].status is CourseRequestStatus.open
