"""The five conditions that make a Request small, i.e. realized without the human.

They are those of ADR94 and ADR102, the rule that the human approved. The architect never decides whether a Request is
small: it declares separate facts, and the conditions are derived here from them and from the files as they are now. The
statements and the reasons are in Italian, because they are written in the section of the Request.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from judgment_conversations import ChangedObject, Reading, RequestProposal, single_line
from project_files import FileReader, Project
from requirement_file import derived_requirements, reusable_requirement
from vision_points import OpenPoint, open_points, points_of_request
from work_package import REQUIREMENTS_FOLDER

ARCHITECTURE_INDEX = Path("architecture", "INDEX.md")
VIEWPOINTS_FOLDER = Path("architecture", "viewpoints")
# The changes that do not count as another object, with the folder of the object that each of them can concern.
UNCOUNTED_CHANGES = {
    "requirement-status": REQUIREMENTS_FOLDER,
    "task-cell": REQUIREMENTS_FOLDER,
    "viewpoint-update": VIEWPOINTS_FOLDER,
}
ONE_REQUIREMENT = "diventa un solo requirement"
NO_OPEN_CHOICE = "non contiene una scelta aperta"
NO_OTHER_OBJECT = "non cambia un altro oggetto di `architecture/`"
NO_OPEN_POINT = "non dipende da un punto aperto"
NO_BLOCKING_POINT = "il lettore cieco non trova punti `blocking`"


@dataclass(frozen=True)
class Condition:
    """`is_true` is None when nobody verified the condition."""
    statement: str
    is_true: bool | None
    reasons: tuple[str, ...] = ()


def condition_without(statement: str, contrary_reasons: Sequence[str]) -> Condition:
    return Condition(statement, not contrary_reasons, tuple(contrary_reasons))


def is_small(conditions: Sequence[Condition]) -> bool:
    return all(condition.is_true for condition in conditions)


class RequestConditions:
    """`listed_points` are the open points whose numbers the architect received."""

    def __init__(self, request_project: str, request_id: str, projects: dict[str, str], listed_points: Sequence[OpenPoint]):
        self.request_project = request_project
        self.request_id = request_id
        self.projects = projects
        self.listed_points = listed_points

    def conditions_of(self, proposal: RequestProposal, reading: Reading | None) -> list[Condition]:
        """The five conditions, read against the files as they are now."""
        return [*self.conditions_before_reading(proposal), reading_condition(reading)]

    def conditions_before_reading(self, proposal: RequestProposal) -> list[Condition]:
        requirement_count = len(proposal.requirements)
        return [
            condition_without(ONE_REQUIREMENT, [] if requirement_count == 1 else
                              [f"la Request diventa {requirement_count} requirement"]),
            condition_without(NO_OPEN_CHOICE, [single_line(open_choice) for open_choice in proposal.open_choices]),
            condition_without(NO_OTHER_OBJECT, self.other_objects(proposal)),
            condition_without(NO_OPEN_POINT, self.needed_points(proposal)),
        ]

    def exclusion_reasons(self, proposal: RequestProposal) -> list[str]:
        """Why the reader is not worth its cost: another condition is already false."""
        return [reason for condition in self.conditions_before_reading(proposal) for reason in condition.reasons]

    def other_objects(self, proposal: RequestProposal) -> list[str]:
        projects_without_index = sorted({
            requirement.project for requirement in proposal.requirements
            if not self.project_file(requirement.project, ARCHITECTURE_INDEX).is_file()})
        return [
            *(f"il progetto {project_id} non ha ancora `{ARCHITECTURE_INDEX}`" for project_id in projects_without_index),
            *filter(None, map(self.counted_change, proposal.changed_objects)),
            *self.other_requirements(proposal),
        ]

    def other_requirements(self, proposal: RequestProposal) -> list[str]:
        """The requirements that already derive from the Request, unless the proposal can replace the only one."""
        derived = derived_requirements(self.projects, self.request_project, self.request_id)
        project_ids = {requirement.project for requirement in proposal.requirements}
        if any(reusable_requirement(derived, project_id) for project_id in project_ids):
            return []
        return [f"il requirement {requirement.requirement_id} di {requirement.project} deriva già dalla Request"
                for requirement in derived]

    def counted_change(self, changed_object: ChangedObject) -> str:
        """Why the change concerns another object; empty for the changes that do not count."""
        object_name = f"`{changed_object.path}` di {changed_object.project}"
        expected_folder = UNCOUNTED_CHANGES.get(changed_object.change_kind)
        if expected_folder is None:
            return f"il lavoro cambia {object_name}: {single_line(changed_object.change_text)}"
        object_path = Path(changed_object.path.partition("#")[0])
        is_expected = (object_path.parent == expected_folder and object_path.suffix == ".md"
                       and self.project_file(changed_object.project, object_path).is_file())
        return "" if is_expected else (f"{object_name} non è un oggetto esistente di `{expected_folder}/`, "
                                       f"come richiede il tipo `{changed_object.change_kind}`")

    def needed_points(self, proposal: RequestProposal) -> list[str]:
        """The open points on which the Request depends. A Vision that cannot be read can hide one."""
        file_reader = FileReader()
        loom_projects = [Project(project_id, Path(project_root)) for project_id, project_root in self.projects.items()]
        named_points = points_of_request(loom_projects, self.request_project, self.request_id, file_reader)
        chosen_points = [self.listed_points[point_number - 1] for point_number in proposal.existing_points]
        current_points = open_points(Project(self.request_project, self.project_file(self.request_project)), file_reader)
        new_reasons = []
        for new_point in proposal.new_points:
            same_point = next((open_point for open_point in current_points if open_point.asks(new_point.question)), None)
            if same_point:
                chosen_points.append(same_point)
            elif not new_point.is_answered:
                new_reasons.append(f"il punto nuovo «{single_line(new_point.question)}» è aperto")
        point_reasons = [f"il punto «{open_point.question}» di `{self.vision_name(open_point)}` è aperto"
                         for open_point in (*named_points, *chosen_points)]
        unreadable_reasons = [f"i punti di `{self.name_in_project(unreadable_path)}` non si possono leggere"
                              for unreadable_path in file_reader.unreadable_reasons]
        return list(dict.fromkeys([*point_reasons, *new_reasons, *unreadable_reasons]))

    def vision_name(self, open_point: OpenPoint) -> str:
        is_own_project = open_point.project == self.request_project
        return open_point.vision_id if is_own_project else f"{open_point.project}·{open_point.vision_id}"

    def name_in_project(self, unreadable_path: str) -> str:
        """The path without the folders of this PC, which would reach the repository."""
        for project_id, project_root in self.projects.items():
            if Path(unreadable_path).is_relative_to(project_root):
                return f"{project_id}/{Path(unreadable_path).relative_to(project_root).as_posix()}".removesuffix("/.")
        return Path(unreadable_path).name

    def project_file(self, project_id: str, relative_path: Path = Path()) -> Path:
        return Path(self.projects[project_id]) / relative_path


def reading_condition(reading: Reading | None) -> Condition:
    if reading is None:
        return Condition(NO_BLOCKING_POINT, None)
    blocking_count = len(reading.blocking_points)
    return condition_without(NO_BLOCKING_POINT, [f"l'ultima lettura ne ha trovati {blocking_count}"] if blocking_count else [])
