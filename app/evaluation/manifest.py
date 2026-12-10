"""The planted-set manifest (BR-U5-14.2, 14.6; P-U5-11).

Pure: reads TOML with the standard `tomllib` and validates it with Pydantic. File existence and
the planted-fact check are separate (`missing_files`, `generation.missing_facts`), because the
generation script runs before the note files exist.
"""

import datetime as dt
import tomllib
from enum import StrEnum
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, ValidationError, model_validator


class ManifestError(ValueError):
    """The manifest is invalid; the message names the problem (BR-U5-14.6)."""


class SourceKindName(StrEnum):
    student_note = "student_note"
    professor_material = "professor_material"


class PlantedLecture(BaseModel):
    number: int = Field(ge=1)
    title: str = Field(min_length=1, max_length=200)
    date: dt.date | None = None
    topics: list[str] = Field(default_factory=list)


class PlantedExam(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    date: dt.date | None = None
    first_lecture: int = Field(ge=1)
    last_lecture: int = Field(ge=1)


class PlantedCourse(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    code: str = Field(min_length=1, max_length=40)
    term: str = Field(min_length=1, max_length=40)
    lectures: list[PlantedLecture] = Field(min_length=1)
    exams: list[PlantedExam] = Field(default_factory=list)


class RequiredFact(BaseModel):
    statement: str = Field(min_length=1)
    must_contain: str = Field(min_length=1, max_length=200)


class PlantedSourceSpec(BaseModel):
    file: str = Field(min_length=1, pattern=r"^notes/[A-Za-z0-9_.-]+\.(md|txt)$")
    kind: SourceKindName = SourceKindName.student_note
    uploader: str = Field(min_length=1, max_length=40)
    anonymous: bool = False
    lectures: list[int] = Field(default_factory=list)
    persona: str = Field(min_length=1)
    topics: list[str] = Field(default_factory=list)
    facts: list[RequiredFact] = Field(default_factory=list)


class PlantedConflict(BaseModel):
    id: str = Field(min_length=1, max_length=20)
    lecture: int = Field(ge=1)
    topic: str = Field(min_length=1)
    source_a: str
    value_a: str = Field(min_length=1)
    source_b: str
    value_b: str = Field(min_length=1)


class PlantedContradiction(BaseModel):
    lecture: int = Field(ge=1)
    topic: str = Field(min_length=1)
    instructor_file: str
    note_file: str


class PlantedItems(BaseModel):
    missing_lectures: list[int] = Field(default_factory=list)
    thin_lectures: list[int] = Field(default_factory=list)
    conflicts: list[PlantedConflict] = Field(default_factory=list)
    contradiction: PlantedContradiction | None = None


class ChatProbe(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    expect: Literal["covered", "not_covered"]


class PlantedManifest(BaseModel):
    course: PlantedCourse
    sources: list[PlantedSourceSpec] = Field(min_length=2)
    planted: PlantedItems = Field(default_factory=PlantedItems)
    chat_probes: list[ChatProbe] = Field(default_factory=list)
    thin_threshold: int = Field(default=2, ge=1)

    @model_validator(mode="after")
    def _consistent(self) -> "PlantedManifest":
        numbers = {lec.number for lec in self.course.lectures}
        if len(numbers) != len(self.course.lectures):
            raise ValueError("lecture numbers must be unique")
        files = [s.file for s in self.sources]
        if len(set(files)) != len(files):
            raise ValueError("source files must be unique")
        by_file = {s.file: s for s in self.sources}

        def lecture_known(n: int, where: str) -> None:
            if n not in numbers:
                raise ValueError(f"{where}: lecture {n} is not in the course outline")

        for exam in self.course.exams:
            lecture_known(exam.first_lecture, f"exam {exam.name}")
            lecture_known(exam.last_lecture, f"exam {exam.name}")
            if exam.first_lecture > exam.last_lecture:
                raise ValueError(f"exam {exam.name}: first lecture is after the last")
        for source in self.sources:
            for n in source.lectures:
                lecture_known(n, source.file)
            if not source.persona.strip():
                raise ValueError(f"{source.file}: persona is empty")

        note_counts = {n: 0 for n in numbers}
        for source in self.sources:
            if source.kind is SourceKindName.student_note:
                for n in source.lectures:
                    note_counts[n] += 1
        for n in self.planted.missing_lectures:
            lecture_known(n, "missing lectures")
            if note_counts[n] != 0:
                raise ValueError(f"missing lecture {n} has tagged student notes")
        for n in self.planted.thin_lectures:
            lecture_known(n, "thin lectures")
            if not 1 <= note_counts[n] < self.thin_threshold:
                raise ValueError(f"thin lecture {n} must have 1 to {self.thin_threshold - 1} "
                                 "tagged student notes")

        def must_state(file: str, value: str, where: str) -> None:
            spec = by_file.get(file)
            if spec is None:
                raise ValueError(f"{where}: {file} is not a listed source")
            if not any(value.lower() in f.must_contain.lower() for f in spec.facts):
                raise ValueError(f"{where}: {file} has no required fact containing '{value}'")

        for conflict in self.planted.conflicts:
            where = f"conflict {conflict.id}"
            lecture_known(conflict.lecture, where)
            if conflict.source_a == conflict.source_b:
                raise ValueError(f"{where}: names the same source twice")
            if conflict.value_a.strip().lower() == conflict.value_b.strip().lower():
                raise ValueError(f"{where}: both sources have the same value")
            must_state(conflict.source_a, conflict.value_a, where)
            must_state(conflict.source_b, conflict.value_b, where)
        if self.planted.contradiction is not None:
            c = self.planted.contradiction
            lecture_known(c.lecture, "contradiction")
            for file in (c.instructor_file, c.note_file):
                if file not in by_file:
                    raise ValueError(f"contradiction: {file} is not a listed source")
            if by_file[c.instructor_file].kind is not SourceKindName.professor_material:
                raise ValueError("contradiction: instructor_file must be professor_material")
            if c.instructor_file == c.note_file:
                raise ValueError("contradiction: names the same source twice")
        return self


def parse_manifest(text: str) -> PlantedManifest:
    try:
        return PlantedManifest.model_validate(tomllib.loads(text))
    except tomllib.TOMLDecodeError as error:
        raise ManifestError(f"manifest is not valid TOML: {error}") from None
    except ValidationError as error:
        first = error.errors()[0]
        place = ".".join(str(p) for p in first["loc"]) or "manifest"
        raise ManifestError(f"{place}: {first['msg']}") from None


def load_manifest(path: Path) -> PlantedManifest:
    if not path.is_file():
        raise ManifestError(f"manifest not found: {path}")
    return parse_manifest(path.read_text(encoding="utf-8"))


def missing_files(manifest: PlantedManifest, folder: Path) -> list[str]:
    return [s.file for s in manifest.sources if not (folder / s.file).is_file()]
