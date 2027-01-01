"""The state of every open work package, which comes from the files at each reading: nobody declares it.

It depends on the tasks of the record (record_tasks.py) and on the last fact of its cell Assessment (assessment_cell.py). A
fact concerns the tasks of now when it names all of them, and when any other task that it names has left its list: the
removal of a concluded task does not make a result to assess again.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass

from assessment_cell import (
    NOT_WORKING, PASSED, REJECTED_ONCE, REJECTED_TWICE, STOPPED_ASSESSMENT, STOPPED_CORRECTION, AssessmentFact, parse_fact,
)
from project_files import FileReader, Project
from record_tasks import RecordTasks, RegisteredTasks, TaskReference
from work_package import (
    ROADMAP_PATH, InvalidWorkPackage, PackageRow, named_requirements, open_package, package_number_of, package_rows,
    plain_words,
)

OPEN = "open"
CORRECTING = "correcting"
ASSESSING = "assessing"
DECIDE = "decide"
TO_USE = "to-use"
CLOSING = "closing"

WORKS_ANSWER = "works"
NOT_WORKING_ANSWER = "not-working"
RETRY_ANSWER = "retry"
ACCEPT_ANSWER = "accept"
STOP_ANSWER = "stop"
ANSWERS_OF_STATE = {TO_USE: (WORKS_ANSWER, NOT_WORKING_ANSWER), DECIDE: (RETRY_ANSWER, ACCEPT_ANSWER, STOP_ANSWER)}

STOPPED_OUTCOMES = (STOPPED_ASSESSMENT, STOPPED_CORRECTION)
NO_USE_WORDS = "Senza un uso da provare"
BOLD_TEXT = re.compile(r"\*\*(.+?)\*\*")


@dataclass(frozen=True)
class StateFacts:
    """What the state depends on. `outcome` is empty without a fact."""
    has_tasks: bool
    are_concluded: bool
    outcome: str
    is_current: bool
    has_requirement: bool
    needs_use: bool

    @property
    def state(self) -> str:
        if not self.has_tasks:
            return OPEN
        if self.outcome in (REJECTED_ONCE, NOT_WORKING) and (self.is_current or not self.are_concluded):
            return CORRECTING
        if not self.are_concluded:
            return DECIDE if self.outcome in STOPPED_OUTCOMES and self.is_current else OPEN
        if self.is_current and self.outcome in (REJECTED_TWICE, *STOPPED_OUTCOMES):
            return DECIDE
        if self.is_current and self.outcome == PASSED:
            return TO_USE if self.needs_use else CLOSING
        return ASSESSING if self.has_requirement else TO_USE


@dataclass(frozen=True)
class OpenRecord:
    """An open work package as the files describe it now."""
    roadmap_project: str
    package_number: str
    package_row: PackageRow
    record_tasks: RecordTasks
    has_requirement: bool
    fact: AssessmentFact | None
    is_fact_current: bool

    @property
    def package_name(self) -> str:
        return f"{self.roadmap_project}/{self.package_number}"

    @property
    def title(self) -> str:
        """The bold text that opens the record, without its links."""
        title_cell = plain_words(list(self.package_row.cells.values())[1]) if len(self.package_row.cells) > 1 else ""
        bold_match = BOLD_TEXT.search(title_cell)
        return bold_match[1] if bold_match else title_cell

    @property
    def state(self) -> str:
        has_no_use = NO_USE_WORDS in self.package_row.record_text
        return StateFacts(
            has_tasks=bool(self.record_tasks.members), are_concluded=self.record_tasks.are_concluded,
            outcome=self.fact.outcome if self.fact else "", is_current=self.is_fact_current,
            has_requirement=self.has_requirement,
            needs_use=not has_no_use or bool(self.fact and self.fact.leaves_something_to_try)).state

    @property
    def answers(self) -> tuple[str, ...]:
        return ANSWERS_OF_STATE.get(self.state, ())

    def as_json(self) -> dict:
        return {
            "project": self.roadmap_project, "number": self.package_number, "title": self.title, "state": self.state,
            "tasks": [{"task": str(member.reference), "progress": member.progress} for member in self.record_tasks.members],
            "assessment": {"outcome": self.fact.outcome, "instant": self.fact.instant, "tasks": list(self.fact.tasks),
                           "text": self.fact.fact_text} if self.fact else None,
            "answers": list(self.answers),
        }


class RecordReader:
    """Reads the records of the roadmaps. One whose state is not known goes among the unreadable files with the reason: as
    an open one it would hide a work that waits."""

    def __init__(self, loom_projects: list[Project], file_reader: FileReader) -> None:
        self.loom_projects = loom_projects
        self.file_reader = file_reader
        self.registered_tasks = RegisteredTasks(loom_projects, file_reader)

    def every_record(self) -> Iterator[OpenRecord]:
        for loom_project in self.loom_projects:
            roadmap_path = loom_project.root_path / ROADMAP_PATH
            for package_row in package_rows(self.file_reader.read(roadmap_path) or ""):
                try:
                    yield self.read_record(loom_project.project_name, package_row)
                except InvalidWorkPackage as error:
                    record_name = package_number_of(package_row) or next(iter(package_row.cells.values()), "")[:40]
                    self.file_reader.report(f"{roadmap_path}#{loom_project.project_name}/{record_name}", error)

    def named_record(self, roadmap_project: str, package_number: str) -> OpenRecord:
        """InvalidWorkPackage when the record does not exist, or when its state is not known."""
        roadmap_path = self.registered_tasks.projects[roadmap_project].root_path / ROADMAP_PATH
        package_row = open_package(self.file_reader.read(roadmap_path) or "", package_number)
        return self.read_record(roadmap_project, package_row)

    def read_record(self, roadmap_project: str, package_row: PackageRow) -> OpenRecord:
        package_number = package_number_of(package_row)
        if not package_number:
            raise InvalidWorkPackage("the record does not begin with its number")
        fact = parse_fact(package_row.assessment_text)
        record_tasks = self.registered_tasks.tasks_of_record(package_row, roadmap_project)
        named_ids, _ = named_requirements(package_row.record_text, roadmap_project)
        return OpenRecord(roadmap_project, package_number, package_row, record_tasks, bool(named_ids), fact,
                          fact is not None and self.is_current(fact, record_tasks))

    def is_current(self, fact: AssessmentFact, record_tasks: RecordTasks) -> bool:
        other_names = set(fact.tasks) - set(record_tasks.names)
        return set(record_tasks.names) <= set(fact.tasks) and all(map(self.has_left_list, other_names))

    def has_left_list(self, task_name: str) -> bool:
        return self.registered_tasks.record_task(TaskReference(*task_name.split("·"))).progress is None
