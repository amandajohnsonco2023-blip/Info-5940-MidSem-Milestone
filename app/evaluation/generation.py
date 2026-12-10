"""Prompts for generating planted notes and the planted-fact check (BR-U5-14.3, 14.4; P-U5-12).

Pure. The prompt never says that facts are planted (BR-U5-14.3).
"""

from app.evaluation.manifest import PlantedCourse, PlantedSourceSpec, SourceKindName

GENERATION_SYSTEM = (
    "You write realistic course notes for a test data set. Write only the notes themselves, "
    "in Markdown, with no preface and no comments about the task.")


def _normalize(text: str) -> str:
    return " ".join(text.lower().split())


def missing_facts(text: str, spec: PlantedSourceSpec) -> list[str]:
    """`must_contain` texts not found in `text` (case-insensitive, whitespace collapsed)."""
    haystack = _normalize(text)
    return [f.must_contain for f in spec.facts if _normalize(f.must_contain) not in haystack]


def note_prompt(course: PlantedCourse, spec: PlantedSourceSpec) -> tuple[str, str]:
    titles = {lec.number: lec.title for lec in course.lectures}
    lectures = [f"Lecture {n}: {titles[n]}" for n in spec.lectures if n in titles]
    if spec.kind is SourceKindName.professor_material:
        who = "the course instructor writing a short handout for students"
    else:
        who = "a student taking notes for themselves"
    parts = [
        f"Course: {course.title} ({course.code}, {course.term}).",
        f"Write as {who}. Writing style: {spec.persona}",
        ("Covers: " + "; ".join(lectures)) if lectures else
        "These notes are not tied to one lecture.",
    ]
    if spec.topics:
        parts.append("Topics to cover: " + "; ".join(spec.topics))
    if spec.facts:
        parts.append("The notes must state each of these, in your own words but keeping the exact "
                     "value or term shown in quotes:")
        parts += [f"- {f.statement} (keep \"{f.must_contain}\")" for f in spec.facts]
    parts.append("Length: 150 to 400 words.")
    return GENERATION_SYSTEM, "\n".join(parts)
