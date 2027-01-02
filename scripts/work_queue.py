"""What every open work package needs now, and who does it: a job of the shuttle, or this command by itself.

The state of the work says the phase (package_states.py), the fact of its cell Assessment and the executions of the shuttle
say which job follows. The command writes alone what needs no model: the closing of a work that has nothing to try, and the
fact of a job that ended before it could write it.
"""

from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

from answer_texts import AUTOMATIC_CLOSING
from assessed_work import read_record
from assessment_cell import FAILED_ONCE, OUTCOMES, AssessmentFact
from assessment_outcome import UNWRITTEN_OUTCOME
from assessment_record import AssessmentRecord, WorkChanged
from assessment_run import JOB_TIMEOUT_SECONDS, WRITING_FAULTS
from assessment_texts import stopped_correction_text
from correction_progress import CORRECTED_OUTCOME
from correction_run import MAX_FAILED_JOBS
from correction_task import correction_place
from delivery_job import DELIVERY_LANE, PREVIOUS_RUN_OPTION, DeliveryOptions
from delivery_queue import SECOND_JOB_DELAY_SECONDS, NoJobNeeded
from installed_program import InstalledProgram
from job_queue import WrongUsage, slug_text, utc_stamp, write_job
from orchestrator_states import open_orchestrator
from package_states import ASSESSING, CLOSING, CORRECTING, OpenRecord, RecordReader
from project_files import FileReader, Project
from refused_closing import report_refused_closing
from repository_file import RepositoryFile
from work_answer import AnswerInterrupted, AnswerRefused, WorkAnswer
from work_executions import ASSESS_COMMAND, CORRECT_COMMAND, WORK_SCRIPT, ShuttleWorks, WorkExecution
from work_package import ROADMAP_PATH, InvalidWorkPackage, load_work_package

JOB_LABELS = {ASSESS_COMMAND: "assessment", CORRECT_COMMAND: "correzione"}
REJECTED_STATUS = "rejected"
# A report that another session keeps from being written costs no model, but each job counts for the limit of the lane.
WRITING_DELAY_SECONDS = 600
MAX_UNWRITTEN_JOBS = 6


class NextJob(NamedTuple):
    job_command: str
    previous_run: str = ""

    @property
    def description(self) -> str:
        job_label = "assessment" if self.job_command == ASSESS_COMMAND else "correction"
        return f"{job_label}, after {self.previous_run}" if self.previous_run else job_label


class DelayedJob(NoJobNeeded):
    """The job starts later by itself, or at once when somebody names the work."""

    def __init__(self, reason: str, found_job: NextJob):
        super().__init__(reason)
        self.found_job = found_job


class LostFact(NamedTuple):
    """What the last job could not write in the roadmap."""
    execution: WorkExecution
    fact_text: str


def delayed_job(found_job: NextJob, reason: str, start_time: float) -> NextJob:
    """The job, or DelayedJob before its time."""
    if datetime.now().timestamp() < start_time:
        raise DelayedJob(f"{reason}, and the next job starts after {datetime.fromtimestamp(start_time):%H:%M}", found_job)
    return found_job


# <editor-fold desc="The Assessment">
def next_assessment(record: OpenRecord, executions: list[WorkExecution]) -> NextJob | LostFact:
    """The job of a work to assess, from the ended ones. NoJobNeeded when none must start now."""
    last_execution = executions[-1] if executions else None
    if last_execution is None or has_left_its_fact(last_execution, record):
        return assessment_after_fact(record.fact if record.is_fact_current else None, last_execution)
    run_id = last_execution.run_id
    if last_execution.status == REJECTED_STATUS:  # the same job would be rejected again, at every activation
        raise DelayedJob(f"the shuttle rejected its job {run_id}: {last_execution.failure_reason}", NextJob(ASSESS_COMMAND))
    if last_execution.holds_report:
        if unwritten_count(executions) >= MAX_UNWRITTEN_JOBS:
            return LostFact(last_execution, last_execution.failure_reason)
        return delayed_job(NextJob(ASSESS_COMMAND, run_id), f"the report of {run_id} is not written yet",
                           last_execution.end_time + WRITING_DELAY_SECONDS)
    if last_execution.was_stopped_by_fault or last_execution.outcome == UNWRITTEN_OUTCOME:
        return LostFact(last_execution, last_execution.failure_reason)
    return NextJob(ASSESS_COMMAND)  # interrupted by the kill switch or by a restart, or the work changed meanwhile


def assessment_after_fact(fact: AssessmentFact | None, last_execution: WorkExecution | None) -> NextJob:
    if fact is None or fact.outcome != FAILED_ONCE:
        return NextJob(ASSESS_COMMAND)
    has_report = last_execution is not None and last_execution.holds_report
    second_job = NextJob(ASSESS_COMMAND, last_execution.run_id if has_report else "")
    return delayed_job(second_job, "its Assessment failed", fact.time + SECOND_JOB_DELAY_SECONDS)


def has_left_its_fact(execution: WorkExecution, record: OpenRecord) -> bool:
    """Whether nothing of the execution is missing in the roadmap: it has written its fact, a later one followed, or it
    concerned other tasks."""
    judged_tasks = execution.reached.get("tasks")
    return (execution.outcome in OUTCOMES
            or (record.fact is not None and record.fact.time >= execution.end_time)
            or bool(judged_tasks and set(judged_tasks) != set(record.record_tasks.names)))


def unwritten_count(executions: list[WorkExecution]) -> int:
    """How many of the last jobs, in a row, have tried to write the same report."""
    session_id, found_count = executions[-1].reached.get("session"), 0
    for execution in reversed(executions):
        if execution.outcome != UNWRITTEN_OUTCOME or execution.reached.get("session") != session_id:
            break
        found_count += 1
    return found_count
# </editor-fold>


def next_correction(record: OpenRecord, shuttle_works: ShuttleWorks) -> NextJob | LostFact:
    """The job of a work to correct. Only the executions after the rejection count."""
    every_execution = shuttle_works.ended(CORRECT_COMMAND, record.package_name)
    executions = shuttle_works.corrections_since(record.package_name, record.fact.time)
    is_resumed = bool(every_execution) and every_execution[-1].outcome != CORRECTED_OUTCOME
    found_job = NextJob(CORRECT_COMMAND, every_execution[-1].run_id if is_resumed else "")
    if not executions:
        return found_job
    last_execution = executions[-1]
    if last_execution.status == REJECTED_STATUS:
        raise DelayedJob(f"the shuttle rejected its job {last_execution.run_id}: {last_execution.failure_reason}", found_job)
    if last_execution.outcome == CORRECTED_OUTCOME:
        raise NoJobNeeded("its correction is concluded, and other tasks of the work are open")
    failures = [execution for execution in executions if execution.has_failed]
    if stop_text := last_execution.reached.get("stop_text"):
        return LostFact(last_execution, stop_text)
    if len(failures) >= MAX_FAILED_JOBS:
        return LostFact(last_execution, stopped_correction_text(
            failures[-1].failure_reason, is_question=False, task_name=last_execution.reached.get("task", "")))
    if last_execution.has_failed:
        return delayed_job(found_job, f"{last_execution.run_id} failed", last_execution.end_time + SECOND_JOB_DELAY_SECONDS)
    return found_job


class WorkQueue:
    """At most one work for each activation is written by the command: the other ones wait for the next one."""

    def __init__(self, projects: dict[str, str], shuttle_home: Path, options: DeliveryOptions,
                 conclude_program: InstalledProgram | None, is_dry_run: bool):
        self.projects = projects
        self.shuttle_home = shuttle_home
        self.options = options
        self.conclude_program = conclude_program
        self.is_dry_run = is_dry_run
        self.loom_projects = [Project(project_id, Path(project_root)) for project_id, project_root in projects.items()]
        self.file_reader = FileReader()
        self.record_reader = RecordReader(self.loom_projects, self.file_reader)
        self.has_written = False

    def advance_every_work(self) -> int:
        """Returns how many jobs it wrote. What a work waits for is in the output."""
        found_records = list(self.record_reader.every_record())
        for unreadable in self.file_reader.unreadable_files():
            print(f"  unreadable  {unreadable['path']}: {unreadable['reason']}")
        shuttle_works = ShuttleWorks(self.shuttle_home)
        return sum(self.advance_waiting(record, shuttle_works) for record in found_records if record.state in self.phases)

    def advance_waiting(self, record: OpenRecord, shuttle_works: ShuttleWorks) -> bool:
        try:
            return self.advance_work(record, shuttle_works)
        except (NoJobNeeded, InvalidWorkPackage, WorkChanged, AnswerRefused, AnswerInterrupted, *WRITING_FAULTS) as error:
            print(f"  left out  {record.package_name}: {error}")
            return False

    def advance_named(self, package_name: str) -> int:
        """Starts at once also what would wait for its time. WrongUsage when the work needs nothing now."""
        try:
            record = read_record(package_name, self.projects)
            if record.state not in self.phases:
                raise NoJobNeeded(f"its state is {record.state}")
            shuttle_works = ShuttleWorks(self.shuttle_home)
            try:
                return int(self.advance_work(record, shuttle_works))
            except DelayedJob as delayed:
                self.write_work_job(record, delayed.found_job)
                return 1
        except (NoJobNeeded, InvalidWorkPackage, WorkChanged, AnswerRefused) as error:
            raise WrongUsage(f"{package_name}: {error}") from None

    @property
    def phases(self) -> dict[str, Callable[[OpenRecord, ShuttleWorks], NextJob | LostFact | None]]:
        """What follows in every state in which the next step is not up to the human, or to whoever does the tasks."""
        return {
            ASSESSING: lambda record, works: next_assessment(record, works.ended(ASSESS_COMMAND, record.package_name)),
            CORRECTING: next_correction, CLOSING: lambda record, works: None}

    def advance_work(self, record: OpenRecord, shuttle_works: ShuttleWorks) -> bool:
        """Whether it wrote a job."""
        if shuttle_works.is_busy(record.package_name):
            raise NoJobNeeded("its job is already in the queue or running")
        found_step = self.phases[record.state](record, shuttle_works)
        if isinstance(found_step, NextJob):
            self.write_work_job(record, found_step)
            return True
        self.write_alone(record, found_step)
        return False

    # <editor-fold desc="The jobs">
    def write_work_job(self, record: OpenRecord, found_job: NextJob) -> None:
        job_root = self.correction_root(record) if found_job.job_command == CORRECT_COMMAND else self.assessment_root(record)
        print(f"  {record.package_name}: {found_job.description}")
        if self.is_dry_run:
            return
        job_arguments = (self.options.command_arguments() if found_job.job_command == CORRECT_COMMAND
                         else self.options.registry_arguments())
        previous_arguments = [PREVIOUS_RUN_OPTION, found_job.previous_run] if found_job.previous_run else []
        job_name = f"{utc_stamp()}-{found_job.job_command}-{slug_text(record.package_name)}"
        write_job(self.shuttle_home / "queue", job_name, {
            "kind": "command",
            "lane": DELIVERY_LANE,
            "cwd": str(job_root),
            "timeout_seconds": JOB_TIMEOUT_SECONDS,
            "command": [str(WORK_SCRIPT), found_job.job_command, *job_arguments, *previous_arguments, record.package_name],
            "label": f"{JOB_LABELS[found_job.job_command]} · {record.package_name}",
        })

    def assessment_root(self, record: OpenRecord) -> Path:
        """A record with a requirement that does not exist has its job too, which writes the reason in the roadmap."""
        try:
            return load_work_package(record.package_name, self.projects).project_root
        except InvalidWorkPackage:
            return Path(self.projects[record.roadmap_project]).resolve()

    def correction_root(self, record: OpenRecord) -> Path:
        """NoJobNeeded with an orchestrator open: a job that only finds it would use up the daily limit of the lane."""
        project = correction_place(record, self.record_reader.registered_tasks).project
        if orchestrator_name := open_orchestrator(project.project_name, self.projects, Path(self.options.states_path)):
            raise NoJobNeeded(f"the orchestrator of {orchestrator_name} has open work in {project.project_name}")
        return project.root_path.resolve()
    # </editor-fold>

    # <editor-fold desc="What the command writes alone">
    def write_alone(self, record: OpenRecord, lost_fact: LostFact | None) -> None:
        """The fact of a job that could not write it or, without one, the closing of the work."""
        if self.has_written:
            raise NoJobNeeded("the next activation writes it in the roadmap")
        roadmap_file = RepositoryFile(Path(self.projects[record.roadmap_project]).resolve(), str(ROADMAP_PATH))
        if not roadmap_file.reload_committed():
            raise NoJobNeeded("the roadmap has uncommitted changes")
        if self.is_dry_run:
            print(f"  {record.package_name}: {f'the fact of {lost_fact.execution.run_id}' if lost_fact else 'closing'}")
        elif lost_fact:
            self.write_lost_fact(record, lost_fact)
        else:
            self.close_work(record)
        self.has_written = True

    def write_lost_fact(self, record: OpenRecord, lost_fact: LostFact) -> None:
        execution, assessment_record = lost_fact.execution, AssessmentRecord(record.package_name, self.projects)
        writing_report = (assessment_record.write_failure(lost_fact.fact_text) if execution.job_command == ASSESS_COMMAND
                          else assessment_record.write_stopped_correction(lost_fact.fact_text))
        execution.note_outcome(writing_report.outcome)  # an answer of the human can empty the cell
        print("  ".join([f"  {record.package_name}: {writing_report.outcome}, for {execution.run_id}",
                         *(f"not pushed: {push_failure}" for push_failure in writing_report.push_failures)]))

    def close_work(self, record: OpenRecord) -> None:
        work_answer = WorkAnswer(record, AUTOMATIC_CLOSING, "", self.loom_projects, self.conclude_program)
        try:
            report = work_answer.execute()
        except (AnswerRefused, AnswerInterrupted) as refusal:
            # after an interruption the next activation resumes the closing from the step that is missing
            self.has_written = isinstance(refusal, AnswerInterrupted)
            self.report_refusal(record, str(refusal))
            raise
        commit_names = ", ".join(f"{commit['commit']} of {commit['project']}" for commit in report.commits)
        print("  ".join([f"  {record.package_name}: closed, with {commit_names}",
                         *(f"not pushed: {failure['project']}: {failure['reason']}" for failure in report.push_failures)]))

    def report_refusal(self, record: OpenRecord, refusal_text: str) -> None:
        """A change request that cannot be written does not hide why the closing was refused."""
        try:
            report_refused_closing(record, refusal_text, Path(self.projects[record.roadmap_project]).resolve())
        except WRITING_FAULTS as error:
            print(f"  {record.package_name}: change request not written: {error}")
    # </editor-fold>
