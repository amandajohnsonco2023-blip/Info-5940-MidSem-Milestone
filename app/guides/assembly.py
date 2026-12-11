"""Building the stored guide from validated output (business-logic-model section 7; BR-U4-5,
BR-U4-6). Pure: works on U3 view objects and the validator's output, never the database."""

from collections.abc import Iterable, Mapping

from app.agent.citations import BlockKind, CitedOutput, CitedSection
from app.agent.context import RunState, StopReason
from app.conflicts.enums import ConflictStatus, VersionLabel
from app.conflicts.views import ConflictVersionView, ConflictView, ResolvedConflict
from app.coverage.report import CoverageReport
from app.guides.document import (
    OTHER_DISAGREEMENTS,
    DisagreementSnapshot,
    GuideDocument,
    StoredBlock,
    StoredSection,
    SupportSnapshot,
    VersionSnapshot,
)

NOTE_UNCITED = "Lines marked No source are not backed by a note."
NOTE_STOPPED = "This guide stopped early and may be incomplete."
NOTE_NO_ENDORSEMENTS = "No instructor has endorsed any source in this course."
RESOLVED_LABEL = VersionLabel.resolved.label


def note_dropped(count: int) -> str:
    if count == 1:
        return "1 section was left out because it had no source."
    return f"{count} sections were left out because they had no source."


def guide_notes(dropped_sections: int, uncited_items: int, stop_reason: StopReason,
                no_endorsements: bool) -> list[str]:
    """BR-U4-6.5, BR-U4-6.6."""
    notes = []
    if dropped_sections > 0:
        notes.append(note_dropped(dropped_sections))
    if uncited_items > 0:
        notes.append(NOTE_UNCITED)
    if stop_reason is StopReason.final_after_cap:
        notes.append(NOTE_STOPPED)
    if no_endorsements:
        notes.append(NOTE_NO_ENDORSEMENTS)
    return notes


# --- Disagreement snapshots (BR-U4-5.2 to 5.4) -------------------------------------------------

def _version(view: ConflictVersionView, chosen: bool, resolved: bool) -> VersionSnapshot:
    labels = [label for label in view.label_texts if label != RESOLVED_LABEL]
    if chosen and resolved:
        labels.insert(0, RESOLVED_LABEL)  # shown first (BR-U4-5.3)
    return VersionSnapshot(
        statement=view.statement, support_count=view.count, labels=labels, chosen=chosen,
        supports=[SupportSnapshot(source_id=s.source.id, excerpt=s.excerpt)
                  for s in view.supports])


def _chosen_first(versions: list[VersionSnapshot]) -> list[VersionSnapshot]:
    return sorted(versions, key=lambda v: not v.chosen)  # stable: U3's order otherwise


def snapshot_from_view(view: ConflictView) -> DisagreementSnapshot:
    resolved = view.status is ConflictStatus.resolved
    versions = [_version(v, v.chosen and resolved, resolved) for v in view.versions]
    return DisagreementSnapshot(conflict_id=view.id, topic=view.topic, resolved=resolved,
                                split=view.split and not resolved,
                                versions=_chosen_first(versions) if resolved else versions)


def snapshot_from_resolved(conflict: ResolvedConflict) -> DisagreementSnapshot:
    versions = [_version(conflict.chosen, True, True)]
    versions += [_version(v, False, True) for v in conflict.others]
    return DisagreementSnapshot(conflict_id=conflict.conflict_id, topic=conflict.topic,
                                resolved=True, versions=versions)


def run_snapshots(run: RunState) -> tuple[dict[int, DisagreementSnapshot], dict[int, int | None]]:
    """Every conflict of the run, with its lecture. A conflict both found and resolved in the
    run uses the found view, which is the newer state (BR-U3-6.8)."""
    snapshots: dict[int, DisagreementSnapshot] = {}
    lectures: dict[int, int | None] = {}
    for conflict_id, resolved in run.resolved_conflicts.items():
        snapshots[conflict_id] = snapshot_from_resolved(resolved)
        lectures[conflict_id] = resolved.lecture_id
    for conflict_id, view in run.found_conflicts.items():
        snapshots[conflict_id] = snapshot_from_view(view)
        lectures[conflict_id] = view.lecture.id if view.lecture is not None else None
    return snapshots, lectures


# --- Assembling (BR-U4-5.5, BR-U4-6.3) ---------------------------------------------------------

def _stored(section: CitedSection, snapshots: Mapping[int, DisagreementSnapshot]
            ) -> StoredSection:
    blocks = []
    for block in section.blocks:
        if block.kind is BlockKind.disagreement:
            snapshot = snapshots.get(block.conflict_id) if block.conflict_id else None
            if snapshot is None:
                continue  # the validator only places allowed conflicts; kept for safety
            blocks.append(StoredBlock(kind=BlockKind.disagreement, disagreement=snapshot))
            continue
        blocks.append(StoredBlock(kind=block.kind, text=block.text, level=block.level,
                                  depth=block.depth, ordered=block.ordered,
                                  cites=list(block.cites), no_source=block.no_source))
    return StoredSection(heading_path=list(section.heading_path), lecture_id=section.lecture_id,
                         blocks=blocks)


def _disagreement(snapshot: DisagreementSnapshot) -> StoredBlock:
    return StoredBlock(kind=BlockKind.disagreement, disagreement=snapshot)


def assemble(cited: CitedOutput, snapshots: Mapping[int, DisagreementSnapshot],
             conflict_lectures: Mapping[int, int | None], coverage: CoverageReport,
             notes: Iterable[str]) -> GuideDocument:
    """Sections in the model's order; then unplaced conflicts at the end of their lecture's
    part, or in "Other disagreements"; then coverage and notes (rendered in that order).
    Every conflict of the run appears exactly once."""
    sections = [_stored(s, snapshots) for s in cited.sections]
    placed = {b.disagreement.conflict_id for s in sections for b in s.blocks
              if b.disagreement is not None}
    other: list[StoredBlock] = []
    for conflict_id in sorted(set(snapshots) - placed):
        lecture_id = conflict_lectures.get(conflict_id)
        target = None
        if lecture_id is not None:
            target = next((s for s in reversed(sections) if s.lecture_id == lecture_id), None)
        block = _disagreement(snapshots[conflict_id])
        if target is not None:
            target.blocks.append(block)
        else:
            other.append(block)
    if other:
        heading = StoredBlock(kind=BlockKind.heading, text=OTHER_DISAGREEMENTS, level=2)
        sections.append(StoredSection(heading_path=[OTHER_DISAGREEMENTS],
                                      blocks=[heading, *other]))
    return GuideDocument(sections=sections, coverage=coverage, notes=list(notes))
