"""One job on a small Request: whether it can start, its outcome, and what the outcome leaves in the files.

At most two jobs work on the same approval. When the second fails, or when no job can work in the project, a blocking
change request says so, and no other job starts by itself.
"""

from collections.abc import Callable
from pathlib import Path

from approved_request import ApprovalLost, ApprovedRequest
from blocking_request import write_blocking_request
from conversation import ConversationError
from delivery_conversation import WRITING_PERMISSION_MODE
from delivery_executions import reached_progress
from delivery_job import DeliveryOptions
from delivery_progress import DeliveryProgress, FailedJob
from delivery_record import DeliveryRecord
from job_queue import WrongUsage, project_permission_mode, write_spent_tokens
from judgment_conversations import single_line
from orchestrator_states import open_orchestrator
from repository_file import FormRefused, InvalidRequest
from request_delivery import RequestDelivery, WorkFailed, WorkStopped

LAST_ATTEMPT = 2
MAX_REASON_LENGTH = 1000
JOB_FAULTS = (ConversationError, FormRefused, InvalidRequest, OSError)


class DeliveryRun:
    """`previous_run` is the folder of the last job on the same Request, which this one resumes, if there is one."""

    def __init__(self, request: ApprovedRequest, projects: dict[str, str], delivery_options: DeliveryOptions, run_folder: Path,
                 attempt: int, previous_run: Path | None):
        self.request = request
        self.projects = projects
        self.delivery_options = delivery_options
        self.run_folder = run_folder
        self.earlier_progress = reached_progress(previous_run, request.request_name) if previous_run else None
        self.progress = (self.earlier_progress.following(attempt) if self.earlier_progress
                         else DeliveryProgress(request.request_name, attempt))
        self.progress.approval_number = request.approval_number
        self.record = DeliveryRecord(request.request_name, projects)

    def execute(self) -> str:
        """Works, and returns the last line of the output. A fault is recorded as a failed job and raised again."""
        self.progress.save(self.run_folder)
        if refusal_reason := self.request.refusal_reason():
            return self.conclude("skipped", refusal_reason)
        place = self.request.requirement_place()
        if orchestrator_name := open_orchestrator(place.project_id, self.projects, Path(self.delivery_options.states_path)):
            return self.conclude("waiting", f"the orchestrator of {orchestrator_name} has open work in {place.project_id}")
        permission_mode = project_permission_mode(place.project_root, self.delivery_options.settings_path)
        if permission_mode != WRITING_PERMISSION_MODE:  # another job would find the same mode
            return self.conclude_failure(f"the permission mode of {place.project_id} is {permission_mode}, and the work "
                                         f"needs {WRITING_PERMISSION_MODE}", is_last=True)
        return self.with_recorded_faults(self.deliver)

    def report_failure(self) -> str:
        """Writes the change request that the last job could not write, because the shuttle stopped it or its write failed.
        Returns the last line of the output."""
        if refusal_reason := self.request.refusal_reason():
            return self.conclude("skipped", refusal_reason)
        if not self.progress.failed_jobs:
            raise WrongUsage("no failed job to report")
        self.progress.session = self.earlier_progress.session
        return self.with_change_request(self.conclude("failed", self.progress.failed_jobs[-1].reason))

    def with_recorded_faults(self, delivering_step: Callable[[], str]) -> str:
        try:
            return delivering_step()
        except WorkFailed as error:
            return self.conclude_failure(str(error))
        except ApprovalLost as error:
            return self.conclude("changed", str(error))
        except JOB_FAULTS as error:
            print(self.conclude_failure(str(error)))
            raise
        except SystemExit:
            self.conclude("interrupted", "a signal stopped the job")
            raise

    def deliver(self) -> str:
        delivery = RequestDelivery(self.request, self.projects, self.delivery_options.user_file, self.run_folder,
                                   self.progress, self.record)
        try:
            delivery.execute()
        except WorkStopped as stop:
            push_outcome = self.record.withdraw(delivery.withdrawal_block(stop))
            return self.conclude("withdrawn", f"{stop.reason}  {push_outcome}")
        finally:
            write_spent_tokens(str(self.run_folder), delivery.conversation.spent_tokens)
        return self.close()

    def close(self) -> str:
        delivery_report = self.progress.delivery
        requirement_name = self.request.requirement_place().requirement_name
        push_outcome = self.record.close(self.progress.test_runs, self.progress.delegated_choices, delivery_report)
        for declared in self.request.unwritten_objects():
            print(f"declared and not written: {declared.path} of {declared.project}: {declared.change_text}")
        return self.conclude("delivered", f"{requirement_name}  {delivery_report.version or 'no version'}  {push_outcome}")

    # <editor-fold desc="The outcome">
    def conclude(self, outcome: str, reason: str) -> str:
        self.progress.outcome = outcome
        self.progress.reason = reason
        self.progress.save(self.run_folder)
        return f"{outcome}  {self.request.request_name}{'  ' if outcome == 'delivered' else ': '}{reason}"

    def conclude_failure(self, reason: str, is_last: bool = False) -> str:
        """The failure is recorded before the change request, which can fail too."""
        reason = single_line(reason)[:MAX_REASON_LENGTH]
        self.progress.failed_jobs = [*self.progress.failed_jobs, FailedJob(self.run_folder.name, reason)]
        last_line = self.conclude("failed", reason)
        if not is_last and self.progress.attempt < LAST_ATTEMPT:
            return last_line
        return self.with_change_request(last_line)

    def with_change_request(self, last_line: str) -> str:
        print(last_line)
        place = self.request.requirement_place()
        self.progress.change_request = write_blocking_request(
            place.project_id, place.project_root, place.relative_path, place.requirement_id, self.progress)
        self.progress.save(self.run_folder)
        return f"{last_line}  change request: {self.progress.change_request}"
    # </editor-fold>
