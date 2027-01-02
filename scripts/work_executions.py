"""The executions of the shuttle on a rejected or concluded work: its Assessments and its corrections.

The state of an execution comes from the shuttle, and what the job has reached from the file that the job has left. The two
can differ: the shuttle can stop a job that has recorded nothing about its own end.
"""

import json
from dataclasses import dataclass
from datetime import datetime
from functools import cached_property
from pathlib import Path

from assessment_outcome import CHANGED_OUTCOME, INTERRUPTED_OUTCOME, OUTCOME_FILE, RUNNING_OUTCOME
from correction_progress import FAILED_OUTCOME, PROGRESS_FILE, STARTED_OUTCOME
from delivery_executions import FAILED_STATUSES, RUNNING_STATUS, held_jobs
from job_queue import read_json_object, request_of_job

WORK_SCRIPT = Path(__file__).resolve().parent / "assess-work.py"
ASSESS_COMMAND = "assess"
CORRECT_COMMAND = "correct"
REACHED_FILES = {ASSESS_COMMAND: OUTCOME_FILE, CORRECT_COMMAND: PROGRESS_FILE}
UNFINISHED_OUTCOMES = ("", RUNNING_OUTCOME, STARTED_OUTCOME, INTERRUPTED_OUTCOME)


@dataclass(frozen=True)
class JobKey:
    """What a job does, and on which work package."""
    job_command: str
    package_name: str


def key_of_job(job: dict) -> JobKey | None:
    """None for a job that neither assesses nor corrects a work."""
    for job_command in REACHED_FILES:
        if found_request := request_of_job(job, WORK_SCRIPT.name, job_command):
            return JobKey(job_command, found_request[1])
    return None


@dataclass(frozen=True)
class WorkExecution:
    run_folder: Path
    job_command: str

    @property
    def run_id(self) -> str:
        return self.run_folder.name

    @cached_property
    def run_state(self) -> dict:
        return read_json_object(self.run_folder / "run.json")

    @property
    def reached_path(self) -> Path:
        return self.run_folder / REACHED_FILES[self.job_command]

    @cached_property
    def reached(self) -> dict:
        """What the job has left; empty when it ended before it could write anything."""
        return read_json_object(self.reached_path)

    @property
    def status(self) -> str:
        """The shuttle moves the job before it writes the state, so a job without a state is starting."""
        return self.run_state.get("status") or RUNNING_STATUS

    @property
    def outcome(self) -> str:
        return self.reached.get("outcome", "")

    @property
    def was_stopped_by_fault(self) -> bool:
        return self.status in FAILED_STATUSES

    @property
    def has_failed(self) -> bool:
        return self.was_stopped_by_fault or self.outcome == FAILED_OUTCOME

    @property
    def holds_report(self) -> bool:
        """Whether an Assessment has left a report that another job can write in the projects."""
        return bool(self.reached.get("report")) and self.outcome != CHANGED_OUTCOME

    @property
    def failure_reason(self) -> str:
        """The one of the job, when it could say how it ended."""
        own_reason = "" if self.outcome in UNFINISHED_OUTCOMES else self.reached.get("reason")
        return own_reason or self.run_state.get("reason") or "the job left no reason"

    @property
    def end_time(self) -> float:
        return datetime.fromisoformat(self.run_state["ended_at"]).timestamp()

    def note_outcome(self, outcome: str) -> None:
        """Records the fact that somebody else has written in the roadmap for this job."""
        self.reached_path.write_text(
            json.dumps({**self.reached, "outcome": outcome}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


class ShuttleWorks:
    """The jobs on the works, as they are when the object is created. Read it after the roadmaps: what a job has written in
    a roadmap has its execution here."""

    def __init__(self, shuttle_home: Path):
        # A job goes from held to the queue, and from there to the runs: read in this order, no job can be missed.
        waiting_jobs = held_jobs(shuttle_home / "queue")
        waiting_jobs += [read_json_object(job_path) for job_path in (shuttle_home / "queue").glob("*.json")]
        self.busy_packages = {job_key.package_name for job in waiting_jobs if (job_key := key_of_job(job))}
        self.ended_executions: dict[JobKey, list[WorkExecution]] = {}
        for job_path in (shuttle_home / "runs").glob("*/job.json"):
            if not (job_key := key_of_job(read_json_object(job_path))):
                continue
            execution = WorkExecution(job_path.parent, job_key.job_command)
            if execution.status == RUNNING_STATUS:
                self.busy_packages.add(job_key.package_name)
            else:
                self.ended_executions.setdefault(job_key, []).append(execution)

    def is_busy(self, package_name: str) -> bool:
        """Whether a job on the work is in the queue or running."""
        return package_name in self.busy_packages

    def ended(self, job_command: str, package_name: str) -> list[WorkExecution]:
        """From the first that ended."""
        return sorted(self.ended_executions.get(JobKey(job_command, package_name), ()),
                      key=lambda execution: execution.end_time)

    def corrections_since(self, package_name: str, fact_time: float) -> list[WorkExecution]:
        """The corrections that ended after a fact was written: every answer of the human begins a new count of them."""
        return [execution for execution in self.ended(CORRECT_COMMAND, package_name) if execution.end_time >= fact_time]
