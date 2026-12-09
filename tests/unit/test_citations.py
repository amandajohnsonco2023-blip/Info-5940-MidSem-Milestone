"""Citation markers and the validator (business-rules 13.2 marker round-trip, 13.4; BR-U4-4).

The validator guards grounding, so its properties run 500 examples under the `ci` profile
(U4-TEST-4)."""

import os

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.agent.citations import (
    MARKER_GROUP,
    BlockKind,
    CitationValidator,
    format_marker,
    parse_blocks,
    parse_marker,
    strip_markers,
)
from app.agent.errors import UngroundedOutput
from tests.strategies import CitationCase, ConflictLine, TextBlock, citation_cases

GROUNDING = settings(max_examples=500) if os.getenv("HYPOTHESIS_PROFILE") == "ci" else settings()
validator = CitationValidator()


def run(case: CitationCase, include_invalid: bool = True):
    return run_text(case, case.render(include_invalid))


def run_text(case: CitationCase, text: str):
    try:
        return validator.validate(text, case.retrieved, case.allowed)
    except UngroundedOutput as error:
        return error


def oracle(case: CitationCase):
    """A simple model of BR-U4-4.3 to 4.6 for level-2-only guides."""
    placed: set[int] = set()
    kept, dropped, uncited, grounded = [], 0, 0, False
    for title, blocks in case.sections:
        texts, disagreements = [], []
        for block in blocks:
            if isinstance(block, ConflictLine):
                for i in block.ids:
                    if i in case.allowed and i not in placed:
                        placed.add(i)
                        disagreements.append(i)
            else:
                texts.append([p for g in block.groups for p in g if p in case.retrieved])
        cited = any(texts)
        if cited or disagreements:
            kept.append(title)
            uncited += sum(1 for t in texts if not t)
            grounded = grounded or cited
        elif texts:
            dropped += 1
    return kept, dropped, uncited, grounded


# --- Markers ----------------------------------------------------------------------------------

@given(st.sampled_from(["P", "C"]), st.integers(1, 10**9))
def test_marker_round_trip(kind, number):
    """Round-trip: parse_marker(format_marker(k, n), k) == n."""
    assert parse_marker(format_marker(kind, number), kind) == number


@pytest.mark.parametrize("value, expected", [("P12", 12), ("12", 12), (12, 12), (" P7 ", 7)])
def test_parse_marker_forms(value, expected):
    assert parse_marker(value, "P") == expected


@pytest.mark.parametrize("value", ["C12", "P0", 0, -3, "P", "x12", True])
def test_parse_marker_rejects(value):
    with pytest.raises(ValueError):
        parse_marker(value, "P")


def test_strip_markers_forms():
    text, found = strip_markers("A fact [P12]. Two [P1, P2] and [P3][C4].")
    assert text == "A fact. Two and."
    assert found == [("P", 12), ("P", 1), ("P", 2), ("P", 3), ("C", 4)]
    nested, found = strip_markers("x [[P1]P2]")
    assert nested == "x" and found == [("P", 1), ("P", 2)]


# --- Validator properties ---------------------------------------------------------------------

@GROUNDING
@given(citation_cases())
def test_only_retrieved_ids_survive(case):
    """Invariant: every citation refers to a retrieved passage and that passage's source."""
    result = run(case)
    if isinstance(result, UngroundedOutput):
        return
    for section in result.sections:
        for citation in section.citations:
            for passage_id in citation.passage_ids:
                assert case.retrieved[passage_id] == citation.source_id


@GROUNDING
@given(citation_cases())
def test_no_marker_text_remains(case):
    """Invariant: no [P..] or [C..] text in any stored block."""
    result = run(case)
    if isinstance(result, UngroundedOutput):
        return
    for section in result.sections:
        for block in section.blocks:
            assert MARKER_GROUP.search(block.text) is None


@GROUNDING
@given(citation_cases())
def test_invalid_markers_change_nothing(case):
    """Invariant: removing invalid markers before validating gives the same output."""
    with_invalid, without = run(case, True), run(case, False)
    if isinstance(with_invalid, UngroundedOutput):
        assert isinstance(without, UngroundedOutput)
        assert with_invalid.dropped_sections == without.dropped_sections
    else:
        assert with_invalid == without


@GROUNDING
@given(citation_cases())
def test_kept_sections_match_oracle(case):
    """Oracle: kept sections, dropped and uncited counts and grounding match BR-U4-4.4 to 4.6."""
    kept, dropped, uncited, grounded = oracle(case)
    result = run(case)
    if not grounded:
        assert isinstance(result, UngroundedOutput)
        assert result.dropped_sections == dropped
        return
    assert [s.heading_path[-1] for s in result.sections] == kept
    assert result.dropped_sections == dropped
    assert result.uncited_items == uncited
    flagged = sum(b.no_source for s in result.sections for b in s.blocks)
    assert flagged == uncited


@GROUNDING
@given(citation_cases())
def test_numbers_are_contiguous_in_first_appearance_order(case):
    """Invariant: per section, numbers are 1..n, one per source, in order of first appearance."""
    result = run(case)
    if isinstance(result, UngroundedOutput):
        return
    for section in result.sections:
        numbers = [c.number for c in section.citations]
        assert numbers == list(range(1, len(numbers) + 1))
        assert len({c.source_id for c in section.citations}) == len(numbers)
        seen: list[int] = []
        for block in section.blocks:
            for number in block.cites:
                if number not in seen:
                    seen.append(number)
        assert seen == numbers


@GROUNDING
@given(citation_cases(), st.data())
def test_adding_a_valid_marker_never_drops_a_section(case, data):
    """Invariant: adding a valid citation to any block keeps every kept section."""
    targets = [(i, j) for i, (_, blocks) in enumerate(case.sections)
               for j, b in enumerate(blocks) if isinstance(b, TextBlock)]
    if not targets:
        return
    i, j = data.draw(st.sampled_from(targets))
    title, blocks = case.sections[i]
    block = blocks[j]
    grown = TextBlock(block.item, block.words, block.groups + ((1,),))
    sections = list(case.sections)
    sections[i] = (title, blocks[:j] + (grown,) + blocks[j + 1:])
    bigger = CitationCase(tuple(sections), case.retrieved, case.allowed)
    before, after = run(case), run(bigger)
    assert not isinstance(after, UngroundedOutput)
    if not isinstance(before, UngroundedOutput):
        kept_before = {s.heading_path for s in before.sections}
        assert kept_before <= {s.heading_path for s in after.sections}


@GROUNDING
@given(citation_cases())
def test_each_conflict_placed_at_most_once(case):
    """Invariant: each allowed conflict appears at most once; only allowed ones appear."""
    result = run(case)
    if isinstance(result, UngroundedOutput):
        return
    ids = [b.conflict_id for s in result.sections for b in s.blocks
           if b.kind is BlockKind.disagreement]
    assert len(ids) == len(set(ids))
    assert set(ids) == result.placed_conflicts <= set(case.allowed)


# --- Examples ---------------------------------------------------------------------------------

RETRIEVED = {1: 10, 2: 10, 3: 20}


def test_two_passages_of_one_source_share_a_number():
    text = "## Trees\n\nA tree has no cycles [P1]. Leaves have no children [P2][P3].\n"
    result = validator.validate(text, RETRIEVED)
    (section,) = result.sections
    assert [(c.number, c.source_id, c.passage_ids) for c in section.citations] == [
        (1, 10, (1, 2)), (2, 20, (3,))]
    assert section.blocks[1].cites == (1, 2)
    assert section.blocks[1].text == "A tree has no cycles. Leaves have no children."


def test_uncited_lines_are_flagged_and_sections_dropped():
    text = ("## Kept\n\n- cited [P1]\n- not cited\n\n## Dropped\n\nNothing here.\n\n"
            "## Only a disagreement\n\n[C7]\n")
    result = validator.validate(text, RETRIEVED, allowed_conflicts=[7])
    assert [s.heading_path for s in result.sections] == [("Kept",), ("Only a disagreement",)]
    assert result.dropped_sections == 1
    assert result.uncited_items == 1
    items = result.sections[0].blocks[1:]
    assert [(b.text, b.no_source) for b in items] == [("cited", False), ("not cited", True)]
    assert result.sections[1].blocks[1].conflict_id == 7
    assert result.placed_conflicts == {7}


def test_all_markers_invalid_is_ungrounded():
    with pytest.raises(UngroundedOutput) as error:
        validator.validate("## A\n\nText [P99].\n\n## B\n\nMore [P98].\n", RETRIEVED)
    assert error.value.dropped_sections == 2


def test_a_disagreement_alone_does_not_ground_a_guide():
    with pytest.raises(UngroundedOutput):
        validator.validate("## A\n\n[C1]\n", RETRIEVED, allowed_conflicts=[1])


def test_nested_headings_keep_their_parent():
    text = ("## Lecture 3: Trees\n\n### Pruning\n\nCut branches [P1].\n\n"
            "### Unused\n\nNo source here.\n")
    result = validator.validate(text, RETRIEVED, lecture_numbers={3: 33})
    paths = [s.heading_path for s in result.sections]
    assert paths == [("Lecture 3: Trees",), ("Lecture 3: Trees", "Pruning")]
    assert result.sections[0].blocks[0].kind is BlockKind.heading
    assert all(s.lecture_id == 33 for s in result.sections)
    assert result.dropped_sections == 1


def test_citation_on_its_own_line_joins_the_line_above():
    result = validator.validate("## A\n\nA fact.\n\n[P1]\n", RETRIEVED)
    blocks = result.sections[0].blocks
    assert [(b.text, b.cites) for b in blocks[1:]] == [("A fact.", (1,))]


def test_conflict_marker_inside_text_is_removed_and_unknown_conflicts_dropped():
    text = "## A\n\nText [C1] here [P1].\n\n[C9]\n\n[C1]\n\n[C1]\n"
    result = validator.validate(text, RETRIEVED, allowed_conflicts=[1])
    blocks = result.sections[0].blocks
    assert blocks[1].text == "Text here."
    assert [b.conflict_id for b in blocks if b.kind is BlockKind.disagreement] == [1]


@GROUNDING
@given(citation_cases())
def test_a_blank_line_before_a_disagreement_marker_changes_nothing(case):
    """Invariant (live CP4 finding): a disagreement line written directly under a line of text
    is placed exactly as when a blank line separates them."""
    apart = run_text(case, case.render())
    glued = run_text(case, case.render(glue_conflicts=True))
    if isinstance(apart, UngroundedOutput):
        assert isinstance(glued, UngroundedOutput)
    else:
        assert glued == apart


@pytest.mark.parametrize("line", [
    "[C1]", "- [C1]", "C1", "- C1", "**C1**", "- **[C1]**", "`C1`", "\\[C1\\]", "[ C1 ]",
    "[C1][P2]",
])
def test_disagreement_marker_forms_under_a_line_are_placed(line):
    """Live CP4 findings: the model wrote the marker directly under a bullet, and once as a
    bare "- C1"; both were shown as text or lost instead of placing the disagreement."""
    text = f"## A\n\n- One. [P1]\n{line}\n- Two. [P1]\n"
    result = validator.validate(text, RETRIEVED, allowed_conflicts=[1])
    blocks = result.sections[0].blocks[1:]
    assert [(b.kind, b.text, b.conflict_id) for b in blocks] == [
        (BlockKind.list_item, "One.", None), (BlockKind.disagreement, "", 1),
        (BlockKind.list_item, "Two.", None)]
    assert result.placed_conflicts == {1} and result.uncited_items == 0


def test_bare_ids_of_unknown_conflicts_and_ids_in_sentences_stay_text():
    text = "## A\n\n- One. [P1]\n- C9\n- C1 is still open. [P1]\n"
    result = validator.validate(text, RETRIEVED, allowed_conflicts=[1])
    assert [b.text for b in result.sections[0].blocks[1:]] == [
        "One.", "C9", "C1 is still open."]
    assert result.placed_conflicts == frozenset()


def test_escaped_passage_markers_are_read_as_citations():
    result = validator.validate("## A\n\nA fact \\[P1\\].\n", RETRIEVED)
    assert [(b.text, b.cites) for b in result.sections[0].blocks[1:]] == [("A fact.", (1,))]


def test_code_blocks_keep_their_layout():
    text = "## A\n\n```python\nx  =  1 [P1]\n```\n"
    block = validator.validate(text, RETRIEVED).sections[0].blocks[1]
    assert block.text == "```python\nx  =  1 \n```"
    assert block.cites == (1,)


def test_nested_list_items_are_blocks():
    blocks = parse_blocks("- outer\n  - inner\n1. first\n")
    assert [(b.kind, b.text, b.depth, b.ordered) for b in blocks] == [
        (BlockKind.list_item, "outer", 0, False), (BlockKind.list_item, "inner", 1, False),
        (BlockKind.list_item, "first", 0, True)]


def test_raw_html_stays_text():
    result = validator.validate("## A\n\n<script>alert(1)</script> fact [P1]\n", RETRIEVED)
    assert result.sections[0].blocks[1].text == "<script>alert(1)</script> fact"
