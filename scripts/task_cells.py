"""The Task cells of a work package: the ones of its requirements, and the one of its record in the roadmap.

The preparation gives the tasks that realize each requirement, and this module writes their ids. An id is `T<n>` in the
project of the tasks and `<project>·T<n>` in another one. The ids already in a cell stay, and none is written twice. The
cell of the record also holds the ids of the requirements, from which a new launch reads the work: they stay too.

A roadmap with a change that nobody has committed is left as it is, because the change can be of another session.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from joint_commits import commit_together, wait_for_commits
from project_files import Project
from repository_file import FileChange, RepositoryFile
from requirement_file import with_row_cells
from work_package import (
    ID_COLUMN, ROADMAP_PATH, TASK_COLUMN, TASK_MENTION, InvalidWorkPackage, TableRow, WorkPackage, named_tasks,
    open_package, requirement_rows,
)

NO_TASK = re.compile(r"\bnessuna task\b", re.IGNORECASE)
COMMIT_WAIT_SECONDS = 60


@dataclass(frozen=True)
class RecordedCells:
    changed_paths: tuple[str, ...]
    is_roadmap_left: bool
    push_failures: tuple[str, ...]


def with_task_ids(cell_text: str, cell_project: str, task_ids: Sequence[str], task_project: str) -> str:
    """The cell with the ids that it does not hold yet: after its last task, or in the place of «nessuna task»."""
    present_ids = named_tasks(cell_text, cell_project, task_project)
    added_text = ", ".join(task_id if cell_project == task_project else f"{task_project}·{task_id}"
                           for task_id in task_ids if task_id not in present_ids)
    if not added_text:
        return cell_text
    if NO_TASK.search(cell_text):
        return NO_TASK.sub(added_text, cell_text, count=1)
    last_mention = next(reversed(list(TASK_MENTION.finditer(cell_text))), None)
    if last_mention is None:
        return "; ".join(filter(None, (added_text, cell_text)))
    if cell_text[last_mention.end():last_mention.end() + 1] in ("`", "]"):  # inside a link or a code the list would break it
        return f"{added_text}, {cell_text}"
    return f"{cell_text[:last_mention.end()]}, {added_text}{cell_text[last_mention.end():]}"


def task_cell(row: TableRow) -> str:
    if TASK_COLUMN not in row.cells:
        raise InvalidWorkPackage(f"the table has no column {TASK_COLUMN}: {', '.join(row.cells)}")
    return row.cells[TASK_COLUMN]


class TaskCells:
    def __init__(self, work_package: WorkPackage, requirements_of_task: dict[str, list[str]], epic_id: str = ""):
        self.work_package = work_package
        self.requirements_of_task = requirements_of_task
        self.epic_id = epic_id
        self.check_names()

    @property
    def written_ids(self) -> list[str]:
        return [*([self.epic_id] if self.epic_id else []), *self.requirements_of_task]

    def check_names(self) -> None:
        tasks_folder = Project(self.work_package.project_id, self.work_package.project_root).tasks_folder
        if missing_ids := [task_id for task_id in self.written_ids if not list(tasks_folder.glob(f"{task_id}-*.md"))]:
            raise InvalidWorkPackage(f"no task file in {tasks_folder}: {', '.join(missing_ids)}")
        given_names = {name for requirement_names in self.requirements_of_task.values() for name in requirement_names}
        if foreign_names := sorted(given_names - set(self.work_package.requirement_names)):
            raise InvalidWorkPackage(f"not a requirement of {self.work_package.package_name}: {', '.join(foreign_names)}")

    def record(self) -> RecordedCells:
        """Writes the cells, with one commit for each project, and pushes them."""
        changes_of_project = self.requirement_changes()
        roadmap_file = RepositoryFile(self.work_package.registered_roots[self.work_package.roadmap_project], str(ROADMAP_PATH))
        is_roadmap_clean = roadmap_file.reload_committed()
        if is_roadmap_clean:
            changes_of_project.setdefault(self.work_package.roadmap_project, []).append(self.record_change(roadmap_file))
        real_changes = {project_id: [change for change in file_changes if not change.is_empty]
                        for project_id, file_changes in changes_of_project.items()}
        real_changes = {project_id: file_changes for project_id, file_changes in real_changes.items() if file_changes}
        commit_together([(file_changes, self.commit_message()) for file_changes in real_changes.values()],
                        f"{self.commit_message()}: annullato")
        push_failures = [f"{project_id}: {reason}" for project_id, file_changes in real_changes.items()
                         if (reason := file_changes[0].changed_file.push_commit())]
        changed_paths = [f"{project_id}/{change.changed_file.relative_path}"
                         for project_id, file_changes in real_changes.items() for change in file_changes]
        return RecordedCells(tuple(changed_paths), not is_roadmap_clean, tuple(push_failures))

    def commit_message(self) -> str:
        task_names = ", ".join(f"{self.work_package.project_id}·{task_id}" for task_id in self.written_ids)
        return (f"architecture: celle Task del work package {self.work_package.package_number} di "
                f"{self.work_package.roadmap_project}, con {task_names}")

    def requirement_changes(self) -> dict[str, list[FileChange]]:
        if not any(self.requirements_of_task.values()):  # the files can be busy, and nothing has to change in them
            return {}
        found_files = []
        for file_path, requirements in self.work_package.requirements_by_file().items():
            project_id = requirements[0].project_id
            project_root = self.work_package.registered_roots[project_id]
            repository_file = RepositoryFile(project_root, str(file_path.relative_to(project_root)))
            found_files.append((project_id, repository_file, {found.requirement_id for found in requirements}))
        wait_for_commits([repository_file for _, repository_file, _ in found_files], COMMIT_WAIT_SECONDS)
        changes_of_project: dict[str, list[FileChange]] = {}
        for project_id, repository_file, requirement_ids in found_files:
            new_text = self.with_requirement_cells(repository_file.original_text, project_id, requirement_ids)
            changes_of_project.setdefault(project_id, []).append(FileChange(repository_file, new_text))
        return changes_of_project

    def with_requirement_cells(self, file_text: str, project_id: str, requirement_ids: set[str]) -> str:
        for row in list(requirement_rows(file_text)):  # a cell that changes does not move the lines
            requirement_id = row.cells[ID_COLUMN]
            if requirement_id not in requirement_ids:
                continue
            requirement_name = requirement_id if project_id == self.work_package.project_id else f"{project_id}·{requirement_id}"
            task_ids = [task_id for task_id, names in self.requirements_of_task.items() if requirement_name in names]
            new_cell = with_task_ids(task_cell(row), project_id, task_ids, self.work_package.project_id)
            if new_cell != task_cell(row):
                file_text = with_row_cells(file_text, row, {TASK_COLUMN: new_cell})
        return file_text

    def record_change(self, roadmap_file: RepositoryFile) -> FileChange:
        roadmap_text = roadmap_file.original_text
        package_row = open_package(roadmap_text, self.work_package.package_number)
        new_cell = with_task_ids(task_cell(package_row), self.work_package.roadmap_project, self.written_ids,
                                 self.work_package.project_id)
        if new_cell == task_cell(package_row):
            return FileChange(roadmap_file, roadmap_text)
        return FileChange(roadmap_file, with_row_cells(roadmap_text, package_row, {TASK_COLUMN: new_cell}))
