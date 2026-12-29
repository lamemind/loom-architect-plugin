"""The first test of a part: nothing that it needs is still to be decided, and every requirement can be verified."""

import re
import sys
from urllib.parse import unquote

from part_files import ArchitecturePart, InvalidPart
from part_report import PartTest, mechanical_test
from part_requirements import PartRequirement
from project_files import FileReader
from project_visions import listed_requests
from vision_points import OpenPoint, has_points_section, open_points, point_rows, question_words

LINK_PATH = re.compile(r"\]\(([^)#\s]+)")
WEB_ADDRESS = re.compile(r"[a-z][a-z+.-]*:", re.IGNORECASE)


def registry_open_points(architecture_part: ArchitecturePart) -> list[OpenPoint]:
    """The open points of every Vision of the registry. A table that cannot be read could hide one of them."""
    file_reader = FileReader()
    found_points = []
    for loom_project in architecture_part.loom_projects:
        if loom_project.root_path.is_dir():
            found_points += open_points(loom_project, file_reader)
        else:  # a project that is not on this PC must not stop the parts of all the others
            print(f"warning: the folder of {loom_project.project_name} does not exist", file=sys.stderr)
    if unreadable_files := file_reader.unreadable_files():
        raise InvalidPart("; ".join(f"{unreadable['path']}: {unreadable['reason']}" for unreadable in unreadable_files))
    return found_points


def needed_points(architecture_part: ArchitecturePart, found_points: list[OpenPoint], vision_text: str) -> list[OpenPoint]:
    """The open points of the Vision, and those of the others that name one of its Requests."""
    project_name = architecture_part.vision_project.project_name
    vision_path = architecture_part.vision_path.relative_to(architecture_part.vision_project.root_path).as_posix()
    request_ids = listed_requests(vision_text)
    return [
        open_point for open_point in found_points
        if (open_point.project, open_point.path) == (project_name, vision_path)
        or any(open_point.is_needed_by(project_name, request_id) for request_id in request_ids)
    ]


def broken_links(architecture_part: ArchitecturePart, covering_cells: list[str]) -> list[str]:
    link_paths = dict.fromkeys(link_path for cell_text in covering_cells for link_path in LINK_PATH.findall(cell_text)
                               if not WEB_ADDRESS.match(link_path))
    return [link_path for link_path in link_paths
            if not (architecture_part.vision_path.parent / unquote(link_path)).exists()]


def requirement_problems(requirements: dict[str, PartRequirement | None]) -> list[str]:
    found_problems = []
    for address, requirement in requirements.items():
        if requirement is None:
            found_problems.append(f"requirement assente: {address}")
            continue
        if not re.search(r"\w", requirement.source_text):
            found_problems.append(f"requirement senza una Fonte: {address}")
        if not requirement.verification_items:
            found_problems.append(f"requirement assente da §La verifica del proprio file: {address}")
    return found_problems


def point_origin(architecture_part: ArchitecturePart, open_point: OpenPoint) -> str:
    point_address = f"{open_point.project}·{open_point.vision_id}"
    return "" if point_address == architecture_part.part_address else f" ({point_address})"


def coverage_test(architecture_part: ArchitecturePart, requirements: dict[str, PartRequirement | None]) -> PartTest:
    vision_text = architecture_part.vision_path.read_text(encoding="utf-8")
    found_points = registry_open_points(architecture_part)
    has_points = has_points_section(vision_text)
    own_rows = point_rows(vision_text) if has_points else []
    waiting_points = needed_points(architecture_part, found_points, vision_text)
    limited_questions = [limit["point"] for limit in architecture_part.part_data["limits"]]
    known_words = [question_words(question) for question in limited_questions]
    found_problems = [
        *([] if has_points else ["la Vision non ha la tabella dei punti"]),
        *(f"punto aperto senza un limite: {open_point.question}{point_origin(architecture_part, open_point)}"
          for open_point in waiting_points if question_words(open_point.question) not in known_words),
        *(f"limite su un punto che non esiste o non è aperto: {question}" for question in limited_questions
          if not any(open_point.asks(question) for open_point in found_points)),
        *(f"link a un file assente nella colonna «Coperto da»: {link_path}"
          for link_path in broken_links(architecture_part, [row_cells[-1] for row_cells in own_rows])),
        *requirement_problems(requirements),
    ]
    item_counts = {"points": len(own_rows), "openPoints": len(waiting_points), "limits": len(limited_questions),
                   "requirements": len(requirements)}
    return mechanical_test("coverage", "copertura", item_counts, found_problems)
