"""What an answer of the human changes, on an open work package that admits it, and how it is written.

Everything that can refuse the answer is checked before the first change: the files of other sessions, the hooks, the
program that concludes a task. Then the steps follow one order: the tasks are concluded, every project receives one
commit with its push, and the project of the roadmap is the last. Nothing is undone. Until the last commit the record
keeps its state, so the same answer is still admitted, and it writes only what is missing.

The closing of a work that has nothing to try is AUTOMATIC_CLOSING: it has the effects of «Funziona» without an answer.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field

from accepted_rejections import AcceptedRejection
from answer_texts import (
    AUTOMATIC_CLOSING, accepted_text, commit_message, conclusion_reason, proved_state, refusal_details, retry_text,
    waits_for_proof, without_quotes,
)
from assessment_cell import (
    NOT_WORKING, PASSED, REJECTED_ONCE, STOPPED_ASSESSMENT, AssessmentFact, current_fact, with_fact,
)
from installed_program import InstalledProgram, MissingProgram
from joint_commits import hook_refusal
from judgment_section import quoted
from package_refusals import last_refusal
from package_states import ACCEPT_ANSWER, NOT_WORKING_ANSWER, RETRY_ANSWER, STOP_ANSWER, WORKS_ANSWER, OpenRecord
from planned_changes import PlannedChanges
from project_files import Project
from record_tasks import RecordTask, is_concluded_progress, list_progress
from repository_file import FileChange, FormRefused, InvalidRequest, RepositoryFile, RequestChanged, commit_changes
from requirement_file import SATISFIED_STATE, STATE_COLUMN, requirement_cells, with_cells
from task_conclusion import ConclusionFailed, TaskConclusion, conclude_task
from work_package import (
    ROADMAP_PATH, InvalidWorkPackage, PackageRequirement, existing_requirements, named_requirements, open_package, plain_words,
)
from work_request import WORK_REQUESTS_PATH, parse_row, row_line, with_status

CLOSED_REQUEST = re.compile(r"\bChiude\s+([\w.-]+)·(RQ[1-9]\d*)\b")
DEFINITION_LINK = re.compile(r"\]\(([^)\s#]*architecture-definition-documents/[^)\s#]+)")
CLOSED_STATUSES = ("closed", "discarded")


class AnswerRefused(Exception):
    """The answer changes no file. The message says why, in Italian for the human."""


class AnswerInterrupted(Exception):
    """A step failed after the first one: the same answer, repeated, resumes from it."""


@dataclass
class AnswerReport:
    """What the answer has done, also when it is interrupted."""
    package_name: str
    answer: str
    commits: list[dict[str, str]] = field(default_factory=list)
    push_failures: list[dict[str, str]] = field(default_factory=list)
    conclusions: list[TaskConclusion] = field(default_factory=list)
    change_requests: list[str] = field(default_factory=list)
    definition_documents: list[str] = field(default_factory=list)

    def as_json(self) -> dict:
        return {"work_package": self.package_name, "answer": self.answer, "commits": self.commits,
                "push_failures": self.push_failures, "conclusions": [found.as_json() for found in self.conclusions],
                "change_requests": self.change_requests, "definition_documents": self.definition_documents}


class WorkAnswer:
    """`answer` is one that the state of the record admits, or AUTOMATIC_CLOSING: the caller checks it."""

    def __init__(self, record: OpenRecord, answer: str, human_words: str, loom_projects: list[Project],
                 conclude_program: InstalledProgram | None):
        self.record = record
        self.answer = answer
        self.human_words = human_words
        self.projects = {loom_project.project_name: loom_project for loom_project in loom_projects}
        self.project_roots = {project_id: loom_project.root_path.resolve() for project_id, loom_project in self.projects.items()}
        self.conclude_program = conclude_program
        self.planned_changes = PlannedChanges(self.project_roots)
        self.report = AnswerReport(record.package_name, answer)
        self.unpushed_projects: set[str] = set()

    def execute(self) -> AnswerReport:
        """AnswerRefused before the first change, AnswerInterrupted after it."""
        try:
            self.check_roadmap()
            self.plan_changes()
            tasks_to_conclude = self.tasks_to_conclude()
            self.check_program(tasks_to_conclude)
            self.check_hooks()
        except (InvalidRequest, InvalidWorkPackage, RequestChanged, MissingProgram, OSError, UnicodeDecodeError) as error:
            raise AnswerRefused(str(error)) from None
        try:
            self.conclude_tasks(tasks_to_conclude)
            self.write_projects()
        except (InvalidRequest, RequestChanged, FormRefused, OSError) as error:
            raise AnswerInterrupted(str(error)) from None
        return self.report

    # <editor-fold desc="The checks">
    @property
    def roadmap_project(self) -> str:
        return self.record.roadmap_project

    def check_roadmap(self) -> None:
        self.roadmap_file = RepositoryFile(self.project_roots[self.roadmap_project], str(ROADMAP_PATH))
        if not self.roadmap_file.reload_committed():
            raise AnswerRefused("la roadmap contiene modifiche non committate")
        if open_package(self.roadmap_file.original_text, self.record.package_number) != self.record.package_row:
            raise AnswerRefused("la roadmap è cambiata durante la lettura")

    def check_program(self, tasks_to_conclude: list[RecordTask]) -> None:
        if not tasks_to_conclude:
            return
        if self.conclude_program is None:
            task_names = ", ".join(str(found_task.reference) for found_task in tasks_to_conclude)
            raise AnswerRefused(f"la risposta deve concludere {task_names}, e serve l'opzione --conclude-program")
        self.conclude_program.program_path()

    def check_hooks(self) -> None:
        change_groups = [self.planned_changes.changes_of(project_id) for project_id in self.ordered_projects()]
        if refusal_text := hook_refusal(list(filter(None, change_groups))):
            raise AnswerRefused(f"un hook di git rifiuta i testi della risposta:\n{refusal_text}")
    # </editor-fold>

    # <editor-fold desc="The changes of each answer">
    def plan_changes(self) -> None:
        {
            WORKS_ANSWER: self.plan_closing, AUTOMATIC_CLOSING: self.plan_closing, STOP_ANSWER: self.plan_removal,
            NOT_WORKING_ANSWER: lambda: self.plan_fact(NOT_WORKING, quoted(self.human_words)),
            RETRY_ANSWER: self.plan_retry, ACCEPT_ANSWER: self.plan_acceptance,
        }[self.answer]()

    def plan_closing(self) -> None:
        for requirement in self.record_requirements():
            self.edit_requirement(requirement)
        for project_id, request_id in dict.fromkeys(CLOSED_REQUEST.findall(plain_words(self.record.package_row.record_text))):
            if project_id not in self.projects:
                raise AnswerRefused(f"il progetto di {project_id}·{request_id} non è nel registro")
            self.planned_changes.edit(project_id, WORK_REQUESTS_PATH,
                                      lambda file_text: with_closed_request(file_text, project_id, request_id))
        self.report.definition_documents = list(dict.fromkeys(DEFINITION_LINK.findall(self.record.package_row.record_text)))
        self.plan_removal()

    def record_requirements(self) -> list[PackageRequirement]:
        """Those that the record names; InvalidWorkPackage when one does not exist."""
        named_ids, ranged_ids = named_requirements(self.record.package_row.record_text, self.roadmap_project)
        return existing_requirements(named_ids, ranged_ids, self.project_roots)

    def requirement_state(self, requirement: PackageRequirement) -> str:
        return requirement_cells(requirement.file_path.read_text(encoding="utf-8"), requirement.requirement_id)[STATE_COLUMN]

    def edit_requirement(self, requirement: PackageRequirement) -> None:
        def with_proof(file_text: str) -> str:
            state_text = requirement_cells(file_text, requirement.requirement_id).get(STATE_COLUMN, "")
            if not waits_for_proof(state_text):
                return file_text
            return with_cells(file_text, requirement.requirement_id, {STATE_COLUMN: proved_state(state_text)})

        relative_path = requirement.file_path.relative_to(self.project_roots[requirement.project_id]).as_posix()
        self.planned_changes.edit(requirement.project_id, relative_path, with_proof)

    def plan_removal(self) -> None:
        self.edit_roadmap(lambda roadmap_text: without_record(roadmap_text, self.record.package_number))

    def plan_fact(self, outcome: str, fact_text: str) -> None:
        new_fact = current_fact(outcome, self.record.record_tasks.names, fact_text)
        self.edit_roadmap(lambda roadmap_text: with_fact(roadmap_text, self.record.package_number, new_fact))

    def edit_roadmap(self, edit_text: Callable[[str], str]) -> None:
        self.planned_changes.edit(self.roadmap_project, str(ROADMAP_PATH), edit_text)

    def plan_retry(self) -> None:
        """The work goes back to the phase that had stopped."""
        if self.record.fact.outcome == STOPPED_ASSESSMENT:
            self.edit_roadmap(lambda roadmap_text: with_fact(roadmap_text, self.record.package_number, None))
            return
        refusal = last_refusal(self.roadmap_file, self.record.package_number)
        self.plan_fact(REJECTED_ONCE, retry_text(self.human_words, refusal))

    def plan_acceptance(self) -> None:
        is_assessed = self.record.fact.outcome != STOPPED_ASSESSMENT
        refusal = last_refusal(self.roadmap_file, self.record.package_number) if is_assessed else None
        requirements = self.record_requirements()
        rejections = [AcceptedRejection(self.record, refusal, requirement)
                      for requirement in self.rejected_requirements(requirements, refusal)] if refusal else []
        for rejection in rejections:
            self.plan_change_request(rejection)
        names_to_try = [f"{requirement.project_id}·{requirement.requirement_id}" for requirement in requirements
                        if waits_for_proof(self.requirement_state(requirement))]
        rejected_names = [f"{rejection.requirement.project_id}·{rejection.requirement.requirement_id}" for rejection in rejections]
        self.plan_fact(PASSED, accepted_text(self.record.fact, refusal, rejected_names, names_to_try))

    def rejected_requirements(self, requirements: list[PackageRequirement], refusal: AssessmentFact) -> list[PackageRequirement]:
        """The requirements of the record that the refusal names, except one that is satisfied: a rejection can cite it."""
        named_ids, ranged_ids = named_requirements(without_quotes(refusal_details(refusal)), self.roadmap_project)
        refused_ids = {(project_id, f"R{number}") for project_id, number in named_ids | ranged_ids}
        return [requirement for requirement in requirements
                if (requirement.project_id, requirement.requirement_id) in refused_ids
                and not self.requirement_state(requirement).startswith(SATISFIED_STATE)]

    def plan_change_request(self, rejection: AcceptedRejection) -> None:
        project_id = rejection.requirement.project_id
        project_root = self.project_roots[project_id]
        request_path = rejection.request_path(project_root)
        self.planned_changes.edit(project_id, request_path,
                                  lambda file_text: file_text or rejection.request_text(project_root))
        self.report.change_requests.append(f"{project_id}/{request_path}")
    # </editor-fold>

    # <editor-fold desc="The steps">
    def tasks_to_conclude(self) -> list[RecordTask]:
        """A perimeter follows its members, which must be concluded before it."""
        members, perimeters = self.record.record_tasks.members, self.record.record_tasks.perimeters
        tasks_of_answer = {WORKS_ANSWER: perimeters, AUTOMATIC_CLOSING: perimeters, ACCEPT_ANSWER: members,
                           STOP_ANSWER: (*members, *perimeters)}
        return [found_task for found_task in tasks_of_answer.get(self.answer, ()) if self.needs_conclusion(found_task)]

    def needs_conclusion(self, found_task: RecordTask) -> bool:
        """Also when only the list in the working tree says that the task is concluded: a conclusion was interrupted before
        its commit."""
        list_file = self.list_file(found_task.reference.project_id)
        committed_progress = (list_progress(list_file.committed_text()) or {}).get(found_task.reference.task_id)
        return not found_task.is_concluded or not is_concluded_progress(committed_progress)

    def list_file(self, project_id: str) -> RepositoryFile:
        loom_project = self.projects[project_id]
        return RepositoryFile(self.project_roots[project_id], loom_project.list_path.relative_to(loom_project.root_path).as_posix())

    def conclude_tasks(self, tasks_to_conclude: list[RecordTask]) -> None:
        reason_text = conclusion_reason(self.answer, self.record.package_number, self.roadmap_project) if tasks_to_conclude else ""
        for found_task in tasks_to_conclude:
            project_id = found_task.reference.project_id
            try:
                conclusion = conclude_task(self.conclude_program, found_task.reference, self.project_roots[project_id], reason_text)
            except ConclusionFailed as error:
                if error.has_changed_files or self.report.conclusions:
                    raise AnswerInterrupted(str(error)) from None
                raise AnswerRefused(str(error)) from None
            self.report.conclusions.append(conclusion)
            if conclusion.commit:
                self.report.commits.append({"project": project_id, "commit": conclusion.commit})
            if not conclusion.is_pushed:
                self.unpushed_projects.add(project_id)

    def ordered_projects(self) -> list[str]:
        """Every project that the answer concerns, and the one of the roadmap at the end."""
        task_projects = [found_task.reference.project_id for found_task
                         in (*self.record.record_tasks.members, *self.record.record_tasks.perimeters)]
        other_projects = [project_id for project_id in (*task_projects, *self.planned_changes.project_ids(self.roadmap_project))
                          if project_id != self.roadmap_project]
        return [*dict.fromkeys(other_projects), self.roadmap_project]

    def write_projects(self) -> None:
        for project_id in self.ordered_projects():
            if file_changes := self.planned_changes.changes_of(project_id):
                self.commit_project(project_id, file_changes)
            self.push_project(project_id)

    def commit_project(self, project_id: str, file_changes: list[FileChange]) -> None:
        # the cell holds the words of every other answer, and after this one it is empty
        kept_nowhere = self.human_words if self.record.fact and self.record.fact.outcome == STOPPED_ASSESSMENT else ""
        message = commit_message(self.answer, self.record.package_number, self.roadmap_project, kept_nowhere)
        if refusal_text := commit_changes(file_changes, message):
            raise FormRefused(refusal_text)
        commit_id = file_changes[0].changed_file.run_checked_git("rev-parse", "--short", "HEAD")
        self.report.commits.append({"project": project_id, "commit": commit_id})

    def push_project(self, project_id: str) -> None:
        """Pushes what this answer has committed, and what an interrupted one had not pushed."""
        concerned_files = [*self.planned_changes.files_of(project_id), self.list_file(project_id)]
        main_file = concerned_files[0]
        if not main_file.run_git("remote").stdout.strip():
            return
        is_behind = project_id in self.unpushed_projects or any(map(has_unpushed_commit, concerned_files))
        if is_behind and (failure_reason := main_file.push_commit()):
            self.report.push_failures.append({"project": project_id, "reason": failure_reason})
    # </editor-fold>


def has_unpushed_commit(repository_file: RepositoryFile) -> bool:
    completed = repository_file.run_git("log", "-1", "--format=%h", "HEAD", "--not", "--remotes", "--",
                                        repository_file.relative_path)
    return bool(completed.stdout.strip())


def with_closed_request(file_text: str, project_id: str, request_id: str) -> str:
    """The Requests of a project with one of them closed. One that the human has discarded stays so."""
    request_line = row_line(file_text, request_id)
    if not request_line:
        raise InvalidRequest(f"il record chiude {project_id}·{request_id}, che non esiste")
    request_row = parse_row(request_line)
    if request_row.status in CLOSED_STATUSES:
        return file_text
    return with_status(file_text, request_id, "closed", request_row.outcome_text)


def without_record(roadmap_text: str, package_number: str) -> str:
    file_lines = roadmap_text.split("\n")
    del file_lines[open_package(roadmap_text, package_number).line_number]
    return "\n".join(file_lines)
