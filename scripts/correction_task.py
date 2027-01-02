"""The one task that corrects a rejected work: where it belongs, and what the files say of it.

Its description holds a phrase with the name of the work package, by which every job finds it. A task with the phrase that
was concluded before the rejection belongs to an earlier correction, and nobody opens it again.
"""

import os
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from assessed_work import AssessedWork
from package_states import OpenRecord, RecordReader
from project_commits import has_unpushed_commit
from project_files import FileReader, Project, read_text, section_lines
from record_tasks import EPIC_SIZE, TASK_FILE, RegisteredTasks, TaskReference, is_concluded_progress, list_progress
from repository_file import FormRefused, InvalidRequest, RepositoryFile, RequestChanged
from task_cells import TaskCells
from work_package import OPEN_PACKAGES_ANCHOR, InvalidWorkPackage, named_requirements

CORRECTION_PHRASE = "correzione del work package `{}`"
DESCRIPTION_TITLE = "Description"
DELIVERABLES_TITLE = "Deliverables Checklist"


@dataclass(frozen=True)
class CorrectionPlace:
    """The project in which the task is born, and the epic or the custom list that receives it. Without either of them
    `perimeter` is None, and the record of the roadmap names the task."""
    project: Project
    perimeter: TaskReference | None = None
    is_epic: bool = False


def correction_place(record: OpenRecord, registered_tasks: RegisteredTasks) -> CorrectionPlace:
    if perimeters := record.record_tasks.perimeters:
        perimeter = perimeters[-1].reference  # the inner ones come first, so the record itself names the last one
        is_epic = registered_tasks.documents[perimeter].size.startswith(EPIC_SIZE)
        return CorrectionPlace(registered_tasks.projects[perimeter.project_id], perimeter, is_epic)
    # `most_common` keeps the order of the record between projects with as many tasks
    [(project_id, _)] = Counter(member.reference.project_id for member in record.record_tasks.members).most_common(1)
    return CorrectionPlace(registered_tasks.projects[project_id])


@dataclass(frozen=True)
class CorrectionTask:
    reference: TaskReference
    file_path: Path
    file_text: str
    progress: str | None

    @property
    def is_concluded(self) -> bool:
        """A task that its list does not hold is not born yet: only the removal of a concluded one takes its file too."""
        return self.progress is not None and is_concluded_progress(self.progress)

    def names_in_deliverables(self, requirement_name: str) -> bool:
        deliverables_text = "\n".join(section_lines(self.file_text, DELIVERABLES_TITLE))
        named_ids, _ = named_requirements(deliverables_text, self.reference.project_id)
        return requirement_name in {f"{project_id}·R{number}" for project_id, number in named_ids}


class CorrectionTasks:
    """The tasks of this correction, read again at every question. `refused_names` are the requirements that the rejection
    names, each with a deliverable of its own."""

    def __init__(self, work: AssessedWork, loom_projects: Sequence[Project], refused_names: Sequence[str]):
        self.work = work
        self.loom_projects = list(loom_projects)
        self.refused_names = refused_names
        self.place = correction_place(work.record, RegisteredTasks(loom_projects, FileReader()))
        self.phrase = CORRECTION_PHRASE.format(work.package_name)
        self.earlier_names = {str(found.reference) for found in self.tasks_with_phrase()
                              if found.is_concluded and str(found.reference) in work.record.fact.tasks}

    def tasks_with_phrase(self) -> list[CorrectionTask]:
        project = self.place.project
        registered_tasks = RegisteredTasks(self.loom_projects, FileReader())
        found_tasks = []
        for file_path in sorted(project.tasks_folder.glob("T*.md")):
            name_match, file_text = TASK_FILE.fullmatch(file_path.name), read_text(file_path)
            if name_match and self.phrase in "\n".join(section_lines(file_text, DESCRIPTION_TITLE)):
                reference = TaskReference(project.project_name, name_match[1])
                found_tasks.append(CorrectionTask(reference, file_path, file_text,
                                                  registered_tasks.record_task(reference).progress))
        return found_tasks

    def current_tasks(self) -> list[CorrectionTask]:
        return [found for found in self.tasks_with_phrase() if str(found.reference) not in self.earlier_names]

    def current_record(self) -> OpenRecord:
        record = self.work.record
        return RecordReader(self.loom_projects, FileReader()).named_record(record.roadmap_project, record.package_number)

    def roadmap_pointer(self) -> str:
        """The field of the task that names the roadmap, from the root of the project of the task."""
        roadmap_path = os.path.relpath(self.work.work_package.roadmap_path, self.place.project.root_path.resolve())
        return f"{roadmap_path}#{OPEN_PACKAGES_ANCHOR}"

    def register(self) -> str:
        """Writes the only task in the record, when nothing else makes it one of the work. Returns why it could not."""
        found_tasks = self.current_tasks()
        if self.place.perimeter or len(found_tasks) != 1:
            return ""
        task_id, project = found_tasks[0].reference.task_id, self.place.project
        work_package = replace(self.work.work_package, project_id=project.project_name, project_root=project.root_path.resolve())
        try:
            recorded_cells = TaskCells(work_package, {task_id: []}).record()
        except (InvalidWorkPackage, InvalidRequest, RequestChanged, FormRefused, OSError) as error:
            return f"la cella Task del record non contiene {task_id}: {error}"
        if recorded_cells.is_roadmap_left:
            return f"la cella Task del record non contiene {task_id}, perché la roadmap ha modifiche non committate"
        return "; ".join(f"push non riuscito, {reason}" for reason in recorded_cells.push_failures)

    def faults(self) -> list[str]:
        """What keeps the correction from being concluded, in the words that the conversation and the human read."""
        found_tasks = self.current_tasks()
        if not found_tasks:
            return [f"in {self.place.project.project_name} nessuna task nuova contiene nella Description la frase «{self.phrase}»"]
        if len(found_tasks) > 1:
            task_names = ", ".join(found.reference.task_id for found in found_tasks)
            return [f"le task della correzione sono {len(found_tasks)}, e deve essercene una sola: {task_names}"]
        [found_task] = found_tasks
        task_id = found_task.reference.task_id
        return [
            *(f"{task_id} non ha un deliverable per {requirement_name}" for requirement_name in self.refused_names
              if not found_task.names_in_deliverables(requirement_name)),
            *([] if str(found_task.reference) in self.current_record().record_tasks.names
              else [f"{task_id} non è fra le task del lavoro: {self.missing_link()}"]),
            *([] if found_task.is_concluded else [f"{task_id} non è conclusa"]),
            *self.commit_faults(found_task),
        ]

    def missing_link(self) -> str:
        if self.place.perimeter is None:
            return "il comando non ha scritto la cella Task del record"
        task_id = self.place.perimeter.task_id
        return (f"il campo Parent Task non nomina l'epica {task_id}" if self.place.is_epic
                else f"la sezione Membri di {task_id} non la contiene")

    def commit_faults(self, found_task: CorrectionTask) -> list[str]:
        """What the files say counts when everybody can read it. The list can hold a change of another session, so only its
        committed text is read."""
        project_root = self.place.project.root_path
        task_file, list_file = (RepositoryFile(project_root, file_path.relative_to(project_root).as_posix())
                                for file_path in (found_task.file_path, self.place.project.list_path))
        task_id = found_task.reference.task_id
        if not task_file.reload_committed():
            return [f"{task_file.relative_path} ha modifiche non committate"]
        committed_progress = (list_progress(list_file.committed_text()) or {}).get(task_id)
        if found_task.is_concluded and (committed_progress is None or not is_concluded_progress(committed_progress)):
            return [f"la conclusione di {task_id} non è committata in {list_file.relative_path}"]
        has_remote = bool(task_file.run_git("remote").stdout.strip())
        return [f"un commit di {task_file.relative_path} non è sul remote"] if has_remote and has_unpushed_commit(task_file) else []
