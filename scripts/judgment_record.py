"""What a judgment leaves in the files: a small Request approved, one that is not small, or a proposal to discard it.

Nothing is written before the last reading. An approval is a requirement, the action in the row of the Request and the
job that realizes it: a failure undoes with new commits what was already committed, so that none of the three stays
without the others. With two repositories the requirement comes first, because the approval links it.
"""

import os
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from delivery_job import hold_delivery
from job_queue import HeldJob
from judgment_conversations import RequestProposal, single_line
from judgment_section import JudgmentBlock, quoted, with_discard_proposal, with_judgment
from project_files import FileReader, Project
from repository_file import (
    FileChange, InvalidRequest, RepositoryFile, RequestChanged, commit_changes, undo_commit,
)
from request_closing import push_result
from request_conditions import Condition, RequestConditions, is_small
from request_examination import ExaminedRequest, FormRefused
from requirement_file import (
    RequirementEntry, derived_requirements, is_repeated, new_file_text, next_requirement_id, reusable_requirement,
    with_requirement,
)
from vision_point_rows import PointRow, with_needing_request, with_new_points
from vision_points import VISIONS_FOLDER, OpenPoint, open_points
from work_package import REQUIREMENTS_FOLDER
from work_request import (
    APPROVE_ACTION, ARCHITECTURE_FOLDER, WORK_REQUESTS_PATH, WorkRequest, action_entry, with_entry, with_status,
)

APPROVAL_RULE = "regola di ADR94"
MAX_WAIT_SECONDS = 600
MAX_WRITES = 5


class NumberTaken(Exception):
    """Another session wrote the same number while the requirement was being committed."""


@dataclass(frozen=True)
class PlacedRequirement:
    """The requirement of a small Request, in its file and with its number."""
    project: str
    project_root: Path
    relative_path: str
    entry: RequirementEntry

    @property
    def requirement_id(self) -> str:
        return self.entry.requirement_id

    def link_from(self, folder_path: Path, own_project: str) -> str:
        """The link for a file of `folder_path`; the text names the project when it is not the one of that file."""
        link_text = self.requirement_id if self.project == own_project else f"{self.project}·{self.requirement_id}"
        return f"[{link_text}]({relative_link(self.project_root / self.relative_path, folder_path)}#{self.requirement_id})"

    def file_change(self) -> FileChange:
        requirement_file = RepositoryFile(self.project_root, self.relative_path)
        file_text = requirement_file.original_text or new_file_text(Path(self.relative_path).stem, APPROVAL_RULE)
        return FileChange(requirement_file, with_requirement(file_text, self.entry))


def relative_link(target_path: Path, folder_path: Path) -> str:
    return Path(os.path.relpath(target_path, folder_path)).as_posix()


class JudgmentRecord:
    """Writes the outcome of the examination of one Request, and pushes its commits.

    `conditions` holds the project of the Request, the registry and the points that the architect received.
    """

    def __init__(self, work_request: WorkRequest, conditions: RequestConditions, shuttle_home: Path, registry_path: Path):
        self.work_request = work_request
        self.conditions = conditions
        self.shuttle_home = shuttle_home
        self.registry_path = registry_path
        self.project_id = conditions.request_project
        self.project_root = work_request.project_root
        self.request_name = f"{self.project_id}·{work_request.request_id}"

    # <editor-fold desc="The form">
    def requirement_refusal(self, proposal: RequestProposal) -> str:
        """What the hooks refuse of the texts that an approval would commit, before a reader judges them."""
        requirement = self.placed_requirement(proposal)
        request_changes = self.request_changes(ExaminedRequest(proposal, (), None), "", [], requirement)
        return self.hook_refusal([[requirement.file_change()], request_changes])

    def record_refusal(self, examined_request: ExaminedRequest, architect_session: str) -> str:
        """What the hooks refuse of the texts of a Request that is not small, or that must be discarded."""
        if examined_request.proposal.is_discard:
            return self.hook_refusal([self.discard_changes(examined_request.proposal, architect_session)])
        return self.hook_refusal([self.request_changes(
            examined_request, architect_session, self.conditions_of(examined_request))])

    @staticmethod
    def hook_refusal(change_groups: Sequence[Sequence[FileChange]]) -> str:
        refusal_texts = [file_changes[0].changed_file.pre_commit_refusal(file_changes) for file_changes in change_groups]
        return "\n".join(filter(None, refusal_texts))
    # </editor-fold>

    # <editor-fold desc="The outcomes">
    def conditions_of(self, examined_request: ExaminedRequest) -> list[Condition]:
        return self.conditions.conditions_of(examined_request.proposal, examined_request.final_reading)

    def write_outcome(self, examined_request: ExaminedRequest, architect_session: str) -> str:
        """Writes what the examination found, read again against the files as they are now, and returns the last line of
        the output. RequestChanged when the row or the section of the Request changed since the examination began."""
        for _ in range(MAX_WRITES):
            self.wait_for_commits(self.files_to_write(examined_request))
            try:
                if examined_request.proposal.is_discard:
                    return self.propose_discard(examined_request.proposal, architect_session)
                conditions = self.conditions_of(examined_request)
                if is_small(conditions):
                    return self.approve(examined_request, architect_session, conditions)
                return self.keep_in_vision(examined_request, architect_session, conditions)
            except (RequestChanged, NumberTaken) as error:  # the next wait raises when it was the Request that changed
                print(f"written again: {error}")
        raise InvalidRequest(f"the files changed during {MAX_WRITES} writes")

    def approve(self, examined_request: ExaminedRequest, architect_session: str, conditions: list[Condition]) -> str:
        requirement = self.placed_requirement(examined_request.proposal)
        requirement_change = requirement.file_change()
        request_changes = self.request_changes(examined_request, architect_session, conditions, requirement)
        approval_message = f"{self.work_request.commit_subject}, approved as {requirement.requirement_id}"
        if requirement_change.is_empty:  # an approval given again on the same text
            commits = [(request_changes, approval_message)]
        elif requirement.project_root == self.project_root:
            commits = [([*request_changes, requirement_change], approval_message)]
        else:
            commits = [([requirement_change], f"requirement: {requirement.requirement_id} from {self.request_name}"),
                       (request_changes, approval_message)]
        held_job = hold_delivery(self.shuttle_home, requirement.project_root, self.request_name, self.registry_path)
        try:
            self.commit_together(commits, requirement, held_job)
        finally:
            held_job.drop()
        push_outcomes = [push_result(file_changes[0].changed_file) for file_changes, _ in commits]
        return (f"approved  {self.work_request.request_address}  {requirement.project}·{requirement.requirement_id}  "
                f"{', '.join(push_outcomes)}")

    def commit_together(self, commits: Sequence[tuple[list[FileChange], str]], requirement: PlacedRequirement,
                        held_job: HeldJob) -> None:
        """Every commit and the job, or none of them, also after a signal."""
        started_changes: list[list[FileChange]] = []
        try:
            for file_changes, commit_message in commits:
                started_changes.append(file_changes)
                if hook_refusal := commit_changes(file_changes, commit_message):
                    raise FormRefused(hook_refusal)
            if is_repeated(requirement.project_root, requirement.requirement_id):
                raise NumberTaken(f"{requirement.requirement_id} is also the number of another requirement")
            held_job.release()
        except BaseException:
            for file_changes in reversed(started_changes):
                undo_commit(file_changes, f"{self.work_request.commit_subject}, approval not completed")
            raise

    def keep_in_vision(self, examined_request: ExaminedRequest, architect_session: str, conditions: list[Condition]) -> str:
        self.commit_request(self.request_changes(examined_request, architect_session, conditions), "not small")
        return f"not-small  {self.work_request.request_address}  {push_result(self.work_request)}"

    def propose_discard(self, proposal: RequestProposal, architect_session: str) -> str:
        self.commit_request(self.discard_changes(proposal, architect_session), "proposed to discard")
        return f"discard-proposed  {self.work_request.request_address}  {push_result(self.work_request)}"

    def commit_request(self, file_changes: list[FileChange], outcome_text: str) -> None:
        if hook_refusal := commit_changes(file_changes, f"{self.work_request.commit_subject}, {outcome_text}"):
            raise FormRefused(hook_refusal)
    # </editor-fold>

    # <editor-fold desc="The changes">
    def placed_requirement(self, proposal: RequestProposal) -> PlacedRequirement:
        """The only requirement of the proposal, with the number and the file of the one that it replaces, if any."""
        requirement = proposal.requirements[0]
        project_root = Path(self.conditions.projects[requirement.project]).resolve()
        derived = derived_requirements(self.conditions.projects, self.project_id, self.work_request.request_id)
        replaced_requirement = reusable_requirement(derived, requirement.project)
        if replaced_requirement:
            relative_path, requirement_id = replaced_requirement.relative_path, replaced_requirement.requirement_id
        else:
            relative_path = (REQUIREMENTS_FOLDER / f"{requirement.feature}.md").as_posix()
            requirement_id = next_requirement_id(project_root)
        request_text = self.work_request.request_id if requirement.project == self.project_id else self.request_name
        source_path = relative_link(self.project_root / WORK_REQUESTS_PATH, project_root / REQUIREMENTS_FOLDER)
        return PlacedRequirement(requirement.project, project_root, relative_path, RequirementEntry(
            requirement_id, requirement.requirement_text, f"[{request_text}]({source_path})", requirement.missing_behavior,
            requirement.verification_text))

    def request_changes(self, examined_request: ExaminedRequest, architect_session: str, conditions: list[Condition],
                        requirement: PlacedRequirement | None = None) -> list[FileChange]:
        """The changes in the project of the Request: with a requirement they approve it."""
        final_reading = examined_request.final_reading
        requirement_link = (requirement.link_from(self.project_root / ARCHITECTURE_FOLDER, self.project_id)
                            if requirement else "")
        judgment_block = JudgmentBlock(
            requirement_link, architect_session, tuple(reading.session_id for reading in examined_request.readings), conditions,
            examined_request.blocking_points, final_reading.delegated_points if final_reading else (),
            examined_request.proposal.changed_objects)
        new_text = with_judgment(self.work_request.original_text, self.work_request.request_id, judgment_block)
        if requirement:
            new_text = with_status(new_text, self.work_request.request_id, "taken", self.approved_outcome(requirement_link))
        return [FileChange(self.work_request, new_text),
                *self.changed_visions(*self.points_to_write(examined_request, requirement))]

    def approved_outcome(self, requirement_link: str) -> str:
        outcome_text = self.work_request.outcome_text
        if requirement_link not in outcome_text:
            outcome_text = with_entry(outcome_text, requirement_link)
        return with_entry(outcome_text, action_entry(APPROVE_ACTION, APPROVAL_RULE))

    def points_to_write(self, examined_request: ExaminedRequest, requirement: PlacedRequirement | None = None
                        ) -> tuple[list[OpenPoint], list[PointRow]]:
        """The open points that the Request needs, and the rows of the new ones, which its own Vision receives. Only the
        requirement of a small Request answers a point."""
        proposal = examined_request.proposal
        project_points = open_points(Project(self.project_id, self.project_root), FileReader())
        needed_points = [self.conditions.listed_points[point_number - 1] for point_number in proposal.existing_points]
        new_rows = []
        covering_link = requirement.link_from(self.project_root / VISIONS_FOLDER, self.project_id) if requirement else ""
        proposed_rows = [
            *(PointRow(single_line(new_point.question), object_cell(new_point.changed_object),
                       self.work_request.request_id, covering_link if new_point.is_answered else "")
              for new_point in proposal.new_points),
            *(PointRow(quoted(blocking_point.question), self.requirement_file_cell(proposal), self.work_request.request_id)
              for blocking_point in examined_request.blocking_points)]
        for proposed_row in proposed_rows:
            same_point = next((point for point in project_points if point.asks(proposed_row.question)), None)
            if same_point:
                needed_points.append(same_point)
            else:
                new_rows.append(proposed_row)
        return needed_points, new_rows

    def changed_visions(self, needed_points: list[OpenPoint], new_rows: list[PointRow]) -> list[FileChange]:
        own_vision = self.work_request.vision_path
        found_changes = []
        for vision_path in dict.fromkeys([own_vision, *(needed_point.path for needed_point in needed_points)]):
            vision_file = RepositoryFile(self.project_root, vision_path)
            new_text = with_new_points(vision_file.original_text, new_rows if vision_path == own_vision else [])
            for needed_point in needed_points:
                if needed_point.path == vision_path:
                    new_text = with_needing_request(new_text, needed_point, self.work_request.request_id)
            found_changes.append(FileChange(vision_file, new_text))
        return [vision_change for vision_change in found_changes if not vision_change.is_empty]

    def requirement_file_cell(self, proposal: RequestProposal) -> str:
        requirement = proposal.requirements[0]
        project_note = "" if requirement.project == self.project_id else f" di {requirement.project}"
        return f"`{(REQUIREMENTS_FOLDER / requirement.feature).as_posix()}.md`{project_note}"

    def discard_changes(self, proposal: RequestProposal, architect_session: str) -> list[FileChange]:
        request_id = self.work_request.request_id
        with_proposal = with_discard_proposal(self.work_request.original_text, request_id, proposal, architect_session)
        return [FileChange(self.work_request,
                           with_status(with_proposal, request_id, "proposed", self.work_request.outcome_text))]
    # </editor-fold>

    # <editor-fold desc="The other sessions">
    def files_to_write(self, examined_request: ExaminedRequest) -> list[RepositoryFile]:
        """Every file that a commit can hold; a commit holds whole files, with what another session left in them."""
        proposal = examined_request.proposal
        if proposal.is_discard:
            return [self.work_request]
        needed_points, _ = self.points_to_write(examined_request)
        vision_paths = dict.fromkeys([self.work_request.vision_path, *(needed_point.path for needed_point in needed_points)])
        found_files = [self.work_request, *(RepositoryFile(self.project_root, vision_path) for vision_path in vision_paths)]
        if examined_request.final_reading:
            requirement = self.placed_requirement(proposal)
            found_files.append(RepositoryFile(requirement.project_root, requirement.relative_path))
        return found_files

    @staticmethod
    def wait_for_commits(repository_files: Sequence[RepositoryFile]) -> None:
        """Waits until no file has a change that its session has not committed; InvalidRequest when one keeps it."""
        deadline = time.monotonic() + MAX_WAIT_SECONDS
        while pending_paths := [repository_file.relative_path for repository_file in repository_files
                                if not repository_file.reload_committed()]:
            if time.monotonic() >= deadline:
                raise InvalidRequest(f"a change of another session is not committed: {', '.join(pending_paths)}")
            time.sleep(1)
    # </editor-fold>


def object_cell(changed_object: str) -> str:
    return f"`{single_line(changed_object).replace('`', '')}`"
