"""U5 evaluation harness rules: matching, manifest validation, planted-fact check
(P-U5-10 to P-U5-12)."""

import copy

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from app.evaluation.generation import missing_facts, note_prompt
from app.evaluation.manifest import (
    ManifestError,
    PlantedConflict,
    PlantedContradiction,
    PlantedManifest,
    PlantedSourceSpec,
    RequiredFact,
    load_manifest,
    missing_files,
    parse_manifest,
)
from app.evaluation.matching import (
    AUTHORITATIVE,
    StoredConflict,
    citation_validity,
    match_conflict,
    match_contradiction,
    match_gaps,
    match_probe,
)
from tests.strategies import note_texts_with_facts


def base_manifest() -> dict:
    return {
        "course": {"title": "Applied Machine Learning", "code": "AML 101", "term": "Fall 2026",
                   "lectures": [{"number": n, "title": f"Lecture {n}"} for n in range(1, 5)],
                   "exams": [{"name": "Midterm", "first_lecture": 1, "last_lecture": 4}]},
        "sources": [
            {"file": "notes/a.md", "uploader": "alex", "lectures": [1], "persona": "terse",
             "facts": [{"statement": "learning rate", "must_contain": "0.1"}]},
            {"file": "notes/b.md", "uploader": "bea", "lectures": [1], "persona": "wordy",
             "facts": [{"statement": "learning rate", "must_contain": "0.01"}]},
            {"file": "notes/c.md", "uploader": "cy", "lectures": [2], "persona": "bullets"},
            {"file": "notes/prof.md", "kind": "professor_material", "uploader": "prof",
             "lectures": [1, 2], "persona": "handout"},
        ],
        "planted": {
            "missing_lectures": [3, 4], "thin_lectures": [2],
            "conflicts": [{"id": "C1", "lecture": 1, "topic": "learning rate",
                           "source_a": "notes/a.md", "value_a": "0.1",
                           "source_b": "notes/b.md", "value_b": "0.01"}],
            "contradiction": {"lecture": 1, "topic": "rate", "instructor_file": "notes/prof.md",
                              "note_file": "notes/b.md"},
        },
        "chat_probes": [{"question": "What is the learning rate?", "expect": "covered"},
                        {"question": "Who won the 1998 World Cup?", "expect": "not_covered"}],
    }


# --- P-U5-11 manifest validation ------------------------------------------------------------

def test_base_manifest_is_valid():
    manifest = PlantedManifest.model_validate(base_manifest())
    assert len(manifest.sources) == 4 and manifest.planted.thin_lectures == [2]


def _break(path, value):
    data = copy.deepcopy(base_manifest())
    target = data
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    return data


BROKEN = [
    (("sources", 0, "lectures"), [9]),                              # unknown lecture
    (("sources", 0, "persona"), " "),                               # empty persona
    (("planted", "conflicts", 0, "source_b"), "notes/a.md"),        # same source twice
    (("planted", "conflicts", 0, "value_b"), "0.1"),                # same value twice
    (("planted", "conflicts", 0, "value_a"), "0.5"),                # value not a required fact
    (("planted", "missing_lectures"), [1]),                         # missing lecture has notes
    (("planted", "thin_lectures"), [3]),                            # thin lecture has no notes
    (("planted", "contradiction", "instructor_file"), "notes/c.md"),  # not instructor material
    (("sources", 1, "file"), "notes/a.md"),                         # duplicate file
    (("sources", 0, "file"), "../escape.md"),                       # outside notes/
]


@pytest.mark.parametrize("path, value", BROKEN)
def test_p_u5_11_invalid_manifests_are_rejected(path, value):
    """P-U5-11 (invariant): each kind of inconsistency is rejected."""
    with pytest.raises(ValidationError):
        PlantedManifest.model_validate(_break(list(path), value))


@given(st.integers(2, 12), st.integers(0, 3))
def test_p_u5_11_generated_valid_manifests_are_accepted(lectures, extra_notes):
    """P-U5-11: any outline size with notes on lecture 1 and one note on lecture 2 validates."""
    data = base_manifest()
    data["course"]["lectures"] = [{"number": n, "title": f"L{n}"} for n in range(1, lectures + 1)]
    data["course"]["exams"] = []
    data["planted"]["missing_lectures"] = list(range(3, lectures + 1))
    for i in range(extra_notes):
        data["sources"].append({"file": f"notes/x{i}.md", "uploader": f"u{i}", "lectures": [1],
                                "persona": "casual"})
    assert PlantedManifest.model_validate(data).course.lectures[-1].number == lectures


def test_parse_manifest_reports_toml_and_field_problems(tmp_path):
    with pytest.raises(ManifestError, match="not valid TOML"):
        parse_manifest("course = [")
    with pytest.raises(ManifestError, match="course"):
        parse_manifest('[planted]\nmissing_lectures = []\n')
    with pytest.raises(ManifestError, match="not found"):
        load_manifest(tmp_path / "nope.toml")


def test_missing_files(tmp_path):
    manifest = PlantedManifest.model_validate(base_manifest())
    (tmp_path / "notes").mkdir()
    (tmp_path / "notes" / "a.md").write_text("x")
    assert missing_files(manifest, tmp_path) == ["notes/b.md", "notes/c.md", "notes/prof.md"]


# --- P-U5-12 planted-fact check --------------------------------------------------------------

@given(note_texts_with_facts())
def test_p_u5_12_fact_check(data):
    """P-U5-12 (invariant): a fact passes exactly when its text appears."""
    text, facts, present = data
    spec = PlantedSourceSpec(file="notes/n.md", uploader="u", persona="p",
                             facts=[RequiredFact(statement="s", must_contain=f) for f in facts])
    missing = set(missing_facts(text, spec))
    for fact, there in zip(facts, present, strict=True):
        if there:
            assert fact not in missing
        elif fact.lower() not in " ".join(text.lower().split()):
            assert fact in missing


@given(note_texts_with_facts(), st.sampled_from([str.upper, str.lower, str.swapcase]))
def test_p_u5_12_case_and_spacing_do_not_matter(data, change):
    """P-U5-12 (metamorphic): changing letter case or spacing never changes the result."""
    text, facts, _ = data
    spec = PlantedSourceSpec(file="notes/n.md", uploader="u", persona="p",
                             facts=[RequiredFact(statement="s", must_contain=f) for f in facts])
    spaced = "  \n ".join(change(text).split(" "))
    assert missing_facts(spaced, spec) == missing_facts(text, spec)


def test_note_prompt_never_mentions_planting():
    manifest = PlantedManifest.model_validate(base_manifest())
    system, user = note_prompt(manifest.course, manifest.sources[0])
    assert "terse" in user and '"0.1"' in user and "Lecture 1" in user
    assert "plant" not in (system + user).lower() and "test" not in user.lower()
    _, prof = note_prompt(manifest.course, manifest.sources[3])
    assert "instructor" in prof


# --- P-U5-10 matching ------------------------------------------------------------------------

def _conflict():
    return PlantedConflict(id="C1", lecture=1, topic="t", source_a="notes/a.md", value_a="0.1",
                           source_b="notes/b.md", value_b="0.01")


files = st.sampled_from(["notes/a.md", "notes/b.md", "notes/c.md", "notes/d.md"])
stored_conflicts = st.builds(
    StoredConflict, st.one_of(st.none(), st.integers(1, 3)),
    st.lists(st.frozensets(files, max_size=3), max_size=3).map(tuple))


@given(st.lists(stored_conflicts, max_size=5))
def test_p_u5_10_conflict_matching(conflicts):
    """P-U5-10 (oracle): found exactly when one conflict on the lecture has both sources in
    different versions; adding a conflict on another lecture never changes the result."""
    planted = _conflict()
    oracle = any(
        c.lecture == 1 and any(i != j for i, v in enumerate(c.versions) if "notes/a.md" in v
                               for j, w in enumerate(c.versions) if "notes/b.md" in w)
        for c in conflicts)
    assert match_conflict(conflicts, planted) == oracle
    other = StoredConflict(2, (frozenset({"notes/a.md"}), frozenset({"notes/b.md"})))
    assert match_conflict([*conflicts, other], planted) == oracle


def test_both_sources_in_one_version_is_not_a_find():
    same = StoredConflict(1, (frozenset({"notes/a.md", "notes/b.md"}),))
    assert not match_conflict([same], _conflict())


def test_contradiction_needs_the_authoritative_label():
    planted = PlantedContradiction(lecture=1, topic="t", instructor_file="notes/prof.md",
                                   note_file="notes/b.md")
    versions = (frozenset({"notes/prof.md"}), frozenset({"notes/b.md"}))
    labelled = StoredConflict(1, versions, (frozenset({AUTHORITATIVE}), frozenset()))
    unlabelled = StoredConflict(1, versions, (frozenset(), frozenset()))
    assert match_contradiction([labelled], planted)
    assert not match_contradiction([unlabelled], planted)


def test_gap_precision_and_recall():
    exact = match_gaps({3: "missing", 4: "missing", 2: "thin"}, [3, 4], [2])
    assert (exact.precision, exact.recall, exact.exact) == (1.0, 1.0, True)
    partial = match_gaps({3: "missing", 5: "thin"}, [3, 4], [2])
    assert (partial.precision, round(partial.recall, 2), partial.exact) == (0.5, 0.33, False)
    assert match_gaps({}, [], []).exact


def test_citation_validity_and_probes():
    assert citation_validity([True, True, False, True]) == 0.75 and citation_validity([]) == 1.0
    assert match_probe("covered", "partly_covered") and match_probe("not_covered", "not_covered")
    assert not match_probe("covered", "not_covered") and not match_probe("not_covered", "cited")
