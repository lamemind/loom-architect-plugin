"""The preparations that wait for the human: the ones ready to start and the ones that stopped.

The rule is in preparation_outcome.py, and the questions of a preparation are already entries of their own. A preparation
that stopped before it wrote a task has no entry, because there is no task to open: it is among the runs of the shuttle.
"""

import json
from pathlib import Path

from awaiting_entries import TASK_QUESTION, AwaitingEntry, instant_text
from awaiting_exclusions import AnsweringState
from preparation_jobs import PreparationRun
from preparation_outcome import PREPARED, PreparationState
from prepared_work import read_prepared_work
from project_files import FileReader, Project
from work_package import ROADMAP_PATH, InvalidWorkPackage, WorkPackage, load_work_package, open_package_numbers

START_COMMANDS_PATH = Path(__file__).resolve().parent.parent / "preparation" / "start-commands.json"


def start_command(task_id: str, is_epic: bool) -> str:
    command_templates = json.loads(START_COMMANDS_PATH.read_text(encoding="utf-8"))
    return command_templates["epic" if is_epic else "task"].format(task_id=task_id)


class AwaitingPreparations:
    """Every work package that has had a preparation, with the turns and the jobs read before the files."""

    def __init__(self, loom_projects: list[Project], answering_state: AnsweringState, found_entries: list[AwaitingEntry],
                 file_reader: FileReader) -> None:
        self.registered_roots = {loom_project.project_name: str(loom_project.root_path.resolve()) for loom_project in loom_projects}
        self.answering_state = answering_state
        self.asking_chats = {entry.chat for entry in found_entries if entry.kind == TASK_QUESTION}
        self.file_reader = file_reader

    def entries(self) -> list[AwaitingEntry]:
        package_entries = (self.package_entry(package_name, package_runs)
                           for package_name, package_runs in self.answering_state.preparations.items())
        return [entry for entry in package_entries if entry]

    def package_entry(self, package_name: str, package_runs: list[PreparationRun]) -> AwaitingEntry | None:
        if not self.is_open(package_name, package_runs[-1]):
            return None
        try:
            work_package = load_work_package(package_name, self.registered_roots)
            return self.state_entry(work_package, package_runs)
        except (InvalidWorkPackage, OSError, ValueError) as error:
            self.file_reader.report(f"{package_runs[-1].run_folder}#{package_name}", error)
            return None

    def is_open(self, package_name: str, last_run: PreparationRun) -> bool:
        """Whether the record is still open, in the projects that the command received."""
        roadmap_project, _, package_number = package_name.partition("/")
        if roadmap_project not in self.registered_roots or last_run.project_root not in self.registered_roots.values():
            return False
        roadmap_text = self.file_reader.read(Path(self.registered_roots[roadmap_project], ROADMAP_PATH)) or ""
        return package_number in open_package_numbers(roadmap_text)

    def state_entry(self, work_package: WorkPackage, package_runs: list[PreparationRun]) -> AwaitingEntry | None:
        last_run = package_runs[-1]
        has_open_question = any(package_run.chat_id in self.asking_chats for package_run in package_runs)
        prepared_work = read_prepared_work(work_package, last_run.plan_program)
        state = PreparationState(has_open_question, last_run.is_interrupted, prepared_work)
        subject = prepared_work.subject
        is_agent_working = work_package.package_name in self.answering_state.working_preparations
        if subject is None or not state.has_entry(is_agent_working):
            return None
        record_name = f"work package {work_package.package_number} di {work_package.roadmap_project}"
        if state.outcome == PREPARED:
            question = f"Pronta da avviare: {record_name}, con `{start_command(subject.task_id, subject.is_epic)}`"
        else:
            question = f"Preparazione ferma: {record_name}. Motivo: {'; '.join(state.missing_parts)}"
        return AwaitingEntry(
            kind=TASK_QUESTION, project=work_package.project_id, path=subject.relative_path, object_id=subject.task_id,
            question=question, waiting_since=instant_text(last_run.end_time), chat=last_run.chat_id)
