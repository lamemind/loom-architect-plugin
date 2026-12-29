"""The changes of the table of the points of a Vision: a new point, and one more Request for a point that exists.

The other rows and the rest of the file stay as they are. The format is the one of formats/architecture-vision.md.
"""

from dataclasses import dataclass

from delegation import split_cells
from repository_file import InvalidRequest
from vision_points import POINT_COLUMNS, POINTS_TITLE, OpenPoint, has_points_section, is_covered, named_requests
from work_request import CELL_BORDER, reason_cell, section_bounds

OPEN_QUESTIONS_TITLE = "Che cosa resta da decidere"
NEEDED_BY_COLUMN = POINT_COLUMNS.index("Serve a")
TABLE_HEADER = f"| {' | '.join(POINT_COLUMNS)} |"
TABLE_MARKS = f"| {' | '.join('---' for _ in POINT_COLUMNS)} |"


@dataclass(frozen=True)
class PointRow:
    """A row to add. `covering_link` is empty while the point is open."""
    question: str
    changed_object: str
    needed_by: str
    covering_link: str = ""

    @property
    def table_line(self) -> str:
        cells = map(reason_cell, (self.question, self.changed_object, self.needed_by, self.covering_link))
        return table_line(cells)


def table_line(cells) -> str:
    return f"|{'|'.join(f' {cell_text} ' if cell_text else ' ' for cell_text in cells)}|"


def table_bounds(file_lines: list[str], vision_text: str) -> tuple[int, int]:
    """The first row of the table of the points, and the line after its last row."""
    section_start, section_end = section_bounds(vision_text, POINTS_TITLE)
    header_index = next((index for index in range(section_start, section_end)
                         if split_cells(file_lines[index]) == POINT_COLUMNS), None)
    if header_index is None:
        raise InvalidRequest(f"the section `## {POINTS_TITLE}` has no table {TABLE_HEADER}")
    rows_start = header_index + 2
    rows_end = next((index for index in range(rows_start, len(file_lines))
                     if not file_lines[index].lstrip().startswith("|")), len(file_lines))
    return rows_start, rows_end


def with_points_table(vision_text: str) -> str:
    """The Vision with an empty table, when it has none: whoever designs it adds the table with the first point."""
    if has_points_section(vision_text):
        return vision_text
    file_lines = vision_text.rstrip().split("\n")
    next_section = section_bounds("\n".join(file_lines), OPEN_QUESTIONS_TITLE)
    section_index = next_section[0] if next_section else len(file_lines)
    added_lines = [f"## {POINTS_TITLE}", "", TABLE_HEADER, TABLE_MARKS]
    before_lines, after_lines = file_lines[:section_index], file_lines[section_index:]
    if before_lines and before_lines[-1].strip():
        before_lines.append("")
    return "\n".join([*before_lines, *added_lines, "", *after_lines]).rstrip() + "\n"


def with_new_points(vision_text: str, point_rows: list[PointRow]) -> str:
    if not point_rows:
        return vision_text
    with_table = with_points_table(vision_text)
    file_lines = with_table.split("\n")
    _, rows_end = table_bounds(file_lines, with_table)
    file_lines[rows_end:rows_end] = [point_row.table_line for point_row in point_rows]
    return "\n".join(file_lines)


def with_needing_request(vision_text: str, open_point: OpenPoint, request_id: str) -> str:
    """The Vision, of the same project as the Request, whose point is also needed by it. A point that was covered or
    removed meanwhile changes nothing."""
    if not has_points_section(vision_text):
        return vision_text
    file_lines = vision_text.split("\n")
    for line_index in range(*table_bounds(file_lines, vision_text)):
        cells = split_cells(file_lines[line_index])
        if len(cells) != len(POINT_COLUMNS) or not open_point.asks(cells[0]) or is_covered(cells[-1]):
            continue
        if (open_point.project, request_id) not in named_requests(cells[NEEDED_BY_COLUMN], open_point.project):
            raw_cells = CELL_BORDER.split(file_lines[line_index].strip())[1:-1]
            needing_ids = ", ".join(filter(None, (raw_cells[NEEDED_BY_COLUMN].strip(), request_id)))
            raw_cells[NEEDED_BY_COLUMN] = f" {needing_ids} "
            file_lines[line_index] = f"|{'|'.join(raw_cells)}|"
        break
    return "\n".join(file_lines)
