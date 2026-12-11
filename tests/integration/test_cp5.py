"""CP5 Chat and Coverage through the real app (BR-U5-16; U5-TEST-3; plan Step 19).

Offline: FakeModelClient for embeddings and chat turns, inline jobs, no network.
"""

import re

import pytest
from sqlmodel import select

from app.chat.models import ChatThread
from app.chat.outcome import NOT_COVERED
from app.courses.models import Course
from app.ingestion.models import Passage
from app.sources.models import Source
from tests.helpers import make_user
from tests.u4_helpers import call, text, tools
from tests.web.conftest import HTMX, start
from tests.web.conftest import text as page_text

COURSE = {"name": "Applied ML", "code": "info 5940", "season": "Fall", "year": "2026",
          "website_url": ""}
NOTE = b"# Gradient descent\n\nGradient descent moves the weights against the gradient.\n"


@pytest.fixture
def web(tmp_path, clock):
    yield from start(tmp_path, clock)


@pytest.fixture
def db(web):
    session = web.db()
    yield session
    session.close()


def test_cp5_chat_and_coverage(web, db):
    # An instructor makes a course; a student signs up and joins with the student code.
    instructor = make_user(db, instructor=True, name="Prof Rivera")
    web.login(instructor)
    assert web.post("/courses/new", COURSE).status_code == 303
    db.expire_all()
    course = db.exec(select(Course)).one()
    web.logout()
    signup = {"email": "nia@example.edu", "display_name": "Nia", "password": "longenough1"}
    assert web.post("/signup", signup).status_code == 303
    assert web.post("/join", {"code": course.student_join_code}).status_code == 303

    # She uploads a .md note; indexing runs inline.
    response = web.client.post(f"/courses/{course.id}/sources/new",
                               data={"title": "GD notes", "name_display": "named"},
                               files={"file": ("gd.md", NOTE)}, follow_redirects=False)
    assert response.status_code == 303, page_text(response)
    note_id = int(re.search(r"/sources/(\d+)/", response.headers["location"]).group(1))
    db.expire_all()
    assert db.get(Source, note_id).indexing_status.value == "indexed"
    passage = db.exec(select(Passage).where(Passage.source_id == note_id)).first()

    # A cited answer whose citation links to the note page.
    web.model.queue_turn(tools(call("retrieve_passages", query="gradient descent", top_k=8)))
    web.model.queue_turn(text(f"Gradient descent moves weights against the gradient. "
                              f"[P{passage.id}]"))
    chat = f"/courses/{course.id}/chat"
    answer = web.post(f"{chat}/ask", {"question": "What does gradient descent do?",
                                      "thread_id": ""}, headers=HTMX)
    assert answer.status_code == 200, answer.text
    body = page_text(answer)
    assert "[1]" in body and f'href="/courses/{course.id}/sources/{note_id}"' in body
    assert web.get(f"/courses/{course.id}/sources/{note_id}").status_code == 200

    # A question the retrieval can't support gets the not-covered answer.
    db.expire_all()
    thread = db.exec(select(ChatThread)).one()
    web.model.queue_turn(tools(call("retrieve_passages", query="capital of France", top_k=8)))
    web.model.queue_turn(text("Paris is the capital of France."))
    uncovered = web.post(f"{chat}/ask", {"question": "What is the capital of France?",
                                         "thread_id": str(thread.id)}, headers=HTMX)
    assert NOT_COVERED in page_text(uncovered)

    # A second student gets 404 on the first student's thread.
    jordan = make_user(db, name="Jordan Lee")
    web.login(jordan)
    assert web.post("/join", {"code": course.student_join_code}).status_code == 303
    assert web.get(f"{chat}/threads/{thread.id}").status_code == 404
    assert web.get(f"/courses/{course.id}/coverage").status_code == 403

    # The instructor opens Coverage.
    web.login(instructor)
    coverage = web.get(f"/courses/{course.id}/coverage")
    assert coverage.status_code == 200 and "Coverage" in page_text(coverage)
