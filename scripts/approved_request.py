"""An approved Request with the requirement that realizes it, as whoever does the work finds them in the files.

The cell Esito links the requirement, which can be in another project. The declared objects and the delegated points are
the ones of the judgment, in the section of the Request.
"""

import re
from dataclasses import dataclass
from pathlib import Path

from job_queue import WrongUsage
from judgment_section import judgment_lists
from judgment_conversations import ChangedObject
from repository_file import InvalidRequest, RepositoryFile
from request_conditions import VIEWPOINTS_FOLDER
from requirement_file import SATISFIED_STATE, STATE_COLUMN, TEXT_COLUMN, requirement_cells, verification_text
from work_request import APPROVE_ACTION, ARCHITECTURE_FOLDER, WorkRequest, action_names, is_approved, request_section

REQUEST_NAME = re.compile(r"([\w.-]+)·(RQ[1-9]\d*)")
REQUIREMENT_LINK = re.compile(r"\]\(([^)#\s]*requirements/[^)#\s/]+\.md)#(R\d+)\)")


class ApprovalLost(Exception):
    """The Request was approved when the work began, and is not any more."""


@dataclass(frozen=True)
class RequirementPlace:
    project_id: str
    project_root: Path
    relative_path: str
    requirement_id: str

    @property
    def requirement_name(self) -> str:
        return f"{self.project_id}·{self.requirement_id}"

    @property
    def file_path(self) -> Path:
        return self.project_root / self.relative_path

    def read_file(self) -> RepositoryFile:
        return RepositoryFile(self.project_root, self.relative_path)


class ApprovedRequest:
    """`request_name` is `<project>·RQ<n>`. The file of the Requests is read when the object is created."""

    def __init__(self, request_name: str, projects: dict[str, str]):
        name_match = REQUEST_NAME.fullmatch(request_name)
        if not name_match:
            raise WrongUsage(f"not a Request, as <project>·RQ<n>: {request_name}")
        self.project_id, self.request_id = name_match.groups()
        if self.project_id not in projects:
            raise WrongUsage(f"not in the registry: {self.project_id}")
        self.request_name = request_name
        self.projects = projects
        self.project_root = Path(projects[self.project_id]).resolve()
        self.work_request = WorkRequest(self.project_root, self.request_id)

    def refusal_reason(self) -> str:
        """Why nobody can realize the Request now; empty when somebody can."""
        return self.work_request.unavailable_reason("taken") or self.approval_refusal()

    def rejection_refusal(self) -> str:
        """Why the human cannot reject the work, delivered or only approved; empty when they can."""
        expected_status = "closed" if self.work_request.status == "closed" else "taken"
        return self.work_request.unavailable_reason(expected_status) or self.approval_refusal()

    def approval_refusal(self) -> str:
        if not is_approved(self.work_request.outcome_text):
            return "it is not approved"
        try:
            place = self.requirement_place()
        except InvalidRequest as error:
            return str(error)
        return "" if requirement_cells(place.read_file().original_text, place.requirement_id) else (
            f"{place.relative_path} has no {place.requirement_id}")

    @property
    def approval_number(self) -> int:
        """How many times the Request was approved: unlike a date, it tells apart two approvals of one day."""
        return action_names(self.work_request.outcome_text).count(APPROVE_ACTION) if self.work_request.request_row else 0

    def requirement_place(self) -> RequirementPlace:
        """The requirement that the row links, the last one when a judgment has added another."""
        found_links = REQUIREMENT_LINK.findall(self.work_request.outcome_text)
        if not found_links:
            raise InvalidRequest("its row links no requirement")
        link_path, requirement_id = found_links[-1]
        file_path = (self.project_root / ARCHITECTURE_FOLDER / link_path).resolve()
        for project_id, project_root in self.projects.items():
            if file_path.is_relative_to(Path(project_root).resolve() / ARCHITECTURE_FOLDER):
                resolved_root = Path(project_root).resolve()
                return RequirementPlace(project_id, resolved_root, file_path.relative_to(resolved_root).as_posix(),
                                        requirement_id)
        raise InvalidRequest(f"its requirement is in no project of the registry: {link_path}")

    def requirement_texts(self) -> tuple[str, str, str]:
        """The text of the requirement, its state and its verification."""
        place = self.requirement_place()
        file_text = place.read_file().original_text
        cells = requirement_cells(file_text, place.requirement_id)
        return cells.get(TEXT_COLUMN, ""), cells.get(STATE_COLUMN, ""), verification_text(file_text, place.requirement_id)

    def is_satisfied(self) -> bool:
        return self.requirement_texts()[1].startswith(SATISFIED_STATE)

    def declared_objects(self) -> list[ChangedObject]:
        return self.judgment_lists()[0]

    def delegated_points(self) -> list[str]:
        return self.judgment_lists()[1]

    def judgment_lists(self) -> tuple[list[ChangedObject], list[str]]:
        return judgment_lists(request_section(self.work_request.original_text, self.request_id))

    def writable_objects(self) -> list[tuple[Path, str]]:
        """The declared viewpoints, with what changes in each: whoever does the work writes no other object."""
        return [(Path(self.projects[declared.project]).resolve() / declared.path.partition("#")[0], declared.change_text)
                for declared in self.declared_objects()
                if declared.project in self.projects and Path(declared.path).parent == VIEWPOINTS_FOLDER]

    def unwritten_objects(self) -> list[ChangedObject]:
        """The other declared changes, i.e. the states and the cells Task of other requirements."""
        return [declared for declared in self.declared_objects() if Path(declared.path).parent != VIEWPOINTS_FOLDER]
