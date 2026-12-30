"""The Visions of a project, as whoever assigns a Request reads and writes them.

The format is the one of formats/architecture-vision.md. The link in the row of a Request is the source of its Vision, and
the Vision lists its Requests for whoever designs it.
"""

import posixpath
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from change_request import read_fields, section_text, split_front_matter, write_fields
from project_files import first_heading, section_lines
from repository_file import GitFolder, InvalidRequest, RepositoryFile
from vision_points import POINT_COLUMNS, POINTS_TITLE, VISIONS_FOLDER
from work_request import ARCHITECTURE_FOLDER, WORK_REQUESTS_PATH, section_bounds

VISION_FILE = re.compile(r"^(AV([1-9]\d*))-(.+)\.md$")
HEADING_ID = re.compile(r"^AV\d+\s*[—–-]\s*")
PURPOSE_TITLE = "Scopo"
TARGET_TITLE = "Target"
REQUESTS_TITLE = "Le Request"
REQUESTS_FIELD = "requests"
REQUESTS_LIST = re.compile(r"\[(.*)\]")
NEW_VISION = """\
---
type: architecture-vision
id: {vision_id}
status: draft
requests: [{request_id}]
session: {session_id}
declared: {declared_day}
approved:
togaf: C220-Part4e §4.2.8 Architecture Vision
---

# {vision_id} — {name}

## {purpose_title}

{purpose}

## {requests_title}

{request_line}

## {points_title}

| {point_columns} |
| {column_marks} |
"""


@dataclass(frozen=True)
class Vision:
    vision_id: str
    name: str
    purpose: str
    relative_path: str

    @property
    def link(self) -> str:
        """The link of the cell Esito of a Request, as a path from architecture/."""
        return self.link_from(ARCHITECTURE_FOLDER.as_posix())

    def link_from(self, folder_path: str) -> str:
        """The link in a file of that folder of the project."""
        return f"[{self.vision_id}]({posixpath.relpath(self.relative_path, folder_path)})"


def one_line(field_text: str) -> str:
    return section_text(" ".join(field_text.split()))


def first_paragraph(text_lines: list[str]) -> str:
    return " ".join("\n".join(text_lines).strip().partition("\n\n")[0].split())


def vision_file_names(project_root: Path) -> list[str]:
    visions_folder = project_root / VISIONS_FOLDER
    if not visions_folder.is_dir():
        return []
    return sorted(file_path.name for file_path in visions_folder.iterdir() if VISION_FILE.match(file_path.name))


def read_vision(project_root: Path, file_name: str) -> Vision:
    relative_path = f"{VISIONS_FOLDER}/{file_name}"
    file_text = RepositoryFile(project_root, relative_path).original_text.replace("\r\n", "\n")
    # a Vision written before the section existed says in its target what the area is for
    purpose = next(filter(None, (first_paragraph(section_lines(file_text, section_title))
                                 for section_title in (PURPOSE_TITLE, TARGET_TITLE))), "")
    return Vision(VISION_FILE.match(file_name)[1], HEADING_ID.sub("", first_heading(file_text)), purpose, relative_path)


def project_visions(project_root: Path) -> list[Vision]:
    """Every Vision of the project, in the order of the numbers; InvalidRequest when one of them cannot be read, because a
    list without it would lead to a second Vision on the same area."""
    found_visions = [read_vision(project_root, file_name) for file_name in vision_file_names(project_root)]
    vision_ids = [vision.vision_id for vision in found_visions]
    if len(set(vision_ids)) != len(vision_ids):
        raise InvalidRequest(f"two Visions have the same id: {', '.join(vision_ids)}")
    return sorted(found_visions, key=lambda vision: vision_number(vision.relative_path))


def vision_number(vision_path: str) -> int:
    return int(VISION_FILE.match(Path(vision_path).name)[2])


def used_vision_numbers(project_root: Path) -> set[int]:
    """The numbers of the Visions in the folder and in its history: other objects may still cite a deleted Vision."""
    logged_paths = GitFolder(project_root).run_checked_git(
        "log", "--format=", "--name-only", "--", f"{VISIONS_FOLDER}/").splitlines()
    file_names = [*vision_file_names(project_root), *(Path(logged_path).name for logged_path in logged_paths)]
    return {int(file_match[2]) for file_match in map(VISION_FILE.match, file_names) if file_match}


def new_vision(project_root: Path, name: str, purpose: str, file_slug: str) -> Vision:
    """A Vision with the next number. The slug is also the name of the folder of its pages, so it is never used twice."""
    next_number = max(used_vision_numbers(project_root), default=0) + 1
    if file_slug in {VISION_FILE.match(file_name)[3] for file_name in vision_file_names(project_root)}:
        file_slug = f"{file_slug}-{next_number}"
    vision_id = f"AV{next_number}"
    return Vision(vision_id, HEADING_ID.sub("", one_line(name)), one_line(purpose),
                  f"{VISIONS_FOLDER}/{vision_id}-{file_slug}.md")


def request_line(request_id: str, request_summary: str) -> str:
    return f"- [{request_id}](../{Path(WORK_REQUESTS_PATH).name}): {one_line(request_summary).rstrip('.')}"


def new_vision_text(vision: Vision, request_id: str, request_summary: str, session_id: str) -> str:
    """The draft that the triage creates: whoever designs it adds the target, the value and the points."""
    return NEW_VISION.format(
        vision_id=vision.vision_id, name=vision.name, purpose=vision.purpose, request_id=request_id,
        session_id=session_id, declared_day=date.today().isoformat(), purpose_title=PURPOSE_TITLE,
        requests_title=REQUESTS_TITLE, request_line=request_line(request_id, request_summary), points_title=POINTS_TITLE,
        point_columns=" | ".join(POINT_COLUMNS), column_marks=" | ".join("---" for _ in POINT_COLUMNS))


def listed_requests(vision_text: str) -> list[str]:
    """The ids in the field `requests`; InvalidRequest when the field is not a list on one line."""
    field_lines, _ = split_front_matter(vision_text)
    field_value = read_fields(vision_text).get(REQUESTS_FIELD, "")
    list_match = REQUESTS_LIST.fullmatch(field_value or "[]")
    if not list_match or any(line.startswith((" ", "-")) for line in field_lines):
        raise InvalidRequest(f"the field `{REQUESTS_FIELD}` is not a list on one line")
    return [request_id.strip() for request_id in list_match[1].split(",") if request_id.strip()]


def with_request(vision_text: str, request_id: str, request_summary: str) -> str:
    """The Vision with one more Request, in the field and in the section; its status and its approval do not change."""
    request_ids = listed_requests(vision_text)
    if request_id in request_ids:
        return vision_text
    with_field = write_fields(vision_text, {REQUESTS_FIELD: f"[{', '.join([*request_ids, request_id])}]"})
    file_lines = with_field.split("\n")
    added_line = request_line(request_id, request_summary)
    found_bounds = section_bounds(with_field, REQUESTS_TITLE)
    if not found_bounds:
        first_section = next((index for index, line in enumerate(file_lines) if line.startswith("## ")), len(file_lines))
        added_lines = [f"## {REQUESTS_TITLE}", "", added_line, ""]
        return "\n".join(file_lines[:first_section] + added_lines + file_lines[first_section:])
    section_start, section_end = found_bounds
    while not file_lines[section_end - 1].strip():
        section_end -= 1
    follows_a_list = file_lines[section_end - 1].startswith(("- ", "  "))
    return "\n".join(file_lines[:section_end] + ([] if follows_a_list else [""]) + [added_line] + file_lines[section_end:])
