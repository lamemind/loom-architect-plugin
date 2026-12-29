"""The work on one approved Request, from the message that the conversation receives to the closure in the files."""

from pathlib import Path

from activity_models import activity_setting
from approved_request import ApprovalLost, ApprovedRequest
from delivery_check import CheckedDelivery, DeliveryCheck
from delivery_conversation import DeliveryConversation, DeliveryReport, WorkAssignment, WorkReport
from delivery_record import DeliveryRecord
from work_tree import WorkTree

DELIVERY_ACTIVITY = "request-delivery"


class WorkFailed(Exception):
    """The work is not delivered, and another job can try again. The message says why."""


class RequestDelivery:
    def __init__(self, request: ApprovedRequest, projects: dict[str, str], user_file: Path | None):
        self.request = request
        self.projects = projects
        self.place = request.requirement_place()
        self.writable_objects = request.writable_objects()
        self.work_tree = WorkTree(self.place.project_root, *(object_path.parent for object_path, _ in self.writable_objects))
        self.contents_before = self.work_tree.changed_contents()
        self.base_commits = self.work_tree.head_commits()
        self.record = DeliveryRecord(request.request_name, projects)
        self.conversation = DeliveryConversation(
            self.place.project_root, self.work_assignment(), [self.place.file_path, request.work_request.file_path],
            [Path(project_root).resolve() for project_root in projects.values()],
            activity_setting(DELIVERY_ACTIVITY, user_file))
        print(f"conversation {self.conversation.session_id}  {self.conversation.setting.model} "
              f"{self.conversation.setting.effort}")

    def work_assignment(self) -> WorkAssignment:
        requirement_text, state_text, verification_text = self.request.requirement_texts()
        return WorkAssignment(
            self.request.request_name, self.place.requirement_id, self.place.file_path, requirement_text, state_text,
            verification_text, tuple(self.request.delegated_points()), tuple(self.writable_objects),
            tuple(self.contents_before), self.projects)

    def execute(self) -> str:
        """Realizes and delivers the Request, closes it, and returns the last line of the output."""
        work_report = self.do_work()
        delivery_report = self.deliver()
        push_outcome = self.record.close(work_report.test_runs, work_report.delegated_choices, delivery_report)
        for declared in self.request.unwritten_objects():
            print(f"declared and not written: {declared.path} of {declared.project}: {declared.change_text}")
        return (f"delivered  {self.request.request_name}  {self.place.requirement_name}  "
                f"{delivery_report.version or 'no version'}  {push_outcome}")

    def do_work(self) -> WorkReport:
        self.conversation.do_work(None)
        work_report = self.conversation.report_work()
        print(f"work: {work_report.summary}")
        for test_run in work_report.test_runs:
            print(f"  {'green' if test_run.is_green else 'red'}  {test_run.command}: {test_run.result_text}")
        if failure_reason := work_report.failure_reason():
            raise WorkFailed(failure_reason)
        return work_report

    def deliver(self) -> DeliveryReport:
        # what nobody approves any more must not be published
        if refusal_reason := ApprovedRequest(self.request.request_name, self.projects).refusal_reason():
            raise ApprovalLost(refusal_reason)
        self.conversation.deliver()
        delivery_report = self.conversation.report_delivery()
        checked_delivery = self.checked_delivery(delivery_report)
        if failure_reasons := [*filter(None, [delivery_report.failure_reason.strip()]), *checked_delivery.faults]:
            raise WorkFailed("; ".join(failure_reasons))
        return delivery_report

    def checked_delivery(self, delivery_report: DeliveryReport) -> CheckedDelivery:
        checked_delivery = DeliveryCheck(self.work_tree, self.base_commits).check(delivery_report)
        for commit in checked_delivery.commits:
            print(f"commit {commit.commit} of {Path(commit.repository).name}"
                  f"{'' if checked_delivery.is_pushed else ', not pushed'}")
        return checked_delivery
