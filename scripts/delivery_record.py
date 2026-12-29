"""What the work on a small Request leaves in the files of the architecture, which the command writes and not the
conversation: whoever does the work cannot also declare it delivered.
"""

from collections.abc import Callable, Sequence
from datetime import date

from approved_request import ApprovalLost, ApprovedRequest, RequirementPlace
from delivery_conversation import DeliveredCommit, DeliveryReport, TestRun
from joint_commits import MAX_WRITES, commit_together, wait_for_commits
from judgment_section import quoted
from repository_file import FileChange, InvalidRequest, RepositoryFile, RequestChanged
from request_closing import push_result
from requirement_file import SATISFIED_STATE, STATE_COLUMN, TEXT_COLUMN, requirement_cells, with_cells
from work_request import action_entry, with_entry, with_status

DELIVERED_ACTION = "delivered"
CHOICES_LABEL = "Scelte di chi ha realizzato il requirement:"
SHORT_HASH_LENGTH = 10


def proof_state(test_runs: Sequence[TestRun], report: DeliveryReport) -> str:
    """The state of a satisfied requirement, with the proof that whoever reads it can repeat."""
    test_names = ", ".join(f"`{test_run.command.replace('`', '')}`" for test_run in test_runs)
    publication_text = (f"pubblicato con la versione `{report.version}`" if report.version
                        else f"senza una versione pubblicata: {quoted(report.unpublished_reason)}")
    return (f"{SATISFIED_STATE}: il {date.today().isoformat()} i test sono verdi ({test_names}). Il lavoro è "
            f"{commit_names(report.commits)}, {publication_text}")


def commit_names(commits: Sequence[DeliveredCommit]) -> str:
    named_commits = ", ".join(f"`{commit.commit[:SHORT_HASH_LENGTH]}` di {commit.repository.rstrip('/').rpartition('/')[2]}"
                              for commit in commits)
    return f"nel commit {named_commits}" if len(commits) == 1 else f"nei commit {named_commits}"


def with_choices(requirement_text: str, delegated_choices: Sequence[str]) -> str:
    """The words of a conversation are quoted, because nobody can correct their form after the delivery."""
    if not delegated_choices:
        return requirement_text
    return f"{requirement_text.rstrip()} {CHOICES_LABEL} {'; '.join(map(quoted, delegated_choices))}."


class DeliveryRecord:
    """Writes the end of the work on an approved Request, against the files as they are at that moment."""

    def __init__(self, request_name: str, projects: dict[str, str]):
        self.request_name = request_name
        self.projects = projects

    def close(self, test_runs: Sequence[TestRun], delegated_choices: Sequence[str], report: DeliveryReport) -> str:
        """The requirement satisfied and the Request closed, both or neither. Returns what happened to the push."""
        def closing_commits(request: ApprovedRequest, place: RequirementPlace, requirement_file: RepositoryFile) -> list:
            request_changes = [FileChange(request.work_request, with_status(
                request.work_request.original_text, request.request_id, "closed",
                with_entry(request.work_request.outcome_text, action_entry(DELIVERED_ACTION))))]
            requirement_change = self.satisfied_requirement(requirement_file, place, test_runs, delegated_choices, report)
            closing_message = f"{request.work_request.commit_subject}, delivered as {place.requirement_name}"
            if requirement_change.is_empty:
                return [(request_changes, closing_message)]
            if place.project_root == request.project_root:
                return [([*request_changes, requirement_change], closing_message)]
            return [([requirement_change], f"requirement: {place.requirement_id} satisfied, from {self.request_name}"),
                    (request_changes, closing_message)]

        return self.write_commits(closing_commits, "delivery not recorded")

    def write_commits(self, compose_commits: Callable[..., list], undo_text: str) -> str:
        """Composes the commits again whenever another session changes one of the files, and pushes them. ApprovalLost
        when nobody can realize the Request any more."""
        for _ in range(MAX_WRITES):
            request = ApprovedRequest(self.request_name, self.projects)
            place = request.requirement_place()
            requirement_file = place.read_file()
            try:
                wait_for_commits([request.work_request, requirement_file])
                if refusal_reason := request.refusal_reason():
                    raise ApprovalLost(refusal_reason)
                commits = compose_commits(request, place, requirement_file)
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
