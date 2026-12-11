"""Progress messages written by code, never from model text (BR-U4-11; FR-7.5). Pure.

Messages use only tool names, validated lecture IDs and lecture numbers and titles from the
course outline. Queries, topics and the model's final text are never shown as progress.
"""

from collections.abc import Iterable, Mapping

from app.agent.limits import PROGRESS_MAX_CHARS

STARTING = "Starting the guide..."
WRITING = "Writing the guide..."
CHECKING_CITATIONS = "Checking citations..."
SAVING = "Saving the guide..."

OUTLINE = "Reading the course outline..."
COMPARING = "Checking sources for disagreements..."
COVERAGE = "Checking which lectures have notes..."
WEIGHTS = "Checking how sources are ranked..."
RESOLVED = "Checking disagreements resolved by course staff..."

# lecture ID -> (lecture number, title)
LectureLabels = Mapping[int, tuple[int, str]]


def clip(message: str) -> str:
    """Job events are 1-200 characters (U1 BR-8.2); long lecture titles are shortened."""
    message = " ".join(message.split())
    if len(message) <= PROGRESS_MAX_CHARS:
        return message
    return message[: PROGRESS_MAX_CHARS - 3].rstrip() + "..."


def lecture_phrase(lecture_ids: Iterable[int] | None, labels: LectureLabels) -> str:
    """" for Lecture 3: Trees", " for Lectures 3-5", " for 4 lectures" or ""."""
    known = sorted({labels[i][0] for i in (lecture_ids or ()) if i in labels})
    if not known:
        return ""
    if len(known) == 1:
        number = known[0]
        title = next(t for n, t in labels.values() if n == number)
        return f" for Lecture {number}: {title}"
    if known == list(range(known[0], known[-1] + 1)):
        return f" for Lectures {known[0]}-{known[-1]}"
    return f" for {len(known)} lectures"


def listing(lecture_id: int, labels: LectureLabels) -> str:
    return clip(f"Listing notes{lecture_phrase([lecture_id], labels)}...")


def retrieving(lecture_ids: Iterable[int] | None, labels: LectureLabels) -> str:
    return clip(f"Retrieving notes{lecture_phrase(lecture_ids, labels)}...")
