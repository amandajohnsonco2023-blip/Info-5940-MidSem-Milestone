"""Assembly and compare (business-rules 13.5; BR-U4-5.5, BR-U4-6.3, BR-U4-8.11)."""

from hypothesis import given
from hypothesis import strategies as st

from app.agent.citations import BlockKind, CitedBlock, CitedOutput, CitedSection
from app.agent.context import StopReason
from app.coverage.report import CoverageReport
from app.guides.assembly import (
    NOTE_NO_ENDORSEMENTS,
    NOTE_STOPPED,
    NOTE_UNCITED,
    assemble,
    guide_notes,
    note_dropped,
)
from app.guides.compare import compare_documents, section_key
from app.guides.document import (
    OTHER_DISAGREEMENTS,
    DisagreementSnapshot,
    GuideDocument,
    StoredBlock,
    StoredSection,
    VersionSnapshot,
)

COVERAGE = CoverageReport(available=False, thin_threshold=2)


def snapshot(conflict_id: int) -> DisagreementSnapshot:
    return DisagreementSnapshot(conflict_id=conflict_id, topic=f"Topic {conflict_id}",
                                versions=[VersionSnapshot(statement="a", support_count=1),
                                          VersionSnapshot(statement="b", support_count=1)])


@st.composite
def assembly_cases(draw):
    """Sections for lectures (or none), a set of run conflicts with lectures, some placed."""
    lectures = draw(st.lists(st.sampled_from([1, 2, 3, None]), min_size=1, max_size=5))
    conflicts = draw(st.dictionaries(st.integers(1, 9), st.sampled_from([1, 2, 3, 4, None]),
                                     max_size=6))
    placed = {c: draw(st.integers(0, len(lectures) - 1))
              for c in conflicts if draw(st.booleans())}
    sections = []
    for index, lecture in enumerate(lectures):
        blocks = [CitedBlock(BlockKind.heading, f"Section {index}", level=2),
                  CitedBlock(BlockKind.paragraph, "Text", cites=(1,))]
        blocks += [CitedBlock(BlockKind.disagreement, conflict_id=c)
                   for c, at in placed.items() if at == index]
        sections.append(CitedSection((f"Section {index}",), lecture, tuple(blocks)))
    cited = CitedOutput(tuple(sections), 0, 0, frozenset(placed))
    return cited, {c: snapshot(c) for c in conflicts}, conflicts


@given(assembly_cases())
def test_each_conflict_appears_once_and_order_is_kept(case):
    """Invariant: every run conflict appears exactly once; the model's sections come first in
    their order; "Other disagreements" is last and only when needed."""
    cited, snapshots, lectures = case
    document = assemble(cited, snapshots, lectures, COVERAGE, ["note"])
    assert sorted(document.disagreement_ids()) == sorted(snapshots)
    paths = [s.heading_path for s in document.sections]
    assert paths[:len(cited.sections)] == [list(s.heading_path) for s in cited.sections]
    extra = paths[len(cited.sections):]
    section_lectures = {s.lecture_id for s in cited.sections}
    homeless = [c for c, lec in lectures.items()
                if c not in cited.placed_conflicts and (lec is None or lec not in
                                                        section_lectures)]
    assert extra == ([[OTHER_DISAGREEMENTS]] if homeless else [])
    assert document.notes == ["note"]


def test_unplaced_conflict_goes_to_the_last_section_of_its_lecture():
    sections = (
        CitedSection(("Lecture 1: A",), 10, (CitedBlock(BlockKind.heading, "Lecture 1: A", 2),)),
        CitedSection(("Lecture 1: A", "Topic"), 10, (CitedBlock(BlockKind.paragraph, "x",
                                                                cites=(1,)),)),
        CitedSection(("Lecture 2: B",), 20, (CitedBlock(BlockKind.paragraph, "y", cites=(1,)),)),
    )
    document = assemble(CitedOutput(sections, 0, 0, frozenset()), {5: snapshot(5)}, {5: 10},
                        COVERAGE, [])
    assert document.sections[1].blocks[-1].disagreement.conflict_id == 5
    assert len(document.sections) == 3


def test_notes():
    assert guide_notes(0, 0, StopReason.final_answer, False) == []
    assert guide_notes(2, 3, StopReason.final_after_cap, True) == [
        note_dropped(2), NOTE_UNCITED, NOTE_STOPPED, NOTE_NO_ENDORSEMENTS]
    assert note_dropped(1) == "1 section was left out because it had no source."


# --- Compare (BR-U4-8.11) ----------------------------------------------------------------------

titles = st.sampled_from(["Lecture 1: Intro", "Lecture 2: Trees", "Heaps", "Graphs"])
block_texts = st.lists(st.sampled_from(["alpha", "beta", "gamma", "delta"]), max_size=4)


@st.composite
def documents(draw):
    chosen = draw(st.lists(titles, unique=True, max_size=4))
    sections = []
    for title in chosen:
        blocks = [StoredBlock(kind=BlockKind.heading, text=title, level=2)]
        blocks += [StoredBlock(kind=BlockKind.paragraph, text=t, cites=draw(st.lists(
            st.integers(1, 3), max_size=2)), no_source=draw(st.booleans()))
            for t in draw(block_texts)]
        sections.append(StoredSection(heading_path=[title], blocks=blocks))
    return GuideDocument(sections=sections, coverage=COVERAGE)


@given(documents())
def test_compare_with_itself_is_empty(document):
    added, removed, changed, unchanged = compare_documents(document, document)
    assert (added, removed, changed) == ([], [], [])
    assert unchanged == len(document.sections)


@given(documents(), documents())
def test_added_and_removed_are_symmetric(a, b):
    """Invariant: what b adds to a, a removes from b; changed sections match both ways."""
    added, removed, changed, _ = compare_documents(a, b)
    back_added, back_removed, back_changed, _ = compare_documents(b, a)
    assert sorted(added) == sorted(back_removed) and sorted(removed) == sorted(back_added)
    assert sorted(section_key(p) for p, _ in changed) == sorted(
        section_key(p) for p, _ in back_changed)


def test_citations_and_no_source_flags_are_ignored():
    first = GuideDocument(sections=[StoredSection(heading_path=["Heaps"], blocks=[
        StoredBlock(kind=BlockKind.paragraph, text="alpha", cites=[1])])], coverage=COVERAGE)
    second = GuideDocument(sections=[StoredSection(heading_path=["  heaps "], blocks=[
        StoredBlock(kind=BlockKind.paragraph, text="alpha", no_source=True)])],
        coverage=COVERAGE)
    assert compare_documents(first, second) == ([], [], [], 1)
