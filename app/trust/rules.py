"""Who may upvote, flag, endorse and resolve (BR-U3-1, BR-U3-2). Pure."""

from app.courses.enums import CourseRole
from app.sources.enums import SourceKind
from app.trust.enums import TrustAction

MSG_OWN_UPVOTE = "You can't upvote your own note."
MSG_OWN_FLAG = "You can't flag your own note."
MSG_INSTRUCTOR_MATERIAL = "Instructor material is already ranked highest."
MSG_STUDENTS_ONLY_FLAG = "Only students flag notes as matching the slides; course staff endorse."
MSG_COURSE_INSTRUCTORS_ONLY = "Only course instructors can do this"

# BR-U3-1.1 (Q1: A): signals apply to notes and website pages, never to instructor material.
SIGNAL_KINDS = frozenset({SourceKind.student_note, SourceKind.website})
SOURCE_ACTIONS = frozenset({TrustAction.upvote, TrustAction.slides_flag, TrustAction.endorse})


def can_trust_action(action: TrustAction, role: CourseRole, own_source: bool,
                     kind: SourceKind | None = None) -> bool:
    """The permissions table in business-rules.md section 2. `kind` is needed for the
    source actions (upvote, slides flag, endorse) and ignored for the conflict actions."""
    instructor = role is CourseRole.course_instructor
    if action in SOURCE_ACTIONS and kind not in SIGNAL_KINDS:
        return False
    if action is TrustAction.upvote:
        return not own_source
    if action is TrustAction.slides_flag:
        return not own_source and not instructor  # Q2: A
    if action is TrustAction.endorse:
        return instructor
    return instructor  # view_conflicts, resolve_conflict


def denial_message(action: TrustAction, role: CourseRole, own_source: bool,
                   kind: SourceKind | None = None) -> str:
    """The message shown when `can_trust_action` refuses (business-rules.md section 10)."""
    if action in SOURCE_ACTIONS and kind not in SIGNAL_KINDS:
        return MSG_INSTRUCTOR_MATERIAL
    if action is TrustAction.upvote:
        return MSG_OWN_UPVOTE
    if action is TrustAction.slides_flag:
        return MSG_OWN_FLAG if own_source else MSG_STUDENTS_ONLY_FLAG
    return MSG_COURSE_INSTRUCTORS_ONLY
