"""The judgment of one Request, from the open points that the architect receives to the outcome in the files."""

from dataclasses import replace
from pathlib import Path

from activity_models import activity_setting
from delivery_job import DeliveryOptions, missing_delivery_reason
from judgment_conversations import ArchitectConversation, ReaderConversation, examination_message
from judgment_record import JudgmentRecord
from project_files import FileReader, Project
from request_conditions import RequestConditions, is_small
from request_examination import ExaminedRequest, RequestExamination
from vision_points import open_points
from work_request import REJECTED_DISCARD_ACTION, WorkRequest, action_names, is_approved

ARCHITECT_ACTIVITY = "request-judgment"
READER_ACTIVITY = "blind-reader"
READER_TITLE = "lettore cieco"  # it names no Request: the reader must not know which one it reads


def judgment_refusal(work_request: WorkRequest) -> str:
    """Why the Request cannot be judged; empty when it can. A judgment that already happened is no obstacle."""
    reason = missing_delivery_reason() or work_request.unavailable_reason("taken")
    if reason:
        return reason
    if is_approved(work_request.outcome_text):
        return "it is already approved"
    if not work_request.has_vision:
        return "it has no Vision"
    vision_path = work_request.project_root / work_request.vision_path
    if not vision_path.is_file():
        return f"no file {work_request.vision_path}"
    file_reader = FileReader()
    open_points(Project("", work_request.project_root), file_reader)
    unreadable_reason = file_reader.unreadable_reasons.get(str(vision_path))
    return f"the points of its Vision cannot be read: {unreadable_reason}" if unreadable_reason else ""


class RequestJudgment:
    def __init__(self, work_request: WorkRequest, project_id: str, projects: dict[str, str], shared_folder: Path,
                 shuttle_home: Path, delivery_options: DeliveryOptions):
        user_file = delivery_options.user_file
        self.work_request = work_request
        self.projects = projects
        self.shared_folder = shared_folder
        self.listed_points = open_points(Project(project_id, work_request.project_root), FileReader())
        self.may_discard = REJECTED_DISCARD_ACTION not in action_names(work_request.outcome_text)
        conditions = RequestConditions(project_id, work_request.request_id, projects, self.listed_points)
        self.record = JudgmentRecord(work_request, conditions, shuttle_home, delivery_options)
        self.architect = ArchitectConversation(
            work_request.project_root, shared_folder, projects, f"giudizio · {work_request.request_id}",
            activity_setting(ARCHITECT_ACTIVITY, user_file), len(self.listed_points), self.may_discard)
        self.examination = RequestExamination(
            self.architect,
            lambda: ReaderConversation(work_request.project_root, projects, READER_TITLE,
                                       activity_setting(READER_ACTIVITY, user_file)),
            conditions.exclusion_reasons, self.record.requirement_refusal)

    @property
    def spent_tokens(self) -> int:
        return self.examination.spent_tokens

    def judge(self) -> str:
        """Examines the Request, writes the outcome, and returns the last line of the output."""
        examined_request = self.examination.examine(examination_message(
            self.work_request, self.work_request.vision_path, self.listed_points, self.projects, self.shared_folder,
            self.may_discard))
        if examined_request.proposal.is_discard or not is_small(self.record.conditions_of(examined_request)):
            examined_request = self.with_accepted_record(examined_request)
        return self.record.write_outcome(examined_request, self.architect.session_id)

    def with_accepted_record(self, examined_request: ExaminedRequest) -> ExaminedRequest:
        """The texts of a Request that is not small can still be corrected: no reader has to judge them again."""
        accepted_proposal = self.examination.with_accepted_form(
            examined_request.proposal, lambda proposal: self.record.record_refusal(
                replace(examined_request, proposal=proposal), self.architect.session_id))
        return replace(examined_request, proposal=accepted_proposal)
