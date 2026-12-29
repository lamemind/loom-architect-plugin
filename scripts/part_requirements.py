"""The requirements of a part, each with its text, its source and the elements of `## La verifica` that name it.

The format of the files is the one of formats/architecture-requirements-repository.md.
"""

import re
from dataclasses import dataclass
from pathlib import Path

from part_files import ArchitecturePart
from requirement_file import SOURCE_COLUMN, TEXT_COLUMN, VERIFICATION_TITLE, requirement_texts
from work_package import ID_COLUMN, named_requirements, requirement_rows
from work_request import section_bounds

CODE_FENCE = "```"
LIST_START = re.compile(r"[-*] |\d+\. ")
ITEM_START = re.compile(rf"{LIST_START.pattern}|\|")
COMMENT_OF_REQUIREMENT = re.compile(r"#+\s*(?:[Dd]a\s+)?[`*]*(?:[\w.-]+·)?R\d+\b")
COMMENT_MARK = re.compile(r"^#+\s*", re.MULTILINE)


@dataclass(frozen=True)
class PartRequirement:
    requirement_address: str
    requirement_text: str
    source_text: str
    verification_items: tuple[str, ...]


def section_text(file_text: str, section_title: str) -> str:
    """What follows the heading of a section; empty without the section."""
    found_bounds = section_bounds(file_text, section_title)
    return "\n".join(file_text.split("\n")[found_bounds[0] + 1:found_bounds[1]]) if found_bounds else ""


class ItemCollector:
    """Divides `## La verifica` into its elements: the entries of a list with their indented lines, the rows of a table,
    the paragraphs, and in a block of commands every comment that begins with the id of a requirement, with the lines up
    to a blank one."""

    def __init__(self) -> None:
        self.found_items: list[str] = []
        self.item_lines: list[str] = []
        self.is_in_commands = False

    def close_item(self) -> None:
        if item_text := "\n".join(self.item_lines).rstrip():
            self.found_items.append(item_text)
        self.item_lines = []

    def add_line(self, line_text: str) -> None:
        if line_text.startswith(CODE_FENCE):
            self.close_item()
            self.is_in_commands = not self.is_in_commands
        elif self.is_in_commands:
            self.add_command_line(line_text)
        else:
            self.add_text_line(line_text)

    def add_command_line(self, line_text: str) -> None:
        if not line_text.strip() or COMMENT_OF_REQUIREMENT.match(line_text):
            self.close_item()
        if line_text.strip():
            self.item_lines.append(line_text)

    def add_text_line(self, line_text: str) -> None:
        is_in_list = bool(self.item_lines) and LIST_START.match(self.item_lines[0]) is not None
        if not line_text.strip():
            if is_in_list:  # an indented line can still follow
                self.item_lines.append("")
            else:
                self.close_item()
            return
        follows_blank = bool(self.item_lines) and not self.item_lines[-1]
        if ITEM_START.match(line_text) or follows_blank and not line_text.startswith("  "):
            self.close_item()
        self.item_lines.append(line_text)


def verification_items(section_lines: list[str]) -> list[str]:
    item_collector = ItemCollector()
    for line_text in section_lines:
        item_collector.add_line(line_text)
    item_collector.close_item()
    return item_collector.found_items


def names_requirement(searched_text: str, own_project: str, requirement_address: str) -> bool:
    """Whether a text names the requirement, alone or inside «da R<n> a R<m>». An id without a project has the project
    of the id before it, or the one of the file."""
    project_name, _, requirement_id = requirement_address.partition("·")
    # a range can continue on the next line of a comment
    named_ids, ranged_ids = named_requirements(COMMENT_MARK.sub("", searched_text), own_project)
    return (project_name, int(requirement_id[1:])) in named_ids | ranged_ids


def find_requirement(project_root: Path, requirement_address: str) -> PartRequirement | None:
    project_name, _, requirement_id = requirement_address.partition("·")
    for file_text in requirement_texts(project_root).values():
        for row in requirement_rows(file_text):
            if row.cells[ID_COLUMN] != requirement_id or TEXT_COLUMN not in row.cells:
                continue
            found_items = verification_items(section_text(file_text, VERIFICATION_TITLE).split("\n"))
            return PartRequirement(
                requirement_address, row.cells[TEXT_COLUMN], row.cells.get(SOURCE_COLUMN, ""),
                tuple(item_text for item_text in found_items
                      if names_requirement(item_text, project_name, requirement_address)))
    return None


def part_requirements(architecture_part: ArchitecturePart) -> dict[str, PartRequirement | None]:
    """The requirements of the part by address, in its order; None for one that no file holds."""
    root_paths = {project.project_name: project.root_path for project in architecture_part.loom_projects}
    return {
        address: find_requirement(root_paths[project_name], address)
        if (project_name := address.partition("·")[0]) in root_paths else None
        for address in architecture_part.part_data["requirements"]
    }
