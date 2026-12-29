"""The part of an architecture that an agent is designing: its Vision, its folder, and the data that the folder holds.

A Vision has one part at a time, in `architecture/views/<slug>/` of its project, with the slug of the file of the Vision.
"""

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from project_files import Project, find_registry, load_projects
from project_visions import VISION_FILE, vision_file_names
from vision_points import PAGES_FOLDER, VISIONS_FOLDER

PART_FILE = "part.json"
REQUIREMENT_ADDRESS = re.compile(r"[\w.-]+·R[1-9]\d*")
OBJECT_ADDRESS = re.compile(r"[\w.-]+/architecture/\S+")


class InvalidPart(Exception):
    """The tests of the part cannot run: the message says what is missing or malformed."""


# <editor-fold desc="The form of the data">
def is_text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def list_of(is_valid: Callable[[object], bool]) -> Callable[[object], bool]:
    return lambda value: isinstance(value, list) and all(map(is_valid, value))


def object_with(*field_names: str) -> Callable[[object], bool]:
    return lambda value: isinstance(value, dict) and all(is_text(value.get(field_name)) for field_name in field_names)


def matching(address_pattern: re.Pattern[str]) -> Callable[[object], bool]:
    return lambda value: isinstance(value, str) and address_pattern.fullmatch(value) is not None


PART_FIELDS: dict[str, tuple[Callable[[object], bool], str]] = {
    "title": (is_text, "a text"),
    "requirements": (lambda value: bool(value) and list_of(matching(REQUIREMENT_ADDRESS))(value),
                     "a list of `<project>·R<n>`, with at least one"),
    "limits": (list_of(object_with("point", "text")), "a list of objects with the texts `point` and `text`"),
    "terms": (list_of(is_text), "a list of texts"),
    "hasPage": (lambda value: isinstance(value, bool), "true or false"),
    "objects": (list_of(matching(OBJECT_ADDRESS)), "a list of `<project>/architecture/…`"),
    "decidedAlone": (list_of(is_text), "a list of texts"),
    "delegated": (list_of(is_text), "a list of texts"),
    "againstFactors": (list_of(is_text), "a list of texts"),
    "budget": (is_text, "a text"),
    "margin": (is_text, "a text"),
    "removes": (is_text, "a text"),
    "record": (object_with("project", "order", "title", "description"),
               "an object with the texts `project`, `order`, `title` and `description`"),
}


def read_json(file_path: Path) -> object:
    try:
        return json.loads(file_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise InvalidPart(f"{file_path} is not readable: {error}") from None


def read_part_data(file_path: Path) -> dict:
    part_data = read_json(file_path)
    if not isinstance(part_data, dict):
        raise InvalidPart(f"{file_path} is not an object")
    faults = [f"`{field_name}` is not {expected_form}" if field_name in part_data else f"`{field_name}` is missing"
              for field_name, (is_valid, expected_form) in PART_FIELDS.items()
              if not is_valid(part_data.get(field_name))]
    if faults:
        raise InvalidPart(f"{file_path}: {'; '.join(faults)}")
    return part_data
# </editor-fold>


@dataclass(frozen=True)
class ArchitecturePart:
    loom_projects: tuple[Project, ...]
    vision_project: Project
    vision_id: str
    vision_path: Path
    folder_path: Path
    part_data: dict

    @property
    def part_address(self) -> str:
        return f"{self.vision_project.project_name}·{self.vision_id}"


def registry_projects(given_registry: str | None) -> tuple[Project, ...]:
    try:
        return tuple(load_projects(find_registry(given_registry)))
    except SystemExit as error:  # its exit code would be the one of a test that is not green
        raise InvalidPart(str(error)) from None


def load_part(loom_projects: tuple[Project, ...], project_id: str, vision_id: str) -> ArchitecturePart:
    vision_project = next((project for project in loom_projects if project.project_name == project_id), None)
    if vision_project is None:
        raise InvalidPart(f"project missing from the registry: {project_id}")
    file_names = [file_name for file_name in vision_file_names(vision_project.root_path)
                  if VISION_FILE.match(file_name)[1] == vision_id]
    if len(file_names) != 1:
        raise InvalidPart(f"{project_id} has {len(file_names)} files of the Vision {vision_id} in {VISIONS_FOLDER}/")
    folder_path = vision_project.root_path / PAGES_FOLDER / VISION_FILE.match(file_names[0])[3]
    return ArchitecturePart(loom_projects, vision_project, vision_id,
                            vision_project.root_path / VISIONS_FOLDER / file_names[0], folder_path,
                            read_part_data(folder_path / PART_FILE))
