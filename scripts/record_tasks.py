"""The tasks of an open work package, with the progress that their lists declare.

They are the ids of the cell Task of the record, each counted once. An epic or a custom list stands for its members and not
for itself, also inside another one: an epic has the tasks that name it in their field `Parent Task`, in any project, and
a custom list has those of its section `## Membri`. One without members counts as a task, so that a new epic is a work to
do. The format of the task files belongs to the plugin of the tasks.

A list keeps a task until its conclusion, so a task that a readable list does not hold is concluded.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import NamedTuple

from change_request import open_fences
from orchestrator_states import CONCLUDED_MARK, PROGRESS_COLUMN, TASK_ID_COLUMN
from project_files import FileReader, Project
from work_package import TASK_COLUMN, TASK_MENTION, InvalidWorkPackage, PackageRow, plain_words, split_cells, table_rows

TASK_FILE = re.compile(r"(T\d+)(?:-.*)?\.md")
HEADER_FIELD = re.compile(r"^\s*-?\s*\*\*(Size|Parent Task)\*\*:[ \t]*(.*)$")
EPIC_SIZE = "epic"
CUSTOM_LIST_SIZES = ("custom", "mandate")
MEMBERS_HEADING = "## Membri"


class TaskReference(NamedTuple):
    project_id: str
    task_id: str

    def __str__(self) -> str:
        return f"{self.project_id}·{self.task_id}"


@dataclass(frozen=True)
class RecordTask:
    """`progress` is the one of the list; None for a task that the list does not hold."""
    reference: TaskReference
    progress: str | None

    @property
    def is_concluded(self) -> bool:
        return is_concluded_progress(self.progress)


@dataclass(frozen=True)
class RecordTasks:
    """`perimeters` are the epics and the custom lists that the members stand for, the inner ones first."""
    members: tuple[RecordTask, ...]
    perimeters: tuple[RecordTask, ...]

    @property
    def are_concluded(self) -> bool:
        return all(member.is_concluded for member in self.members)

    @property
    def names(self) -> tuple[str, ...]:
        return tuple(str(member.reference) for member in self.members)


@dataclass(frozen=True)
class TaskDocument:
    size: str
    parent: TaskReference | None
    listed_members: tuple[TaskReference, ...]


def is_concluded_progress(progress: str | None) -> bool:
    return progress is None or progress.startswith(CONCLUDED_MARK)


def mentioned_task(found_match: re.Match | None, own_project: str) -> TaskReference | None:
    return TaskReference(found_match[1] or own_project, found_match[2]) if found_match else None


def list_progress(list_text: str) -> dict[str, str] | None:
    """The progress of every task of a list, by id; None when the text has no table of tasks."""
    if not any({TASK_ID_COLUMN, PROGRESS_COLUMN} <= set(split_cells(line)) for line in list_text.splitlines()):
        return None
    return {row.cells[TASK_ID_COLUMN]: row.cells[PROGRESS_COLUMN] for row in table_rows(list_text)
            if {TASK_ID_COLUMN, PROGRESS_COLUMN} <= row.cells.keys()}


def parse_document(file_text: str, project_id: str) -> TaskDocument:
    fields: dict[str, str] = {}
    for line in file_text.splitlines():
        if line.startswith("## "):
            break
        if field_match := HEADER_FIELD.match(line):
            fields.setdefault(field_match[1], field_match[2].strip())
    parent_match = TASK_MENTION.match(fields.get("Parent Task", "").lstrip("`*"))
    return TaskDocument(fields.get("Size", "").lower(), mentioned_task(parent_match, project_id),
                        listed_members(file_text, project_id))


def listed_members(file_text: str, project_id: str) -> tuple[TaskReference, ...]:
    """The first task that each element of `## Membri` names."""
    file_lines = file_text.splitlines()
    found_members: dict[TaskReference, None] = {}
    is_in_section = False
    for line, fence in zip(file_lines, open_fences(file_lines)):
        if fence:
            continue
        if line.startswith(("# ", "## ")):
            is_in_section = line.rstrip() == MEMBERS_HEADING
        elif is_in_section and line.startswith("- ") and (member := mentioned_task(TASK_MENTION.search(line), project_id)):
            found_members[member] = None
    return tuple(found_members)


class RegisteredTasks:
    """The lists and the task files of every project, each read once."""

    def __init__(self, loom_projects: Iterable[Project], file_reader: FileReader) -> None:
        self.projects = {loom_project.project_name: loom_project for loom_project in loom_projects}
        self.file_reader = file_reader
        self.progress_of_project: dict[str, dict[str, str]] = {}
        self.unreadable_paths: list[Path] = []

    # <editor-fold desc="The lists">
    def record_task(self, reference: TaskReference) -> RecordTask:
        return RecordTask(reference, self.project_progress(reference.project_id).get(reference.task_id))

    def project_progress(self, project_id: str) -> dict[str, str]:
        if project_id not in self.projects:
            raise InvalidWorkPackage(f"not in the registry: {project_id}")
        if project_id not in self.progress_of_project:
            list_path = self.projects[project_id].list_path
            found_progress = list_progress(self.file_reader.read(list_path) or "")
            if found_progress is None:
                raise InvalidWorkPackage(f"the list of the tasks of {project_id} cannot be read: {list_path}")
            self.progress_of_project[project_id] = found_progress
        return self.progress_of_project[project_id]
    # </editor-fold>

    # <editor-fold desc="The task files">
    @cached_property
    def documents(self) -> dict[TaskReference, TaskDocument]:
        found_documents = {}
        for project_id, loom_project in self.projects.items():
            for file_name in sorted(self.task_file_names(loom_project.tasks_folder)):
                file_path = loom_project.tasks_folder / file_name
                file_text = self.file_reader.read(file_path)
                if file_text is None:
                    self.note_unreadable(file_path)
                else:
                    reference = TaskReference(project_id, TASK_FILE.fullmatch(file_name)[1])
                    found_documents[reference] = parse_document(file_text, project_id)
        return found_documents

    def task_file_names(self, tasks_folder: Path) -> list[str]:
        file_names = self.file_reader.names_in(tasks_folder)
        self.note_unreadable(tasks_folder)
        return [file_name for file_name in file_names if TASK_FILE.fullmatch(file_name)]

    def note_unreadable(self, read_path: Path) -> None:
        """Remembers a path that exists and that nobody can read: it can hold a member of any epic."""
        if str(read_path) in self.file_reader.unreadable_reasons:
            self.unreadable_paths.append(read_path)

    def can_be_file_of(self, read_path: Path, reference: TaskReference) -> bool:
        tasks_folder = self.projects[reference.project_id].tasks_folder
        file_match = TASK_FILE.fullmatch(read_path.name)
        return read_path == tasks_folder or (
            read_path.parent == tasks_folder and file_match is not None and file_match[1] == reference.task_id)

    def members_of(self, reference: TaskReference) -> tuple[TaskReference, ...]:
        """The members of an epic or of a custom list; none for a task."""
        document = self.documents.get(reference)
        hiding_paths = [read_path for read_path in self.unreadable_paths
                        if (document.size.startswith(EPIC_SIZE) if document else self.can_be_file_of(read_path, reference))]
        if hiding_paths:
            raise InvalidWorkPackage(f"the members of {reference} are not known, because these cannot be read: "
                                     f"{', '.join(map(str, hiding_paths))}")
        if document is None:
            return ()
        if document.size.startswith(EPIC_SIZE):
            return tuple(child for child, child_document in self.documents.items()
                         if child_document.parent == reference and child != reference)
        return document.listed_members if document.size.startswith(CUSTOM_LIST_SIZES) else ()
    # </editor-fold>

    def tasks_of_record(self, package_row: PackageRow, roadmap_project: str) -> RecordTasks:
        """InvalidWorkPackage when the progress or the members of a task cannot be known."""
        found_tasks = TaskExpansion(self)
        for task_match in TASK_MENTION.finditer(plain_words(package_row.cells.get(TASK_COLUMN, ""))):
            found_tasks.add(mentioned_task(task_match, roadmap_project))
        return RecordTasks(tuple(found_tasks.members), tuple(found_tasks.perimeters))


class TaskExpansion:
    """The tasks found so far. A perimeter that contains itself through another one is opened once."""

    def __init__(self, registered_tasks: RegisteredTasks) -> None:
        self.registered_tasks = registered_tasks
        self.visited: set[TaskReference] = set()
        self.members: list[RecordTask] = []
        self.perimeters: list[RecordTask] = []

    def add(self, reference: TaskReference) -> None:
        if reference in self.visited:
            return
        self.visited.add(reference)
        found_task = self.registered_tasks.record_task(reference)
        inner_references = self.registered_tasks.members_of(reference)
        for inner_reference in inner_references:
            self.add(inner_reference)
        (self.perimeters if inner_references else self.members).append(found_task)
