"""Chat through the web layer (U5 frontend-components.md section 1; US-10.1 to US-10.3;
U5-SEC-2, U5-SEC-7; plan Step 18)."""

import pytest
from sqlmodel import select

from app.accounts.models import User
from app.chat.models import ChatMessage, ChatThread
from app.chat.outcome import NOT_COVERED
from app.chat.service import CHAT_RETRY
from app.chat.titles import QUESTION_EMPTY, QUESTION_TOO_LONG
from app.llm.types import ModelUnavailableError
from tests.u3_helpers import add_source, first_passage
from tests.u4_helpers import call, pids, seed_course, text, tools
from tests.web.conftest import HTMX
from tests.web.conftest import text as page_text


@pytest.fixture
def seed(web, db):
    return seed_course(db, web.clock, dim=web.model.dimension)


def login(web, db, user):
    web.login(db.get(User, user.id))


def base(seed) -> str:
    return f"/courses/{seed.world.course.id}/chat"


def script(web, answer: str) -> None:
    web.model.queue_turn(tools(call("retrieve_passages", query="balanced tree height", top_k=8)))
    web.model.queue_turn(text(answer))


def ask(web, seed, question="How tall is a balanced tree?", thread_id=""):
    return web.post(f"{base(seed)}/ask", {"question": question, "thread_id": thread_id},
                    headers=HTMX)


def cited(db, seed) -> str:
    p = pids(db, seed)
    return f"A balanced tree has height log n. [P{p['material']}][P{p['a']}]"


def test_nav_link_and_empty_chat(web, db, seed):
    login(web, db, seed.world.student)
    course = page_text(web.get(f"/courses/{seed.world.course.id}"))
    assert 'data-testid="course-nav-chat-link"' in course
    page = page_text(web.get(base(seed)))
    assert "Answers come only from your class's notes" in page
    assert "No conversations yet." in page


def test_ask_returns_a_cited_answer_and_the_thread_list(web, db, seed):
    """US-10.1: numbered markers, a source list with links and trust badges."""
    login(web, db, seed.world.student)
    script(web, cited(db, seed))
    response = ask(web, seed)
    assert response.status_code == 200, response.text
    body = page_text(response)
    assert "A balanced tree has height log n." in body
    assert 'data-testid="chat-cite-link"' in body and "[1]" in body and "[2]" in body
    assert f"/courses/{seed.world.course.id}/sources/{seed.material}" in body
    assert f"/courses/{seed.world.course.id}/sources/{seed.a}" in body
    assert "Instructor-endorsed" in body  # trust badge on note a
    assert 'id="chat-thread-list"' in body and 'hx-swap-oob="true"' in body
    db.expire_all()
    thread = db.exec(select(ChatThread)).one()
    assert f'value="{thread.id}"' in body and "How tall is a balanced tree?" in body
    page = page_text(web.get(f"{base(seed)}/threads/{thread.id}"))
    assert "A balanced tree has height log n." in page and 'aria-current="page"' in page


def test_follow_up_goes_into_the_same_thread(web, db, seed):
    login(web, db, seed.world.student)
    script(web, cited(db, seed))
    ask(web, seed)
    thread = db.exec(select(ChatThread)).one()
    script(web, cited(db, seed))
    assert ask(web, seed, "And the worst case?", str(thread.id)).status_code == 200
    db.expire_all()
    assert len(db.exec(select(ChatThread)).all()) == 1
    assert len(db.exec(select(ChatMessage)).all()) == 4
    assert page_text(web.get(base(seed))).count('data-testid="chat-exchange"') == 2


def test_not_covered(web, db, seed):
    """US-10.2: no valid citation gives the fixed message and no sources."""
    login(web, db, seed.world.student)
    script(web, "Paris is the capital of France.")
    body = page_text(ask(web, seed, "What is the capital of France?"))
    assert NOT_COVERED in body and 'data-testid="chat-source"' not in body


def test_partly_covered_shows_the_uncovered_line(web, db, seed):
    login(web, db, seed.world.student)
    script(web, cited(db, seed) + "\n\nNot covered by the course materials: worst-case height.")
    body = page_text(ask(web, seed, "Height, and worst case?"))
    assert 'data-testid="chat-uncovered"' in body and "worst-case height." in body


@pytest.mark.parametrize(("question", "message"), [("   ", QUESTION_EMPTY),
                                                    ("x" * 1001, QUESTION_TOO_LONG)])
def test_validation_swaps_only_the_error_area(web, db, seed, question, message):
    login(web, db, seed.world.student)
    response = ask(web, seed, question)
    assert response.status_code == 422 and response.headers["HX-Reswap"] == "none"
    body = page_text(response)
    assert message in body and 'id="chat-error"' in body and "chat-question-input" not in body
    assert web.model.calls == []


def test_ai_failure_offers_retry_and_saves_nothing(web, db, seed):
    login(web, db, seed.world.student)
    web.model.queue_turn(ModelUnavailableError())
    response = ask(web, seed)
    assert response.status_code == 503 and response.headers["HX-Reswap"] == "none"
    body = page_text(response)
    assert CHAT_RETRY in body and 'data-testid="chat-retry-button"' in body
    assert db.exec(select(ChatThread)).all() == []


def test_other_users_threads_are_not_found(web, db, seed):
    """US-10.3: another student's and the instructor's view of a thread are 404."""
    login(web, db, seed.world.student)
    script(web, cited(db, seed))
    ask(web, seed)
    thread = db.exec(select(ChatThread)).one()
    for other in (seed.world.other, seed.world.instructor):
        login(web, db, other)
        assert web.get(f"{base(seed)}/threads/{thread.id}").status_code == 404
        assert ask(web, seed, "More?", str(thread.id)).status_code == 404
        page = page_text(web.get(base(seed)))
        assert "How tall is a balanced tree?" not in page


def test_non_members_are_refused(web, db, seed):
    from tests.helpers import make_user
    outsider = make_user(db)
    login(web, db, outsider)
    assert web.get(base(seed)).status_code in (403, 404)
    assert ask(web, seed).status_code in (403, 404)


def test_script_in_notes_and_model_text_is_escaped(web, db, seed):
    """U5-SEC-7."""
    login(web, db, seed.world.student)
    note = add_source(db, seed.world.course.id, "Heaps are trees.",
                      title="<script>alert(1)</script>", uploader_id=seed.world.other.id,
                      dim=web.model.dimension)
    p = first_passage(db, note.id).id
    script(web, f"Heaps <script>alert(2)</script> are trees. [P{p}]")
    response = ask(web, seed)
    assert "<script>" not in response.text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in response.text
