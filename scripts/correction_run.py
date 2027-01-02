"""One job that corrects a rejected work: whether it can start, the conversation, the check of what it has concluded, and
what a correction that stops leaves in the roadmap.

Two failed jobs after the same rejection stop the correction, and so does a question of the conversation. A concluded
correction writes nothing in the cell Assessment: with another task, its fact no longer concerns the work, which goes back
to be assessed. That happens also when the command finds a fault in a task that is already concluded, for example a commit
that is not pushed: the Assessment proves the published version, and rejects it.
"""

from collections.abc import Callable
from pathlib import Path

from activity_models import activity_setting
from assessed_work import AssessedWork, read_record, read_work
from assessment_cell import REJECTED_ONCE, REJECTED_TWICE, STOPPED_CORRECTION
from assessment_record import AssessmentRecord, WorkChanged
from assessment_run import JOB_TIMEOUT_SECONDS, MAX_REASON_LENGTH, WRITING_FAULTS
from assessment_texts import stopped_correction_text
from conversation import ConversationError
from correction_agent import FAILED, STOPPED, CorrectionAgent, CorrectionAssignment, CorrectionReport
from correction_progress import (
    CORRECTED_OUTCOME, FAILED_OUTCOME, INTERRUPTED_OUTCOME, SKIPPED_OUTCOME, UNWRITTEN_OUTCOME, WAITING_OUTCOME,
    CorrectionProgress, read_progress,
)
from correction_task import CorrectionTasks
from delivery_check import DeliveryCheck
from delivery_conversation import WRITING_PERMISSION_MODE, EarlierWork
from delivery_job import DeliveryOptions
from job_processes import time_limit
from job_queue import project_permission_mode, write_spent_tokens
from judgment_conversations import single_line
from orchestrator_states import open_orchestrator
from own_changes import OwnChanges
from package_refusals import refused_requirements
from package_states import CORRECTING, OpenRecord
from project_files import Project
from repository_file import InvalidRequest
from work_executions import ASSESS_COMMAND, CORRECT_COMMAND, ShuttleWorks, WorkExecution
from work_package import InvalidWorkPackage
from work_tree import WorkTree

CORRECTION_ACTIVITY = "work-correction"
MAX_FAILED_JOBS = 2
# What follows the work can wait for the commits of another session.
WORK_LIMIT_SECONDS = JOB_TIMEOUT_SECONDS - 1800
MAX_LATER_COMMITS = 50
JOB_FAULTS = (ConversationError, InvalidWorkPackage, *WRITING_FAULTS)


class CorrectionFailed(Exception):
    """The task is not concluded, and another job can try again. The message says why."""


class CorrectionStopped(Exception):
    """The correction needs the human. The message is the question, or the action that is theirs."""


class CorrectionRun:
    """`previous_run` is the folder of the last job on the same work, which this one resumes, if there is one."""

    def __init__(self, package_name: str, projects: dict[str, str], options: DeliveryOptions, run_folder: Path,
                 previous_run: Path | None):
        self.package_name = package_name
        self.projects = projects
        self.options = options
        self.run_folder = run_folder
        self.previous_execution = WorkExecution(previous_run, CORRECT_COMMAND) if previous_run else None
        earlier_progress = read_progress(previous_run) if previous_run else None
        self.progress = earlier_progress.following() if earlier_progress else CorrectionProgress(package_name)
        self.loom_projects = [Project(project_id, Path(project_root)) for project_id, project_root in projects.items()]

    def execute(self) -> str:
        """Works, and returns the last line of the output. A fault is recorded as a failed job and raised again."""
        self.progress.save(self.run_folder)
        try:
            record = read_record(self.package_name, self.projects)
        except InvalidWorkPackage as error:
            return self.conclude(SKIPPED_OUTCOME, str(error))
        if record.state != CORRECTING:
            return self.conclude(SKIPPED_OUTCOME, f"its state is {record.state}")
        return self.with_recorded_faults(record, lambda: self.correct(record))

    def with_recorded_faults(self, record: OpenRecord, correcting_step: Callable[[], str]) -> str:
        try:
            return correcting_step()
        except CorrectionStopped as stop:
            return self.conclude_stop(str(stop), is_question=True)
        except CorrectionFailed as error:
            return self.conclude_failure(record, str(error))
        except JOB_FAULTS as error:
            print(self.conclude_failure(record, str(error)))
            raise
        except SystemExit:
            self.conclude(INTERRUPTED_OUTCOME, "a signal stopped the job")
            raise

    def correct(self, record: OpenRecord) -> str:
        work = read_work(record, self.projects)
        refused_places = refused_requirements(record.fact, work.work_package.requirements, record.roadmap_project)
        refused_names = [f"{place.project_id}·{place.requirement_id}" for place in refused_places]
        tasks = CorrectionTasks(work, self.loom_projects, refused_names)
        project_id, project_root = tasks.place.project.project_name, tasks.place.project.root_path.resolve()
        if orchestrator_name := open_orchestrator(project_id, self.projects, Path(self.options.states_path)):
            return self.conclude(WAITING_OUTCOME, f"the orchestrator of {orchestrator_name} has open work in {project_id}")
        permission_mode = project_permission_mode(project_root, self.options.settings_path)
        if permission_mode != WRITING_PERMISSION_MODE:  # another job would find the same mode
            raise CorrectionStopped(f"Il progetto {project_id} ha il permission mode {permission_mode}, e la correzione "
                                    f"automatica richiede {WRITING_PERMISSION_MODE}.")
        if not self.is_already_concluded(tasks):
            WorkCorrection(self, work, tasks, refused_names).execute()
        [concluded_task] = tasks.current_tasks()
        self.progress.task, self.progress.patches = str(concluded_task.reference), []
        return self.conclude(CORRECTED_OUTCOME, "", f"{concluded_task.reference}  {self.progress.version or 'no version'}")

    @staticmethod
    def is_already_concluded(tasks: CorrectionTasks) -> bool:
        """A job can conclude the task and not write it in the record: this one needs no conversation."""
        found_tasks = tasks.current_tasks()
        if len(found_tasks) != 1 or not found_tasks[0].is_concluded:
            return False
        if registration_fault := tasks.register():
            raise CorrectionFailed(registration_fault)
        return not tasks.faults()

    # <editor-fold desc="The outcome">
    def conclude(self, outcome: str, reason: str, details: str = "") -> str:
        self.progress.outcome = outcome
        self.progress.reason = single_line(reason)
        self.progress.save(self.run_folder)
        return "  ".join(filter(None, (f"{outcome}  {self.package_name}", self.progress.reason, details)))

    def conclude_failure(self, record: OpenRecord, failure_reason: str) -> str:
        failure_reason = single_line(failure_reason)[:MAX_REASON_LENGTH]
        last_line = self.conclude(FAILED_OUTCOME, failure_reason)
        earlier_failures = [execution for execution in self.shuttle_works().corrections_since(
            self.package_name, record.fact.instant) if execution.has_failed]
        if len(earlier_failures) + 1 < MAX_FAILED_JOBS:
            return last_line
        return self.conclude_stop(failure_reason, is_question=False)

    def conclude_stop(self, reason: str, is_question: bool) -> str:
        """A stop that cannot be written stays in the progress, for the command that enqueues the jobs."""
        reason = single_line(reason)[:MAX_REASON_LENGTH]
        self.progress.stop_text = stopped_correction_text(reason, is_question, self.progress.task)
        try:
            writing_report = AssessmentRecord(self.package_name, self.projects).write_stopped_correction(self.progress.stop_text)
        except WorkChanged as error:
            return self.conclude(FAILED_OUTCOME, reason, f"the stop is not written: {error}")
        except WRITING_FAULTS as error:
            return self.conclude(UNWRITTEN_OUTCOME, reason, f"the stop is not in the roadmap: {error}")
        return self.conclude(STOPPED_CORRECTION, reason, "  ".join(
            f"not pushed: {push_failure}" for push_failure in writing_report.push_failures))

    def shuttle_works(self) -> ShuttleWorks:
        return ShuttleWorks(self.run_folder.parent.parent)
    # </editor-fold>

    def proof_path(self, record: OpenRecord) -> Path | None:
        """The checks of the Assessment that has rejected these tasks, when its execution is still there."""
        rejecting_executions = [
            execution for execution in self.shuttle_works().ended(ASSESS_COMMAND, self.package_name)
            if execution.outcome in (REJECTED_ONCE, REJECTED_TWICE)
            and set(execution.reached.get("tasks", ())) == set(record.fact.tasks)]
        return rejecting_executions[-1].reached_path if rejecting_executions else None


class WorkCorrection:
    """The conversation on one task, with what it changes. Whatever ends it before the conclusion, a signal too, undoes the
    changes that it has not committed: half a work would stop the other sessions."""

    def __init__(self, correction_run: CorrectionRun, work: AssessedWork, tasks: CorrectionTasks, refused_names: list[str]):
        self.run_folder = correction_run.run_folder
        self.progress = correction_run.progress
        self.previous_execution = correction_run.previous_execution
        self.tasks = tasks
        project_root = tasks.place.project.root_path.resolve()
        self.work_tree = WorkTree(project_root, *work.project_roots.values())
        setting = activity_setting(CORRECTION_ACTIVITY, correction_run.options.user_file)
        self.agent = CorrectionAgent(work, project_root, self.run_folder.parent, setting)
        head_commits = self.work_tree.head_commits()
        self.own_changes = OwnChanges(self.work_tree, self.agent.session_id, head_commits)
        self.assignment = CorrectionAssignment(
            work, tasks, refused_names, tuple(self.own_changes.contents_before), correction_run.proof_path(work.record),
            self.earlier_work())
        self.progress.base_commits = {**head_commits, **self.progress.base_commits}
        self.progress.session = self.agent.session_id
        self.progress.save(self.run_folder)
        self.delivery_check = DeliveryCheck(self.work_tree, self.progress.base_commits)

    def earlier_work(self) -> EarlierWork | None:
        if self.previous_execution is None:
            return None
        base_commits = self.progress.base_commits
        later_commits = [
            f"`{commit_line}`, in `{repository.project_root}`" for repository in self.work_tree.repositories
            if (base_commit := base_commits.get(str(repository.project_root)))
            for commit_line in repository.commits_since(base_commit)[-MAX_LATER_COMMITS:]]
        patch_paths = tuple(filter(Path.is_file, map(Path, self.progress.patches)))
        return EarlierWork(self.previous_execution.failure_reason, patch_paths, (), tuple(later_commits), is_pushed=False)

    def execute(self) -> None:
        """CorrectionStopped or CorrectionFailed when the task is not concluded."""
        print(f"conversation {self.agent.session_id}  {self.agent.setting.model} {self.agent.setting.effort}")
        try:
            with time_limit(WORK_LIMIT_SECONDS, CorrectionFailed):
                self.conclude_task()
        except BaseException:
            self.undo_changes()
            raise
        finally:
            write_spent_tokens(str(self.run_folder), self.agent.spent_tokens)

    def conclude_task(self) -> None:
        self.agent.correct_work(self.assignment)
        if not (faults := self.remaining_faults()):
            return
        fault_lines = "\n".join(f"- {fault_text}" for fault_text in faults)
        print(f"back to the conversation:\n{fault_lines}")
        self.agent.complete_work(fault_lines)
        if faults := self.remaining_faults():
            raise CorrectionFailed("; ".join(faults))

    def remaining_faults(self) -> list[str]:
        """What is missing after a turn of the conversation, as the files and git say."""
        self.own_changes.read_contents()
        report = self.agent.report_work()
        self.own_changes.add_reported(report.changed_files)
        print(f"{report.outcome}: {report.summary}")
        self.note_task()
        registration_fault = self.tasks.register()
        if report.outcome == STOPPED:
            raise CorrectionStopped(report.reason or report.summary)
        if report.outcome == FAILED:
            raise CorrectionFailed(report.reason or report.summary)
        if registration_fault:  # the conversation does not write the roadmap
            raise CorrectionFailed(registration_fault)
        return [*self.tasks.faults(), *self.delivery_faults(report)]

    def note_task(self) -> None:
        self.progress.task = ", ".join(str(found.reference) for found in self.tasks.current_tasks())
        self.progress.save(self.run_folder)

    def delivery_faults(self, report: CorrectionReport) -> list[str]:
        checked_delivery = self.delivery_check.check(report.delivery)
        if checked_delivery.is_published:
            self.progress.version = report.delivery.version
        uncommitted_paths = self.own_changes.uncommitted_paths(Path(commit.repository) for commit in checked_delivery.commits)
        return [*checked_delivery.faults,
                *([f"modifiche non committate: {', '.join(map(str, uncommitted_paths))}"] if uncommitted_paths else [])]

    def undo_changes(self) -> None:
        """What cannot be undone stays in the output: a second error must not hide the one that ended the work."""
        try:
            undone_changes = self.own_changes.undo(self.run_folder)
        except (InvalidRequest, OSError) as error:
            print(f"the changes of the conversation are not undone: {error}")
            return
        if undone_changes.patch_paths:
            self.progress.patches = list(map(str, undone_changes.patch_paths))
            self.progress.save(self.run_folder)
        for note_text in undone_changes.notes():
            print(note_text)
