"""What the work on a small Request leaves in the files of the architecture: the delivery, the approval withdrawn, or the
rejection of the human.

The command writes them and not the conversation: whoever does the work cannot also declare it delivered.
"""

from collections.abc import Callable, Sequence
from datetime import date

from approved_request import ApprovalLost, ApprovedRequest, RequirementPlace
from delivery_conversation import DeliveredCommit, DeliveryReport, TestRun
from joint_commits import MAX_WRITES, commit_together, hook_refusal, wait_for_commits
from judgment_conversations import single_line
from judgment_section import quoted
from repository_file import FileChange, FormRefused, InvalidRequest, RepositoryFile, RequestChanged
from request_closing import push_result
from requirement_file import (
    SATISFIED_STATE, STATE_COLUMN, TEXT_COLUMN, UNSATISFIED_STATE, requirement_cells, with_cells,
)
from vision_point_changes import VisionPointChanges, object_cell
from vision_point_rows import PointRow
from withdrawal_section import WithdrawalBlock, with_withdrawal
from work_request import action_entry, with_entry, with_status

DELIVERED_ACTION = "delivered"
WITHDRAWN_ACTION = "approval withdrawn"
REJECTED_ACTION = "rejected"
CHOICES_LABEL = "Scelte di chi ha realizzato il requirement:"
SHORT_HASH_LENGTH = 10
# The human waits for the answer in a chat, and not in a job.
REJECTION_WAIT_SECONDS = 30


def proof_state(test_runs: Sequence[TestRun], report: DeliveryReport) -> str:
    """The state of a satisfied requirement, with the proof that whoever reads it can repeat."""
    test_names = ", ".join(f"`{test_run.command.replace('`', '')}`" for test_run in test_runs)
    publication_text = (f"pubblicato con la versione `{report.version}`" if report.version
                        else f"senza una versione pubblicata: {quoted(report.unpublished_reason)}")
    return (f"{SATISFIED_STATE}: il {date.today().isoformat()} i test sono verdi ({test_names}). Il lavoro è "
            f"{commit_names(report.commits)}, {publication_text}")


def rejected_state(human_words: str, is_delivered: bool) -> str:
    """The state of a requirement whose work the human rejects, with their words for whoever judges the Request again."""
    rejected_object = "il lavoro consegnato" if is_delivered else "l'approvazione, prima della consegna"
    return f"{UNSATISFIED_STATE}: il {date.today().isoformat()} l'umano ha respinto {rejected_object}: {quoted(human_words)}"


def commit_names(commits: Sequence[DeliveredCommit]) -> str:
    named_commits = ", ".join(f"`{commit.commit[:SHORT_HASH_LENGTH]}` di {commit.repository.rstrip('/').rpartition('/')[2]}"
                              for commit in commits)
    return f"nel commit {named_commits}" if len(commits) == 1 else f"nei commit {named_commits}"


def with_choices(requirement_text: str, delegated_choices: Sequence[str]) -> str:
    if not delegated_choices:
        return requirement_text
    return " ".join([requirement_text.rstrip(), CHOICES_LABEL, *map(single_line, delegated_choices)])


class DeliveryRecord:
    """Writes the end of the work on an approved Request, against the files as they are at that moment."""

    def __init__(self, request_name: str, projects: dict[str, str]):
        self.request_name = request_name
        self.projects = projects

    # <editor-fold desc="The delivery">
    def close(self, test_runs: Sequence[TestRun], delegated_choices: Sequence[str], report: DeliveryReport) -> str:
        """The requirement satisfied and the Request closed, both or neither. Returns what happened to the push. The work
        is already published: when a hook refuses the choices they stay in the output, and the closure is written."""
        try:
            return self.write_closure(test_runs, delegated_choices, report)
        except FormRefused as error:
            if not delegated_choices:
                raise
            print(f"the closure is written without the choices, which a hook refuses:\n{error}")
            print("\n".join(f"  choice: {choice_text}" for choice_text in delegated_choices))
            return self.write_closure(test_runs, (), report)

    def write_closure(self, test_runs: Sequence[TestRun], delegated_choices: Sequence[str], report: DeliveryReport) -> str:
        return self.write_commits(
            lambda request: [request.requirement_place().read_file()],
            lambda request: self.closing_commits(request, test_runs, delegated_choices, report), "delivery not recorded")

    def closure_refusal(self, test_runs: Sequence[TestRun], delegated_choices: Sequence[str]) -> str:
        """What the hooks refuse of a closure with these texts, before anything is published; else ''."""
        sample_report = DeliveryReport((), "1.0.0", "", "", "", "")
        commits = self.closing_commits(ApprovedRequest(self.request_name, self.projects), test_runs, delegated_choices,
                                       sample_report)
        return hook_refusal([file_changes for file_changes, _ in commits])

    def closing_commits(self, request: ApprovedRequest, test_runs: Sequence[TestRun], delegated_choices: Sequence[str],
                        report: DeliveryReport) -> list[tuple[list[FileChange], str]]:
        place = request.requirement_place()
        requirement_change = self.satisfied_requirement(place.read_file(), place, test_runs, delegated_choices, report)
        request_changes = [FileChange(request.work_request, with_status(
            request.work_request.original_text, request.request_id, "closed",
            with_entry(request.work_request.outcome_text, action_entry(DELIVERED_ACTION))))]
        closing_message = f"{request.work_request.commit_subject}, delivered as {place.requirement_name}"
        if requirement_change.is_empty:
            return [(request_changes, closing_message)]
        if place.project_root == request.project_root:
            return [([*request_changes, requirement_change], closing_message)]
        return [([requirement_change], f"requirement: {place.requirement_id} satisfied, from {self.request_name}"),
                (request_changes, closing_message)]
    # </editor-fold>

    # <editor-fold desc="The approval withdrawn">
    def withdraw(self, withdrawal_block: WithdrawalBlock) -> str:
        """The Request loses the approval and stays in its Vision, which receives the points. The requirement stays not
        satisfied. Returns what happened to the push."""
        return self.write_commits(
            lambda request: self.point_changes(request, withdrawal_block).vision_files(),
            lambda request: self.withdrawing_commits(request, withdrawal_block), "withdrawal not recorded")

    def withdrawal_refusal(self, withdrawal_block: WithdrawalBlock) -> str:
        """What the hooks refuse of these texts, else ''."""
        commits = self.withdrawing_commits(ApprovedRequest(self.request_name, self.projects), withdrawal_block)
        return hook_refusal([file_changes for file_changes, _ in commits])

    def withdrawing_commits(self, request: ApprovedRequest, withdrawal_block: WithdrawalBlock
                            ) -> list[tuple[list[FileChange], str]]:
        with_block = with_withdrawal(request.work_request.original_text, request.request_id, withdrawal_block)
        outcome_text = with_entry(request.work_request.outcome_text, action_entry(WITHDRAWN_ACTION))
        request_change = FileChange(request.work_request, with_status(with_block, request.request_id, "taken", outcome_text))
        return [([request_change, *self.point_changes(request, withdrawal_block).file_changes()],
                 f"{request.work_request.commit_subject}, {WITHDRAWN_ACTION}")]

    def point_changes(self, request: ApprovedRequest, withdrawal_block: WithdrawalBlock) -> VisionPointChanges:
        return VisionPointChanges(request.project_id, request.work_request, [], [
            PointRow(quoted(point.question), self.object_name(request, point.changed_object), request.request_id)
            for point in withdrawal_block.blocking_points])

    @staticmethod
    def object_name(request: ApprovedRequest, changed_object: str) -> str:
        feature_project = request.requirement_place().project_id
        return object_cell(changed_object) + ("" if feature_project == request.project_id else f" di {feature_project}")
    # </editor-fold>

    # <editor-fold desc="The rejection">
    def reject(self, human_words: str) -> str:
        """The Request goes back to its Vision without the approval, and the requirement is not satisfied: both, or
        neither. The code stays until the next work. Returns what happened to the push."""
        return self.write_commits(
            lambda request: [request.requirement_place().read_file()],
            lambda request: self.rejecting_commits(request, human_words), "rejection not recorded",
            ApprovedRequest.rejection_refusal, REJECTION_WAIT_SECONDS)

    def rejecting_commits(self, request: ApprovedRequest, human_words: str) -> list[tuple[list[FileChange], str]]:
        place, work_request = request.requirement_place(), request.work_request
        requirement_file = place.read_file()
        requirement_change = FileChange(requirement_file, with_cells(
            requirement_file.original_text, place.requirement_id,
            {STATE_COLUMN: rejected_state(human_words, is_delivered=work_request.status == "closed")}))
        request_change = FileChange(work_request, with_status(
            work_request.original_text, request.request_id, "taken",
            with_entry(work_request.outcome_text, action_entry(REJECTED_ACTION))))
        rejection_message = f"{work_request.commit_subject}, {REJECTED_ACTION}"
        if place.project_root == request.project_root:
            return [([request_change, requirement_change], rejection_message)]
        return [([requirement_change], f"requirement: {place.requirement_id} not satisfied, {self.request_name} rejected"),
                ([request_change], rejection_message)]
    # </editor-fold>

    def write_commits(self, other_files: Callable[[ApprovedRequest], list[RepositoryFile]],
                      compose_commits: Callable[[ApprovedRequest], list], undo_text: str,
                      find_refusal: Callable[[ApprovedRequest], str] = ApprovedRequest.refusal_reason,
                      wait_seconds: int | None = None) -> str:
        """Composes the commits again whenever another session changes one of the files, and pushes them. ApprovalLost
        when `find_refusal` says why the Request does not admit them any more."""
        for _ in range(MAX_WRITES):
            request = ApprovedRequest(self.request_name, self.projects)
            try:
                wait_for_commits([request.work_request, *other_files(request)], wait_seconds)
                if refusal_reason := find_refusal(request):
                    raise ApprovalLost(refusal_reason)
                commits = compose_commits(request)
                commit_together(commits, f"{request.work_request.commit_subject}, {undo_text}")
                return ", ".join(push_result(file_changes[0].changed_file) for file_changes, _ in commits)
            except RequestChanged as error:
                print(f"written again: {error}")
        raise InvalidRequest(f"the files changed during {MAX_WRITES} writes")

    @staticmethod
    def satisfied_requirement(requirement_file: RepositoryFile, place: RequirementPlace, test_runs: Sequence[TestRun],
                              delegated_choices: Sequence[str], report: DeliveryReport) -> FileChange:
        """Nothing changes when an earlier job has already written the state."""
        file_text = requirement_file.original_text
        cells = requirement_cells(file_text, place.requirement_id)
        if cells[STATE_COLUMN].startswith(SATISFIED_STATE):
            return FileChange(requirement_file, file_text)
        return FileChange(requirement_file, with_cells(file_text, place.requirement_id, {
            TEXT_COLUMN: with_choices(cells[TEXT_COLUMN], delegated_choices),
            STATE_COLUMN: proof_state(test_runs, report)}))
