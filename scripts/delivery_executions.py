"""The executions of the shuttle on the small Requests: whoever enqueues a job, or resumes one, reads here what happened.

The state of an execution comes from the shuttle, and what the job has reached from the job itself (delivery_progress.py).
The two can differ: the shuttle can stop a job that has recorded nothing about its own end.
"""

import time
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from delivery_job import ATTEMPT_OPTION, DELIVERY_SCRIPT, PREVIOUS_RUN_OPTION, REPORT_OPTION
from delivery_progress import DeliveryProgress, FailedJob, read_progress
from job_queue import read_json_object, request_of_job

FAILED_STATUSES = ("failed", "timeout")
RUNNING_STATUS = "running"
# A job is held while the commits that approve its Request are made; an older one belongs to a process that was killed.
MAX_HELD_SECONDS = 600


def delivery_request(job: dict) -> str:
    """The Request of a job that realizes one, as `<project>·RQ<n>`; empty for any other job."""
    found_key = request_of_job(job, DELIVERY_SCRIPT.name, "run")
    return found_key[1] if found_key else ""


def option_value(command: list[str], option_name: str) -> str:
    return command[command.index(option_name) + 1] if option_name in command else ""


@dataclass(frozen=True)
class DeliveryExecution:
    run_id: str
    command: list[str]
    run_state: dict
    progress: DeliveryProgress | None

    @property
    def status(self) -> str:
        """The shuttle moves the job before it writes the state, so a job without a state is starting."""
        return self.run_state.get("status") or RUNNING_STATUS

    @property
    def attempt(self) -> int:
        return int(option_value(self.command, ATTEMPT_OPTION) or 1)

    @property
    def is_report(self) -> bool:
        """Whether the job only had to write the change request."""
        return REPORT_OPTION in self.command

    @property
    def outcome(self) -> str:
        return self.progress.outcome if self.progress else ""

    @property
    def change_request(self) -> str:
        return self.progress.change_request if self.progress else ""

    @property
    def was_stopped_by_fault(self) -> bool:
        return self.status in FAILED_STATUSES

    @property
    def has_failed(self) -> bool:
        return self.was_stopped_by_fault or self.outcome == "failed"

    @property
    def end_time(self) -> float:
        return datetime.fromisoformat(self.run_state["ended_at"]).timestamp()

    def precedes_approval(self, approval_number: int) -> bool:
        """Whether the Request was approved again after this execution."""
        return self.progress is not None and self.progress.approval_number < approval_number


class ShuttleDeliveries:
    """The jobs on the small Requests, as they are when the object is created. Read it after the rows of the Requests: a
    row that is already approved has its job here."""

    def __init__(self, shuttle_home: Path):
        # A job goes from held to the queue, and from there to the runs: read in this order, no job can be missed.
        waiting_jobs = held_jobs(shuttle_home / "queue")
        waiting_jobs += [read_json_object(job_path) for job_path in (shuttle_home / "queue").glob("*.json")]
        self.waiting_requests = {delivery_request(job) for job in waiting_jobs}
        self.executions: dict[str, list[DeliveryExecution]] = {}
        for job_path in (shuttle_home / "runs").glob("*/job.json"):
            job = read_json_object(job_path)
            if request_name := delivery_request(job):
                run_folder = job_path.parent
                self.executions.setdefault(request_name, []).append(DeliveryExecution(
                    run_folder.name, job["command"], read_json_object(run_folder / "run.json"), read_progress(run_folder)))

    def is_waiting(self, request_name: str) -> bool:
        return request_name in self.waiting_requests

    def is_running(self, request_name: str) -> bool:
        return any(execution.status == RUNNING_STATUS for execution in self.executions.get(request_name, ()))

    def last_execution(self, request_name: str) -> DeliveryExecution | None:
        """The last one that ended, None when the Request has none."""
        ended_executions = [execution for execution in self.executions.get(request_name, ())
                            if execution.status != RUNNING_STATUS]
        return max(ended_executions, key=lambda execution: execution.end_time, default=None)


def held_jobs(queue_folder: Path) -> list[dict]:
    found_jobs = []
    for held_path in queue_folder.glob(".*.json.tmp"):
        with suppress(FileNotFoundError):  # released meanwhile, and now in the queue
            if time.time() - held_path.stat().st_mtime < MAX_HELD_SECONDS:
                found_jobs.append(read_json_object(held_path))
    return found_jobs


def reached_progress(run_folder: Path, request_name: str) -> DeliveryProgress:
    """What an execution and the ones that it resumed have reached. A failure that the job could not record is added."""
    job_command = read_json_object(run_folder / "job.json").get("command", [])
    progress = read_progress(run_folder)
    if progress is None:  # it ended before it could write anything
        earlier_run = option_value(job_command, PREVIOUS_RUN_OPTION)
        progress = (reached_progress(run_folder.parent / earlier_run, request_name) if earlier_run
                    else DeliveryProgress(request_name, 1))
    run_state = read_json_object(run_folder / "run.json")
    is_recorded = any(failed_job.run_id == run_folder.name for failed_job in progress.failed_jobs)
    if run_state.get("status") in FAILED_STATUSES and not is_recorded:
        failure_reason = run_state.get("reason") or progress.reason or "the job left no reason"
        progress.failed_jobs = [*progress.failed_jobs, FailedJob(run_folder.name, f"{run_state['status']}: {failure_reason}")]
    return progress
