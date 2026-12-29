"""The files of `architecture/requirements/`, as whoever adds the requirement of a small Request reads and writes them.

The numbers of a project are one series, over every file and with the retired ones. The rows are read in the working
tree, where another session can have written a number that git does not know yet. The format is the one of
formats/architecture-requirements-repository.md.
"""

import re
from collections import Counter
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from change_request import section_text
from repository_file import InvalidRequest
from vision_points import named_requests
from work_package import ID_COLUMN, REQUIREMENTS_FOLDER, TASK_COLUMN, requirement_rows, split_cells
from work_request import reason_cell, section_bounds

TEXT_COLUMN = "Requirement"
SOURCE_COLUMN = "Fonte"
STATE_COLUMN = "Stato"
COLUMN_NAMES = [ID_COLUMN, TEXT_COLUMN, SOURCE_COLUMN, TASK_COLUMN, STATE_COLUMN]
UNSATISFIED_STATE = "non soddisfatto"
SATISFIED_STATE = "soddisfatto"
VERIFICATION_TITLE = "La verifica"
RETIRED_LINE = re.compile(r"^Ritirati:(.*)$", re.MULTILINE)
REQUIREMENT_NUMBER = re.compile(r"\bR(\d+)\b")
LIST_LINE = re.compile(r"[-*] |\d+\. |  ")
NEW_FILE = """\
---
type: architecture-requirements-repository
id: {feature}
status: approved
declared: {today}
approved: {today}
togaf: C220-Part4e §7.6 Architecture Requirements Repository
---

# Requirements repository di {feature}

**Il file nasce con il requirement di una Request piccola.** Lo status `approved` deriva dalla regola con cui l'umano ha \
approvato in anticipo queste Request, cioè la {approval_rule}, e non da una sua risposta su questo file.

## I requirement

| Id | Requirement | Fonte | Task | Stato |
| --- | --- | --- | --- | --- |

## {verification_title}
"""


@dataclass(frozen=True)
class RequirementEntry:
    requirement_id: str
    requirement_text: str
    source_link: str
    missing_behavior: str
    verification_text: str

    def table_line(self, column_names: list[str]) -> str:
        cells = {ID_COLUMN: self.requirement_id, TEXT_COLUMN: reason_cell(self.requirement_text),
                 SOURCE_COLUMN: self.source_link,
                 STATE_COLUMN: f"{UNSATISFIED_STATE}: {reason_cell(self.missing_behavior)}"}
        cell_texts = [cells.get(column_name, "") for column_name in column_names]
        return f"|{'|'.join(f' {cell_text} ' if cell_text else ' ' for cell_text in cell_texts)}|"

    def verification_lines(self) -> list[str]:
        """One element of a list, which holds every line of the verification."""
        text_lines = section_text(self.verification_text).split("\n")
        first_line = [] if LIST_LINE.match(text_lines[0]) else [text_lines.pop(0)]
        return [" ".join([f"- **{self.requirement_id}**:", *first_line]),
                *(f"  {text_line}" if text_line.strip() else "" for text_line in text_lines)]


@dataclass(frozen=True)
class DerivedRequirement:
    """A requirement not satisfied yet whose source is the Request."""
    project: str
    relative_path: str
    requirement_id: str
    state: str
    task_ids: str


# <editor-fold desc="The files of a project">
def requirement_texts(project_root: Path) -> dict[str, str]:
    """The text of every file of requirements, by path; InvalidRequest when one cannot be read: it can hold a number."""
    found_texts = {}
    for file_path in sorted((project_root / REQUIREMENTS_FOLDER).glob("*.md")):
        try:
            found_texts[file_path.relative_to(project_root).as_posix()] = file_path.read_text(encoding="utf-8")
        except (OSError, ValueError) as error:
            raise InvalidRequest(f"{file_path.name} is not readable: {error}") from None
    return found_texts


def written_ids(project_root: Path) -> list[str]:
    return [row.cells[ID_COLUMN] for file_text in requirement_texts(project_root).values()
            for row in requirement_rows(file_text)]


def next_requirement_id(project_root: Path) -> str:
    retired_text = " ".join(retired_ids for file_text in requirement_texts(project_root).values()
                            for retired_ids in RETIRED_LINE.findall(file_text))
    used_numbers = map(int, REQUIREMENT_NUMBER.findall(" ".join([*written_ids(project_root), retired_text])))
    return f"R{max(used_numbers, default=0) + 1}"


def is_repeated(project_root: Path, requirement_id: str) -> bool:
    return Counter(written_ids(project_root))[requirement_id] > 1


def derived_requirements(projects: dict[str, str], request_project: str, request_id: str) -> list[DerivedRequirement]:
    return [
        DerivedRequirement(project_id, relative_path, row.cells[ID_COLUMN], row.cells.get(STATE_COLUMN, ""),
                           row.cells.get(TASK_COLUMN, ""))
        for project_id, project_root in projects.items()
        for relative_path, file_text in requirement_texts(Path(project_root)).items()
        for row in requirement_rows(file_text)
        if (request_project, request_id) in named_requests(row.cells.get(SOURCE_COLUMN, ""), project_id)
        and not row.cells.get(STATE_COLUMN, "").startswith(SATISFIED_STATE)
    ]


def reusable_requirement(derived: list[DerivedRequirement], project_id: str) -> DerivedRequirement | None:
    """The requirement whose text a new judgment replaces, with the same number: the only one of the Request, in the
    project of the proposal, and with no task that is realizing it."""
    if len(derived) != 1:
        return None
    found_requirement = derived[0]
    is_reusable = (found_requirement.project == project_id and found_requirement.state.startswith(UNSATISFIED_STATE)
                   and not found_requirement.task_ids)
    return found_requirement if is_reusable else None
# </editor-fold>


# <editor-fold desc="The text of a file">
def new_file_text(feature: str, approval_rule: str) -> str:
    return NEW_FILE.format(feature=feature, today=date.today().isoformat(), approval_rule=approval_rule,
                           verification_title=VERIFICATION_TITLE)


def with_requirement(file_text: str, entry: RequirementEntry) -> str:
    """The file with the requirement and its verification, in the place of those with the same id, or after the others."""
    return with_verification(with_row(file_text, entry), entry)


def with_row(file_text: str, entry: RequirementEntry) -> str:
    file_lines = file_text.split("\n")
    header_index = next((index for index, line in enumerate(file_lines)
                         if set(COLUMN_NAMES) <= set(split_cells(line))), None)
    if header_index is None:
        raise InvalidRequest(f"no table with the columns {', '.join(COLUMN_NAMES)}")
    written_line = entry.table_line(split_cells(file_lines[header_index]))
    same_row = next((row for row in requirement_rows(file_text) if row.cells[ID_COLUMN] == entry.requirement_id), None)
    if same_row:
        file_lines[same_row.line_number] = written_line
    else:
        rows_end = next((index for index in range(header_index, len(file_lines))
                         if not file_lines[index].lstrip().startswith("|")), len(file_lines))
        file_lines.insert(rows_end, written_line)
    return "\n".join(file_lines)


def with_verification(file_text: str, entry: RequirementEntry) -> str:
    if not section_bounds(file_text, VERIFICATION_TITLE):
        file_text = with_empty_verification(file_text)
    section_start, section_end = section_bounds(file_text, VERIFICATION_TITLE)
    file_lines = file_text.split("\n")
    entry_start = next((index for index in range(section_start, section_end)
                        if file_lines[index].startswith(f"- **{entry.requirement_id}**:")), None)
    if entry_start is not None:
        entry_end = entry_start + 1
        for index in range(entry_start + 1, section_end):
            if file_lines[index].strip() and not file_lines[index].startswith("  "):
                break
            if file_lines[index].strip():
                entry_end = index + 1
        file_lines[entry_start:entry_end] = entry.verification_lines()
        return "\n".join(file_lines)
    content_end = next((index for index in range(section_start, section_end) if RETIRED_LINE.match(file_lines[index])),
                       section_end)
    while not file_lines[content_end - 1].strip():
        content_end -= 1
    separator_lines = [] if LIST_LINE.match(file_lines[content_end - 1]) else [""]
    file_lines[content_end:content_end] = separator_lines + entry.verification_lines()
    return "\n".join(file_lines).rstrip() + "\n"


def with_empty_verification(file_text: str) -> str:
    """The file with the section of the verification, before the line of the retired ids that ends the file."""
    retired_match = RETIRED_LINE.search(file_text)
    section_index = retired_match.start() if retired_match else len(file_text)
    following_text = f"\n\n{file_text[section_index:]}" if retired_match else "\n"
    return f"{file_text[:section_index].rstrip()}\n\n## {VERIFICATION_TITLE}{following_text}"
# </editor-fold>
