"""The cell Assessment of an open work package: the last fact about its result, and only that one.

The form is `<outcome> · <instant> · <tasks> · <text>`, where the instant has its offset and the tasks are the ones of the
record at that moment, as `<project>·T<n>` with a comma between them. This module alone knows the form. Its column is the
last one of the table, and the first fact adds it.

The text names a requirement as `<project>·R<n>`: a rejection, those that it rejects, and `passed`, after the words
«Da provare», those that wait for the proof of the human.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

from requirement_file import with_row_cells
from work_package import ASSESSMENT_COLUMN, InvalidWorkPackage, open_package

PASSED = "passed"
REJECTED_ONCE = "rejected 1"
REJECTED_TWICE = "rejected 2"
NOT_WORKING = "not-working"
FAILED_ONCE = "failed 1"
STOPPED_ASSESSMENT = "stopped assessment"
STOPPED_CORRECTION = "stopped correction"
OUTCOMES = (PASSED, REJECTED_ONCE, REJECTED_TWICE, NOT_WORKING, FAILED_ONCE, STOPPED_ASSESSMENT, STOPPED_CORRECTION)
TO_TRY_WORDS = "Da provare"
FIELD_SEPARATOR = " · "
QUALIFIED_TASK = re.compile(r"[\w.-]+·T\d+")


@dataclass(frozen=True)
class AssessmentFact:
    outcome: str
    instant: str
    tasks: tuple[str, ...]
    fact_text: str

    @property
    def cell_text(self) -> str:
        return FIELD_SEPARATOR.join((self.outcome, self.instant, ", ".join(self.tasks), self.fact_text))

    @property
    def time(self) -> float:
        return datetime.fromisoformat(self.instant).timestamp()

    @property
    def leaves_something_to_try(self) -> bool:
        return TO_TRY_WORDS in self.fact_text


def current_fact(outcome: str, tasks: Iterable[str], fact_text: str) -> AssessmentFact:
    return AssessmentFact(outcome, datetime.now().astimezone().isoformat(timespec="seconds"), tuple(tasks), fact_text)


def parse_fact(cell_text: str) -> AssessmentFact | None:
    """The fact of a cell, None for an empty one; InvalidWorkPackage when the cell has another form."""
    if not cell_text.strip():
        return None
    fields = [field_text.strip() for field_text in cell_text.replace(r"\|", "|").split(FIELD_SEPARATOR, 3)]
    if len(fields) != 4:
        raise InvalidWorkPackage(f"the cell {ASSESSMENT_COLUMN} has not four fields: {cell_text[:80]}")
    outcome, instant, task_names, fact_text = fields
    if outcome not in OUTCOMES:
        raise InvalidWorkPackage(f"the cell {ASSESSMENT_COLUMN} has an unknown outcome: {outcome}")
    if not has_offset(instant):
        raise InvalidWorkPackage(f"the cell {ASSESSMENT_COLUMN} has no instant with its offset: {instant}")
    tasks = tuple(task_name.strip() for task_name in task_names.split(","))
    if malformed_names := [task_name for task_name in tasks if not QUALIFIED_TASK.fullmatch(task_name)]:
        raise InvalidWorkPackage(f"the cell {ASSESSMENT_COLUMN} names no task in: {', '.join(malformed_names)}")
    return AssessmentFact(outcome, instant, tasks, fact_text)


def has_offset(instant: str) -> bool:
    try:
        return datetime.fromisoformat(instant).tzinfo is not None
    except ValueError:
        return False


def with_fact(roadmap_text: str, package_number: str, fact: AssessmentFact | None) -> str:
    """The roadmap with the fact in the record, or with the cell empty."""
    if ASSESSMENT_COLUMN not in open_package(roadmap_text, package_number).column_names:
        if fact is None:
            return roadmap_text
        roadmap_text = with_assessment_column(roadmap_text, open_package(roadmap_text, package_number).line_number)
    package_row = open_package(roadmap_text, package_number)
    return with_row_cells(roadmap_text, package_row, {ASSESSMENT_COLUMN: fact.cell_text if fact else ""})


def with_assessment_column(roadmap_text: str, row_index: int) -> str:
    """The roadmap with the column after the last one, in the table that holds a row."""
    file_lines = roadmap_text.split("\n")
    header_index = row_index
    while header_index > 0 and is_table_line(file_lines[header_index - 1]):
        header_index -= 1
    added_cells = [f" {ASSESSMENT_COLUMN} |", " --- |"]
    for line_index in range(header_index, len(file_lines)):
        if not is_table_line(file_lines[line_index]):
            break
        line_end = "\r" if file_lines[line_index].endswith("\r") else ""
        file_lines[line_index] = f"{file_lines[line_index].rstrip()}{added_cells.pop(0) if added_cells else ' |'}{line_end}"
    return "\n".join(file_lines)


def is_table_line(line_text: str) -> bool:
    return line_text.lstrip().startswith("|")
