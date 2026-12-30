"""The areas that a project declares for its Requests, in the file architecture/standards-library/request-routing.md.

The text of the file belongs to the human, and reaches whole the conversation that assigns a Request. A command reads the
names of the areas and the cells Vision alone, and writes nothing but an empty cell Vision. The id in that cell is the
link between an area and its Vision, because a name can change.
"""

import re
from dataclasses import dataclass
from pathlib import Path

from change_request import open_fences, split_front_matter
from project_files import front_matter
from project_visions import Vision
from repository_file import InvalidRequest, RepositoryFile
from vision_points import LINK_TARGET, VISIONS_FOLDER
from work_request import CELL_BORDER

ROUTING_PATH = "architecture/standards-library/request-routing.md"
ROUTING_FOLDER = Path(ROUTING_PATH).parent.as_posix()
USED_STATUS = "approved"
AREA_COLUMNS = ["Area", "Comprende", "Non comprende", "Vision"]
AREAS_HEADER = f"| {' | '.join(AREA_COLUMNS)} |"
NEW_VISION_CHOICE = "new"
VISION_ID = re.compile(r"(?<![\w·])AV[1-9]\d*(?!\w)")
VISION_LINK_START = f"](../{Path(VISIONS_FOLDER).name}/"
# A conversation indicates an area by its name, in the field that also holds the id of a Vision or the word for a new one.
RESERVED_NAME = re.compile(rf"{NEW_VISION_CHOICE}|AV\d+", re.IGNORECASE)
INDENTED_CODE = ("    ", "\t")
COLUMN_MARK = re.compile(r":?-+:?")
TABLE_END = re.compile(r"\s*$| {0,3}(#{1,6} |```|~~~)")


@dataclass(frozen=True)
class RequestArea:
    name: str
    vision_id: str  # empty until the first Request of the area creates its Vision
    line_index: int

    @property
    def name_key(self) -> str:
        return self.name.casefold()


@dataclass(frozen=True)
class DeclaredAreas:
    """The file as it was read, with the areas of its table."""
    file_text: str
    routing_text: str
    areas: tuple[RequestArea, ...]

    def area_named(self, area_name: str) -> RequestArea | None:
        return next((area for area in self.areas if area.name == area_name), None)

    def unlisted_visions(self, visions: list[Vision]) -> list[Vision]:
        listed_ids = {area.vision_id for area in self.areas}
        return [vision for vision in visions if vision.vision_id not in listed_ids]

    def with_vision(self, area: RequestArea, vision: Vision) -> str:
        """The file in which the cell Vision of one area holds the link, and nothing else changes."""
        file_lines = self.file_text.split("\n")
        line_parts = CELL_BORDER.split(file_lines[area.line_index])
        line_parts[len(AREA_COLUMNS)] = f" {vision.link_from(ROUTING_FOLDER)} "
        file_lines[area.line_index] = "|".join(line_parts)
        return "\n".join(file_lines)


class RoutingFile(RepositoryFile):
    """The file in the working tree of a project, which may have none."""

    def __init__(self, project_root: Path):
        super().__init__(project_root, ROUTING_PATH)

    @property
    def unix_text(self) -> str:
        return self.original_text.replace("\r\n", "\n")

    @property
    def unused_reason(self) -> str:
        """Why the areas of a file that exists do not count; empty when they do, or when the project has no file."""
        status = front_matter(self.unix_text).get("status")
        return "" if not self.original_text or status == USED_STATUS else f"status {status or 'absent'}"

    def declared_areas(self, visions: list[Vision]) -> DeclaredAreas | None:
        """None when the project declares no area; InvalidRequest, with the reason, when the file cannot be applied."""
        if not self.original_text or self.unused_reason:
            return None
        try:
            _, routing_text = split_front_matter(self.unix_text)
            areas = read_areas(self.unix_text.split("\n"), len(routing_text.split("\n")))
            check_areas(areas, {vision.vision_id for vision in visions})
        except InvalidRequest as error:
            raise InvalidRequest(f"{ROUTING_PATH}: {error}") from None
        return DeclaredAreas(self.original_text, routing_text.strip(), areas)


# <editor-fold desc="The table">
def table_cells(text_line: str) -> list[str]:
    """The cells without the spaces around them; none when the line does not start and end with a border."""
    line_parts = [line_part.strip() for line_part in CELL_BORDER.split(text_line)]
    return line_parts[1:-1] if len(line_parts) > 2 and not (line_parts[0] or line_parts[-1]) else []


def read_areas(file_lines: list[str], body_length: int) -> tuple[RequestArea, ...]:
    """The areas of the only table with their columns, in the last lines of the file: any other table is free text."""
    body_start = len(file_lines) - body_length
    body_lines = file_lines[body_start:]
    header_indexes = [index for index, (line, fence) in enumerate(zip(body_lines, open_fences(body_lines)), body_start)
                      if table_cells(line) == AREA_COLUMNS and not fence and not line.startswith(INDENTED_CODE)]
    if len(header_indexes) != 1:
        raise InvalidRequest(f"expected one table {AREAS_HEADER}, found {len(header_indexes)}")
    marks_index = header_indexes[0] + 1
    column_marks = table_cells("".join(file_lines[marks_index:marks_index + 1]))
    if len(column_marks) != len(AREA_COLUMNS) or not all(map(COLUMN_MARK.fullmatch, column_marks)):
        raise InvalidRequest(f"no line | --- | under {AREAS_HEADER}")
    areas = []
    for line_index, line in enumerate(file_lines[marks_index + 1:], marks_index + 1):
        if TABLE_END.match(line):
            break
        areas.append(read_area(line, line_index))
    if not areas:
        raise InvalidRequest(f"the table {AREAS_HEADER} has no row")
    return tuple(areas)


def read_area(table_line: str, line_index: int) -> RequestArea:
    cells = table_cells(table_line)
    if len(cells) != len(AREA_COLUMNS):
        raise InvalidRequest(f"the row has not {len(AREA_COLUMNS)} cells: {table_line.strip()[:80]}")
    name_cell, *_, vision_cell = cells
    area_name = " ".join(name_cell.replace(r"\|", "|").split())
    if not area_name:
        raise InvalidRequest(f"the area has no name: {table_line.strip()[:80]}")
    if RESERVED_NAME.fullmatch(area_name):
        raise InvalidRequest(f"«{area_name}» cannot be the name of an area")
    vision_ids = set(VISION_ID.findall(vision_cell))
    is_linked_elsewhere = LINK_TARGET.search(vision_cell) and VISION_LINK_START not in vision_cell
    if vision_cell and (len(vision_ids) != 1 or is_linked_elsewhere):
        raise InvalidRequest(f"the cell Vision of «{area_name}» does not name one Vision of the project: {vision_cell}")
    return RequestArea(area_name, "".join(vision_ids), line_index)


def check_areas(areas: tuple[RequestArea, ...], known_ids: set[str]) -> None:
    """Two areas can have the same Vision, for example after a merge, but not the same name."""
    found_keys = set()
    for area in areas:
        if area.name_key in found_keys:
            raise InvalidRequest(f"two areas have the same name: «{area.name}»")
        found_keys.add(area.name_key)
        if area.vision_id and area.vision_id not in known_ids:
            raise InvalidRequest(f"the area «{area.name}» has the Vision {area.vision_id}, which does not exist")
# </editor-fold>
