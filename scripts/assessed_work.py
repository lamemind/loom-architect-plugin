"""A concluded work as an Assessment reads it: its record, its requirements with their verification, and what surrounds them."""

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path

from package_states import ASSESSING, OpenRecord, RecordReader
from project_files import FileReader, Project, front_matter, read_text
from requirement_file import SOURCE_COLUMN, TEXT_COLUMN, requirement_cells, verification_text
from work_package import (
    ARCHITECTURE_FOLDER, PACKAGE_NAME, InvalidWorkPackage, PackageRequirement, WorkPackage, load_work_package,
)

DESIGN_LINK = re.compile(r"\]\(([^)\s#]*(?:architecture-visions|architecture-definition-documents)/[^)\s#]+\.md)")
RULE_FOLDERS = ("principles", "standards-library")
DRAFT_STATUS = "draft"


@dataclass(frozen=True)
class WorkRequirement:
    """Its state is left out: whoever did the work has declared it."""
    place: PackageRequirement
    requirement_text: str
    source_text: str
    verification_text: str

    @property
    def name(self) -> str:
        return f"{self.place.project_id}·{self.place.requirement_id}"


@dataclass(frozen=True)
class AssessedWork:
    record: OpenRecord
    work_package: WorkPackage
    requirements: tuple[WorkRequirement, ...]

    @property
    def package_name(self) -> str:
        return self.record.package_name

    @property
    def project_roots(self) -> dict[str, Path]:
        """The projects with the work, the roadmap and the requirements."""
        return self.work_package.involved_projects

    @property
    def roadmap_root(self) -> Path:
        return self.work_package.registered_roots[self.record.roadmap_project]

    @property
    def requirements_digest(self) -> str:
        """What tells whether the requirements are still those that an Assessment has proved."""
        proved_texts = [(found.name, found.requirement_text, found.verification_text) for found in self.requirements]
        return hashlib.sha256(json.dumps(proved_texts, ensure_ascii=False).encode("utf-8")).hexdigest()

    def design_paths(self) -> list[Path]:
        """The Visions and the Definition Documents that the record links."""
        roadmap_folder = self.work_package.roadmap_path.parent
        linked_paths = [(roadmap_folder / link_target).resolve() for link_target
                        in DESIGN_LINK.findall(self.record.package_row.record_text)]
        return [linked_path for linked_path in dict.fromkeys(linked_paths) if linked_path.is_file()]

    def rule_paths(self) -> list[Path]:
        """The principles and the standards of the projects of the work, except those still in draft."""
        return [rule_path for project_root in self.project_roots.values() for folder_name in RULE_FOLDERS
                for rule_path in sorted((project_root / ARCHITECTURE_FOLDER / folder_name).glob("*.md"))
                if front_matter(read_text(rule_path)).get("status") != DRAFT_STATUS]

    def quotable_texts(self) -> list[str]:
        """The texts that can leave a part of a requirement to another work."""
        return [self.record.package_row.record_text, *map(read_text, self.design_paths()),
                *(requirement_text for found in self.requirements
                  for requirement_text in (found.requirement_text, found.verification_text))]


def read_record(package_name: str, projects: dict[str, str]) -> OpenRecord:
    """InvalidWorkPackage when the record does not exist, or when its state is not known."""
    name_parts = PACKAGE_NAME.fullmatch(package_name)
    if name_parts is None or name_parts[1] not in projects:
        raise InvalidWorkPackage(f"not <project of the registry>/<number of a work package>: {package_name}")
    loom_projects = [Project(project_id, Path(project_root)) for project_id, project_root in projects.items()]
    return RecordReader(loom_projects, FileReader()).named_record(*name_parts.groups())


def read_work(record: OpenRecord, projects: dict[str, str]) -> AssessedWork:
    """InvalidWorkPackage when a requirement of the record cannot be read."""
    work_package = load_work_package(record.package_name, projects)
    return AssessedWork(record, work_package, tuple(map(read_requirement, work_package.requirements)))


def read_requirement(place: PackageRequirement) -> WorkRequirement:
    file_text = place.file_path.read_text(encoding="utf-8")
    cells = requirement_cells(file_text, place.requirement_id)
    return WorkRequirement(place, cells.get(TEXT_COLUMN, ""), cells.get(SOURCE_COLUMN, ""),
                           verification_text(file_text, place.requirement_id))


def is_to_assess(record: OpenRecord) -> bool:
    return record.state == ASSESSING
