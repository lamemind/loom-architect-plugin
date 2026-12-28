"""The points of the Visions: the rows of the section `## I punti`, i.e. the questions that a design must answer.

A point is open while its last cell is empty. The format is the one of formats/architecture-vision.md. A Vision without
the section was written before the points existed, and follows its own rules.
"""

import re
from dataclasses import dataclass
from pathlib import Path

from delegation import InvalidDelegation, read_table
from project_files import FileReader, Project, front_matter, section_lines

VISIONS_FOLDER = "architecture/architecture-visions"
PAGES_FOLDER = "architecture/views"
PAGE_SUFFIX = ".html"
VISION_NUMBER = re.compile(r"^AV\d+-")
POINTS_TITLE = "I punti"
POINTS_HEADING = re.compile(rf"^## {POINTS_TITLE}\s*$", re.MULTILINE)
POINT_COLUMNS = ["Punto", "Oggetto", "Serve a", "Coperto da"]
LINK_TARGET = re.compile(r"\]\([^)]*\)")
# The name of a project can stand in backticks, in bold or in a link of its own, before the dot.
REQUEST_MENTION = re.compile(r"(?<![\w·])(?:([\w.-]+)[\]*`]*·[\[*`]*)?(RQ[1-9]\d*)(?!\w)")


@dataclass(frozen=True)
class OpenPoint:
    project: str
    path: str
    vision_id: str
    question: str
    changed_object: str
    needed_by: str

    def is_needed_by(self, request_project: str, request_id: str) -> bool:
        """An id without a project is of the project of the Vision."""
        # the target of a link repeats the id without its project
        named_requests = REQUEST_MENTION.findall(LINK_TARGET.sub("]", self.needed_by))
        return (request_project, request_id) in {(project_name or self.project, named_id)
                                                 for project_name, named_id in named_requests}


def has_points_section(file_text: str) -> bool:
    return bool(POINTS_HEADING.search(file_text))


def lacks_page_to_approve(loom_project: Project, file_path: Path, file_text: str, file_reader: FileReader) -> bool:
    """Whether a file is a Vision with its points and without the page on which the human approves it.

    Such a Vision in draft waits for whoever designs it, and not for the human. The page is an .html file in the folder
    with the slug of the Vision.
    """
    if file_path.parent != loom_project.root_path / VISIONS_FOLDER or not has_points_section(file_text):
        return False
    pages_folder = loom_project.root_path / PAGES_FOLDER / VISION_NUMBER.sub("", file_path.stem)
    return not any(file_name.endswith(PAGE_SUFFIX) for file_name in file_reader.names_in(pages_folder))


def point_rows(file_text: str) -> list[list[str]]:
    """The cells of every point; InvalidDelegation when the section has no table in the form of the format."""
    table_rows = read_table(section_lines(file_text, POINTS_TITLE), POINT_COLUMNS)
    for row_cells in table_rows:
        if not row_cells[0]:
            raise InvalidDelegation(f"a row of `## {POINTS_TITLE}` has no point: | {' | '.join(row_cells)} |")
    return table_rows


def is_covered(covering_cell: str) -> bool:
    """A cell with a dash alone is empty: a point must not look answered when nothing answers it."""
    return bool(re.search(r"\w", covering_cell))


def open_points(loom_project: Project, file_reader: FileReader) -> list[OpenPoint]:
    """The open points of every Vision of a project. A Vision that cannot be read is reported to the file reader."""
    if not loom_project.root_path.is_dir():
        file_reader.report(loom_project.root_path, "the folder of the project does not exist")
        return []
    found_points = []
    for file_path in file_reader.markdown_files(loom_project.root_path / VISIONS_FOLDER):
        file_text = file_reader.read(file_path) or ""
        if not has_points_section(file_text):
            continue
        try:
            table_rows = point_rows(file_text)
        except InvalidDelegation as error:
            file_reader.report(file_path, error)
            continue
        relative_path = file_path.relative_to(loom_project.root_path).as_posix()
        vision_id = front_matter(file_text).get("id") or file_path.stem
        found_points += [
            OpenPoint(loom_project.project_name, relative_path, vision_id, question, changed_object, needed_by)
            for question, changed_object, needed_by, covering_cell in table_rows if not is_covered(covering_cell)
        ]
    return found_points
