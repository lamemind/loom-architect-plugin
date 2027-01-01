"""What a preparation has written, read from the files and not from what its agent says.

A task belongs to a work package when its id is in a Task cell of the package, its pointer names the roadmap, and its
description names the work package with its number. The pointer alone is the same for every record, and a cell keeps the
tasks of earlier works. The column `Prog` of the list of the tasks says the rest: `🔵` is a task whose preflight has not
ended, `🟢` one that is ready, and the other values one whose work has begun.
"""

import re
from collections.abc import Set
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from awaiting_entries import AwaitingEntry, task_question_entries
from plan_check import plan_fault
from project_files import FileReader, Project, read_text, section_lines
from work_package import OPEN_PACKAGES_ANCHOR, WorkPackage, named_tasks, table_rows

HEADER_FIELD = re.compile(r"^- \*\*([\w ]+)\*\*:[ \t]*(.*?)[ \t]*$", re.MULTILINE)
SIZE_FIELD = "Size"
PARENT_FIELD = "Parent Task"
POINTER_FIELD = "Work Package"
EPIC_SIZE = "Epic"
DESCRIPTION_TITLE = "Description"
TASK_ID_COLUMN = "ID"
PROGRESS_COLUMN = "Prog"
READY_MARK = "🟢"
BEGUN_MARKS = ("🟡", "✔")


@dataclass(frozen=True)
class PreparedTask:
    task_id: str
    relative_path: str
    size: str
    parent_id: str
    progress: str

    @property
    def is_epic(self) -> bool:
        return self.size == EPIC_SIZE

    @property
    def has_begun(self) -> bool:
        return self.progress.startswith(BEGUN_MARKS)

    @property
    def is_preflight_done(self) -> bool:
        return self.has_begun or self.progress.startswith(READY_MARK)


@dataclass(frozen=True)
class PreparedWork:
    """`task_faults` are what the tasks lack, without the plan of the epic."""
    epic: PreparedTask | None
    tasks: tuple[PreparedTask, ...]
    task_faults: tuple[str, ...]
    unrecorded_ids: tuple[str, ...]
    plan_program: str
    project_root: Path

    @cached_property
    def missing_parts(self) -> tuple[str, ...]:
        """Why the work cannot start, in the words that the agent and the human read. The check of the plan is a program,
        and it runs only for whoever asks."""
        found_fault = plan_fault(self.plan_program, self.project_root, self.epic.task_id) if self.epic else ""
        return (*self.task_faults, *([found_fault] if found_fault else []))

    @property
    def is_complete(self) -> bool:
        return not self.missing_parts

    @property
    def has_begun(self) -> bool:
        return any(task.has_begun for task in self.tasks)

    @property
    def subject(self) -> PreparedTask | None:
        """The task that stands for the whole work: the epic, or the first task when there is none."""
        return self.epic or next(iter(self.tasks), None)


class TaskReader:
    """The tasks of a work package, in the project of the work."""

    def __init__(self, work_package: WorkPackage):
        self.work_package = work_package
        self.project = Project(work_package.project_id, work_package.project_root)
        self.package_phrase = re.compile(rf"\bwork package[\s*`]+{work_package.package_number}\b", re.IGNORECASE)
        self.progress_of_task = {row.cells.get(TASK_ID_COLUMN, ""): row.cells.get(PROGRESS_COLUMN, "")
                                 for row in table_rows(read_text(self.project.list_path))}

    def read_task(self, task_id: str) -> PreparedTask | None:
        """None when the task has no file, or belongs to another work."""
        task_path = next(iter(sorted(self.project.tasks_folder.glob(f"{task_id}-*.md"))), None)
        if task_path is None:
            return None
        task_text = read_text(task_path)
        header_fields = dict(HEADER_FIELD.findall(task_text.partition("\n## ")[0]))
        description = "\n".join(section_lines(task_text, DESCRIPTION_TITLE))
        if not self.names_roadmap(header_fields.get(POINTER_FIELD, "")) or not self.package_phrase.search(description):
            return None
        return PreparedTask(task_id, task_path.relative_to(self.project.root_path).as_posix(),
                            header_fields.get(SIZE_FIELD, ""), header_fields.get(PARENT_FIELD, ""),
                            self.progress_of_task.get(task_id, ""))

    def names_roadmap(self, pointer_text: str) -> bool:
        pointer_path, _, pointer_anchor = pointer_text.strip("`").partition("#")
        found_path = Path(self.project.root_path, pointer_path).resolve()
        return pointer_anchor == OPEN_PACKAGES_ANCHOR and found_path == self.work_package.roadmap_path.resolve()


def read_prepared_work(work_package: WorkPackage, plan_program: str) -> PreparedWork:
    task_reader = TaskReader(work_package)
    tasks_of_requirement = work_package.tasks_of_requirement()
    recorded_ids = named_tasks(work_package.record_cell(), work_package.roadmap_project, work_package.project_id)
    named_ids = dict.fromkeys([*(task_id for task_ids in tasks_of_requirement.values() for task_id in task_ids), *recorded_ids])
    found_tasks = {task_id: task for task_id in named_ids if (task := task_reader.read_task(task_id))}
    for parent_id in {task.parent_id for task in found_tasks.values()} - found_tasks.keys() - {""}:
        if parent_task := task_reader.read_task(parent_id):  # the record does not hold it yet
            found_tasks[parent_id] = parent_task
    ordered_tasks = sorted(found_tasks.values(), key=lambda task: int(task.task_id[1:]))
    found_epics = [task for task in ordered_tasks if task.is_epic]
    epic = next(iter(found_epics), None)
    tasks = tuple(task for task in ordered_tasks if not task.is_epic)
    task_faults = [missing_requirement_text(requirement_name, task_ids)
                   for requirement_name, task_ids in tasks_of_requirement.items()
                   if not any(task.task_id in task_ids for task in tasks)]
    task_faults += [f"il preflight di {task.task_id} è da concludere" for task in tasks if not task.is_preflight_done]
    if epic is None and len(tasks) > 1:
        task_faults.append("manca l'epica che riunisce le task, e quindi il piano")
    if len(found_epics) > 1:
        task_faults.append(f"il lavoro ha più di un'epica: {', '.join(found_epic.task_id for found_epic in found_epics)}")
    if not tasks and not task_faults:
        task_faults.append("nessuna task")
    written_ids = [task.task_id for task in (*([epic] if epic else []), *tasks)]
    unrecorded_ids = tuple(task_id for task_id in written_ids if task_id not in recorded_ids)
    return PreparedWork(epic, tasks, tuple(task_faults), unrecorded_ids, plan_program, work_package.project_root)


def missing_requirement_text(requirement_name: str, task_ids: list[str]) -> str:
    if not task_ids:
        return f"{requirement_name} è senza una task"
    return (f"{requirement_name} è senza una task di questo lavoro: a {', '.join(task_ids)} manca il file, il puntatore alla "
            "roadmap o il numero del work package nella Description")


def questions_of_chats(work_package: WorkPackage, chat_ids: Set[str]) -> list[AwaitingEntry]:
    """The questions that these chats have written in the files of the work, and that wait for the human."""
    found_entries = task_question_entries(Project(work_package.project_id, work_package.project_root), FileReader())
    return [entry for entry in found_entries if entry.chat in chat_ids]
