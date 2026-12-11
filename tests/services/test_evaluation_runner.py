"""Evaluation runner and CLIs, offline (BR-U5-14.6, BR-U5-15; U5-SEC-8; plan Step 20).

A tiny 3-note manifest and FakeModelClient; the live evaluation is never part of pytest.
"""

from pathlib import Path

import pytest

import app.evaluation.runner as runner_module
from app.evaluation.cli import GeminiSettings, evaluate_main, generate_main
from app.evaluation.runner import EVAL_NO_KEY, check_planted_set, run_evaluation
from app.llm.fake import FakeModelClient
from app.llm.types import ModelTurn, ModelUnavailableError
from tests.u4_helpers import call, text, tools

MANIFEST = """
thin_threshold = 2

[course]
title = "Tiny ML"
code = "INFO 1000"
term = "Fall 2026"
lectures = [
  { number = 1, title = "Gradient descent", date = 2026-09-01 },
  { number = 2, title = "Overfitting", date = 2026-09-03 },
  { number = 3, title = "Trees", date = 2026-09-05 },
]
exams = [{ name = "Prelim", first_lecture = 1, last_lecture = 3 }]

[[sources]]
file = "notes/a.md"
uploader = "ana"
lectures = [1]
persona = "terse bullets"
facts = [{ statement = "learning rate", must_contain = "learning rate 0.01" }]

[[sources]]
file = "notes/b.md"
uploader = "ben"
anonymous = true
lectures = [1]
persona = "full paragraphs"
facts = [{ statement = "learning rate", must_contain = "learning rate 0.1" }]

[[sources]]
file = "notes/c.md"
kind = "professor_material"
uploader = "prof"
lectures = [2]
persona = "handout"
facts = [{ statement = "regularize", must_contain = "use regularization" }]

[[sources]]
file = "notes/d.md"
uploader = "ana"
lectures = [2]
persona = "questions to self"

[planted]
missing_lectures = [3]
thin_lectures = [2]

[[planted.conflicts]]
id = "C1"
lecture = 1
topic = "Learning rate"
source_a = "notes/a.md"
value_a = "0.01"
source_b = "notes/b.md"
value_b = "0.1"

[[chat_probes]]
question = "What learning rate should we use?"
expect = "covered"

[[chat_probes]]
question = "Who won the 1998 World Cup?"
expect = "not_covered"
"""

NOTES = {"notes/a.md": "# GD\n\n- learning rate 0.01\n",
         "notes/b.md": "Gradient descent uses a learning rate 0.1 in class.\n",
         "notes/c.md": "Handout: always use regularization.\n",
         "notes/d.md": "Why does the model overfit? Too many features.\n"}


@pytest.fixture
def planted(tmp_path) -> Path:
    folder = tmp_path / "planted_set"
    (folder / "notes").mkdir(parents=True)
    (folder / "manifest.toml").write_text(MANIFEST, encoding="utf-8")
    for name, body in NOTES.items():
        (folder / name).write_text(body, encoding="utf-8")
    return folder / "manifest.toml"


def lines() -> tuple[list[str], callable]:
    out: list[str] = []
    return out, out.append


def test_check_planted_set_rejects_missing_files_and_facts(planted):
    check_planted_set(planted)
    (planted.parent / "notes/b.md").write_text("no value here\n", encoding="utf-8")
    with pytest.raises(runner_module.ManifestError,
                       match="missing planted fact 'learning rate 0.1'"):
        check_planted_set(planted)
    (planted.parent / "notes/b.md").unlink()
    with pytest.raises(runner_module.ManifestError, match="missing planted file: notes/b.md"):
        check_planted_set(planted)


def test_run_writes_a_report_and_never_opens_the_app_database(planted, tmp_path, monkeypatch):
    urls: list[str] = []
    real = runner_module.make_engine
    monkeypatch.setattr(runner_module, "make_engine", lambda url: urls.append(url) or real(url))
    model = FakeModelClient(8)
    # Analysis and the guide fail at their first model call, which the run records and
    # survives. Chat probe 1: one search, then an answer citing nothing valid -> not covered;
    # probe 2: no turns left -> "unavailable".
    model.queue_turn(ModelUnavailableError())
    model.queue_turn(ModelUnavailableError())
    model.queue_turn(tools(call("retrieve_passages", query="learning rate", top_k=8)))
    model.queue_turn(text("Use 0.01."))
    out, printer = lines()
    reports = tmp_path / "reports"
    waits: list[float] = []
    result, report = run_evaluation(planted, model=model, chat_model=model, model_id="fake",
                                    reports_dir=reports, out=printer, scratch_dir=tmp_path,
                                    sleep=waits.append)
    assert report.parent == reports and report.name.startswith("evaluation-")
    assert len(urls) == 1 and "margins.db" not in urls[0] and str(tmp_path) in urls[0]
    body = report.read_text(encoding="utf-8")
    assert "| C1 | conflict | missed |" in body and "## Chat probes" in body
    assert "Model: `fake`" in body
    assert [p[2] for p in result.probes] == ["not_covered", "unavailable"]
    assert result.conflicts_total == 1 and result.conflicts_found == 0
    assert any(line.startswith("Conflicts found: 0 of 1") for line in out)
    assert list(tmp_path.glob("tmp*")) == []  # the scratch folder is removed
    assert "## Problems during the run" in body and "Analyze course" in body
    # An unavailable probe is asked once more after a wait, and the report says so.
    assert waits == [30] and "unavailable (asked twice)" in body
    assert "## Stored disagreements" in body and "None were stored." in body
    assert "## Analyze course log" in body and "Analysis stopped at Lecture 1" in body
    assert "## Guide sections without a valid citation" in body


def test_evaluate_main_needs_a_key(planted):
    out, printer = lines()
    code = evaluate_main(["--manifest", str(planted)], settings=GeminiSettings(
        _env_file=None, gemini_api_key=None), out=printer)
    assert code == 1 and out == [EVAL_NO_KEY]


def test_evaluate_main_invalid_manifest_exits_1(planted, tmp_path):
    planted.write_text(MANIFEST.replace('lectures = [1]\npersona = "terse bullets"',
                                        'lectures = [9]\npersona = "terse bullets"'))
    out, printer = lines()
    fake = FakeModelClient(8)
    code = evaluate_main(["--manifest", str(planted), "--reports", str(tmp_path / "r")],
                         settings=GeminiSettings(_env_file=None), clients=(fake, fake),
                         out=printer)
    assert code == 1 and "lecture 9 is not in the course outline" in out[0]
    assert fake.calls == []


def test_evaluate_main_runs_and_exits_0(planted, tmp_path):
    out, printer = lines()
    fake = FakeModelClient(8)
    code = evaluate_main(["--manifest", str(planted), "--reports", str(tmp_path / "r")],
                         settings=GeminiSettings(_env_file=None), clients=(fake, fake),
                         out=printer, sleep=lambda seconds: None)
    assert code == 0 and list((tmp_path / "r").glob("evaluation-*.md"))


def test_generate_writes_missing_files_and_checks_facts(planted):
    (planted.parent / "notes/a.md").unlink()
    model = FakeModelClient(8)
    model.queue_turn(ModelTurn("- learning rate 0.01 is what we used"))
    out, printer = lines()
    assert generate_main(["--manifest", str(planted)], client=model, out=printer) == 0
    assert out[0] == "wrote notes/a.md" and "every planted fact is present" in out[-1]
    prompt = model.calls[0][1]["messages"][0].text
    assert "planted" not in prompt.lower() and "terse bullets" in prompt


def test_generate_stops_on_a_missing_fact(planted):
    model = FakeModelClient(8)
    model.queue_turn(ModelTurn("nothing useful"))
    out, printer = lines()
    code = generate_main(["--manifest", str(planted), "--regenerate", "notes/a.md"],
                         client=model, out=printer)
    assert code == 1 and out[-1] == "notes/a.md: missing planted fact 'learning rate 0.01'"


def test_generate_check_needs_no_key(planted):
    out, printer = lines()
    assert generate_main(["--manifest", str(planted), "--check"], out=printer,
                         settings=GeminiSettings(_env_file=None, gemini_api_key=None)) == 0
    assert generate_main(["--manifest", str(planted)], out=printer,
                         settings=GeminiSettings(_env_file=None, gemini_api_key=None)) == 1
    assert out[-1] == EVAL_NO_KEY


def test_the_committed_manifest_is_valid():
    """The real planted set (BR-U5-14.2): 10 lectures, about 30 notes, 5 conflicts, 8 probes."""
    from app.evaluation.manifest import load_manifest
    manifest = load_manifest(Path("tests/fixtures/planted_set/manifest.toml"))
    assert len(manifest.course.lectures) == 10 and len(manifest.planted.conflicts) == 5
    assert sum(1 for s in manifest.sources if s.kind.value == "student_note") == 30
    assert sorted(p.expect for p in manifest.chat_probes).count("not_covered") == 2
    assert manifest.planted.contradiction is not None


def test_report_lists_stored_disagreements_and_uncited_sections(tmp_path):
    import datetime as dt

    from app.evaluation.manifest import load_manifest
    from app.evaluation.runner import EvaluationResult, write_report
    manifest = load_manifest(Path("tests/fixtures/planted_set/manifest.toml"))
    result = EvaluationResult("fake", dt.datetime(2026, 12, 10, 19, 43, tzinfo=dt.UTC),
                              stored=['Lecture 2: LR: "0.01" (notes/ana_l2.md)'],
                              analysis_log=["Lecture 5: reached the step limit; kept the "
                                            "disagreements found so far"],
                              uncited_sections=["Lecture 6: Support vector machines"],
                              heading_only_sections=3,
                              guide_notes=["2 sections were left out."])
    body = write_report(result, manifest, tmp_path).read_text(encoding="utf-8")
    assert '- Lecture 2: LR: "0.01" (notes/ana_l2.md)' in body
    assert "- Lecture 5: reached the step limit" in body
    assert "- Lecture 6: Support vector machines" in body
    assert "Heading-only sections (no text of their own, not counted): 3." in body
    assert "- 2 sections were left out." in body


def test_heading_only_sections_are_not_counted():
    """BR-U5-15.5 clarification: a `## Lecture N` heading with no text of its own."""
    from types import SimpleNamespace as NS

    from app.evaluation.runner import section_citations
    heading = NS(kind="heading")
    paragraph = NS(kind="paragraph")
    cite = NS(href="/courses/1/sources/2")
    removed = NS(href=None)
    sections = [NS(heading_path=["Lecture 1: Intro"], blocks=[heading], citations=[]),
                NS(heading_path=["Lecture 1: Intro", "Basics"], blocks=[heading, paragraph],
                   citations=[cite]),
                NS(heading_path=["Lecture 2: Trees"], blocks=[heading, paragraph],
                   citations=[removed])]
    flags, uncited, heading_only = section_citations(sections)
    assert flags == [True, False] and uncited == ["Lecture 2: Trees"] and heading_only == 1
