"""Which job an approved Request needs, from the last execution on it, and the job in the queue of the shuttle.

No state says that a work has not started: the row of the Request and the executions are enough.
"""

import time
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

from approved_request import ApprovedRequest
from delivery_executions import DeliveryExecution, ShuttleDeliveries
from delivery_job import DeliveryOptions, hold_delivery
from delivery_run import LAST_ATTEMPT
from job_queue import WrongUsage
from orchestrator_states import open_orchestrator
from repository_file import InvalidRequest
from work_request import is_approved, named_request_id, request_addresses

# A usage limit, or a test that fails now and then, has the time to resolve itself.
SECOND_JOB_DELAY_SECONDS = 3600


class NoJobNeeded(Exception):
    """No job starts by itself on the Request now. The message says why."""


class NextJob(NamedTuple):
    attempt: int
    previous_run: str = ""
    is_report: bool = False

    @property
    def description(self) -> str:
        job_name = "change request" if self.is_report else f"job {self.attempt} of {LAST_ATTEMPT}"
        return f"{job_name}, after {self.previous_run}" if self.previous_run else job_name


def next_job(last_execution: DeliveryExecution | None, approval_number: int) -> NextJob:
    """The job that follows the last execution; NoJobNeeded when none must follow it now."""
    if last_execution is None or last_execution.precedes_approval(approval_number):
        return NextJob(attempt=1)
    run_id = last_execution.run_id
    if last_execution.status == "rejected":  # the same job would be rejected again, at every activation
        raise NoJobNeeded(f"the shuttle rejected its job {run_id}: {last_execution.run_state.get('reason')}")
    if last_execution.outcome in ("delivered", "withdrawn"):
        raise NoJobNeeded(f"its job {run_id} has just ended")
    if last_execution.change_request:
        raise NoJobNeeded(f"it waits for the decision on {last_execution.change_request}")
    if not last_execution.has_failed:
        return NextJob(last_execution.attempt, run_id, last_execution.is_report)
    if last_execution.is_report and last_execution.was_stopped_by_fault:
        # another fault would bring the shuttle closer to its kill switch
        raise NoJobNeeded(f"both its jobs failed, and {run_id} could not write the change request")
    if last_execution.attempt >= LAST_ATTEMPT:
        return NextJob(last_execution.attempt, run_id, is_report=True)
    start_time = last_execution.end_time + SECOND_JOB_DELAY_SECONDS
    if time.time() < start_time:
        raise NoJobNeeded(f"{run_id} failed, and the second job starts after {datetime.fromtimestamp(start_time):%H:%M}")
    return NextJob(last_execution.attempt + 1, run_id)


class DeliveryQueue:
    def __init__(self, projects: dict[str, str], shuttle_home: Path, delivery_options: DeliveryOptions, is_dry_run: bool):
        self.projects = projects
        self.shuttle_home = shuttle_home
        self.delivery_options = delivery_options
        self.is_dry_run = is_dry_run

    # <editor-fold desc="A named Request">
    def enqueue_named(self, project_id: str, given_request: str) -> int:
        """Begins again from the first job, also after the change request. Returns how many jobs it wrote."""
        request_id = named_request_id(given_request)
        if not request_id:
            raise WrongUsage(f"not a Request: {given_request}")
        request = ApprovedRequest(f"{project_id}·{request_id}", self.projects)
        shuttle_deliveries = ShuttleDeliveries(self.shuttle_home)
        if refusal_reason := request.refusal_reason() or busy_reason(shuttle_deliveries, request.request_name):
            raise WrongUsage(f"{request.request_name}: {refusal_reason}")
        last_execution = shuttle_deliveries.last_execution(request.request_name)
        is_resumed = last_execution and not last_execution.precedes_approval(request.approval_number)
        self.write_delivery(request, NextJob(1, last_execution.run_id if is_resumed else ""))
        if orchestrator_name := self.orchestrator_of(request):  # from then on --every-project enqueues it again
            print(f"  it will wait for the orchestrator of {orchestrator_name}")
        return 1
    # </editor-fold>

    # <editor-fold desc="Every project">
    def enqueue_every_project(self) -> int:
        """Enqueues the job that each approved Request needs, and prints the ones that need none. Returns how many jobs it
        wrote."""
        approved_requests = [request for project_id in self.projects for request in self.approved_requests(project_id)]
        shuttle_deliveries = ShuttleDeliveries(self.shuttle_home)
        return sum(self.enqueue_waiting(request, shuttle_deliveries) for request in approved_requests)

    def approved_requests(self, project_id: str) -> list[ApprovedRequest]:
        project_root = Path(self.projects[project_id])
        if not project_root.is_dir():
            print(f"  unreadable  {project_id}: no folder {project_root}")
            return []
        try:
            named_requests = [ApprovedRequest(f"{project_id}·{named_request_id(request_address)}", self.projects)
                              for request_address in request_addresses(project_root)]
        except InvalidRequest as error:
            print(f"  unreadable  {project_id}: {error}")
            return []
        return [request for request in named_requests if self.is_realizable(request)]

    @staticmethod
    def is_realizable(request: ApprovedRequest) -> bool:
        try:
            return request.work_request.status == "taken" and is_approved(request.work_request.outcome_text)
        except InvalidRequest as error:
            print(f"  left out  {request.request_name}: {error}")
            return False

    def enqueue_waiting(self, request: ApprovedRequest, shuttle_deliveries: ShuttleDeliveries) -> bool:
        try:
            found_job = self.needed_job(request, shuttle_deliveries)
        except (NoJobNeeded, InvalidRequest, OSError) as error:
            print(f"  left out  {request.request_name}: {error}")
            return False
        self.write_delivery(request, found_job)
        return True

    def needed_job(self, request: ApprovedRequest, shuttle_deliveries: ShuttleDeliveries) -> NextJob:
        request_name = request.request_name
        if reason := busy_reason(shuttle_deliveries, request_name) or request.refusal_reason():
            raise NoJobNeeded(reason)
        found_job = next_job(shuttle_deliveries.last_execution(request_name), request.approval_number)
        # a launch that only finds the orchestrator open would use up the daily limit of the lane
        if not found_job.is_report and (orchestrator_name := self.orchestrator_of(request)):
            raise NoJobNeeded(f"the orchestrator of {orchestrator_name} has open work")
        return found_job
    # </editor-fold>

    def orchestrator_of(self, request: ApprovedRequest) -> str:
        return open_orchestrator(request.requirement_place().project_id, self.projects,
                                 Path(self.delivery_options.states_path))

    def write_delivery(self, request: ApprovedRequest, found_job: NextJob) -> None:
        print(f"  {request.request_name}: {found_job.description}")
        if not self.is_dry_run:
            hold_delivery(self.shuttle_home, request.requirement_place().project_root, request.request_name,
                          self.delivery_options, *found_job).release()


def busy_reason(shuttle_deliveries: ShuttleDeliveries, request_name: str) -> str:
    is_busy = shuttle_deliveries.is_waiting(request_name) or shuttle_deliveries.is_running(request_name)
    return "its job is already in the queue or running" if is_busy else ""
