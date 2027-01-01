"""A confirmed work package: a row of the open work packages of a roadmap, with the requirements that it names.

The row names a requirement as `<project>·R<n>`. An id without its project has the project of the id before it, or the
one of the roadmap, and «da R<n> a R<m>» is a range, of which only the requirements that exist count. The requirements can
be in several projects: the work happens in the one that holds the most of them.
"""

import re
import subprocess
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

ROADMAP_PATH = Path("architecture", "roadmap.md")
OPEN_PACKAGES_HEADING = "## Work package aperti"
OPEN_PACKAGES_ANCHOR = "work-package-aperti"
ARCHITECTURE_FOLDER = Path("architecture")
REQUIREMENTS_FOLDER = ARCHITECTURE_FOLDER / "requirements"
CHANGE_REQUESTS_FOLDER = ARCHITECTURE_FOLDER / "change-requests"
ID_COLUMN = "Id"
TASK_COLUMN = "Task"
ASSESSMENT_COLUMN = "Assessment"
TASK_MENTION = re.compile(r"(?<![\w·])(?:([\w.-]+)·)?(T\d+)\b")
PACKAGE_NAME = re.compile(r"([\w.-]+)/(\d+)")
REQUIREMENT_ID = r"(?<![\w·])(?:([\w.-]+)·)?R(\d+)\b"
MARKDOWN_LINK = re.compile(r"\[([^\[\]]*)\]\([^)]*\)")
REQUIREMENT_MENTION = re.compile(rf"\b[Dd]a\s+{REQUIREMENT_ID}\s+a\s+{REQUIREMENT_ID}|{REQUIREMENT_ID}")


class InvalidWorkPackage(Exception):
    """The row cannot be prepared: the message says why."""


@dataclass(frozen=True)
class TableRow:
    """A row of a Markdown table, whose cells have the names of the header. `column_names` is the whole header."""
    line_number: int
    cells: dict[str, str]
    column_names: tuple[str, ...]


@dataclass(frozen=True)
class PackageRow(TableRow):
    """The row of an open work package. Its Assessment is not among the cells: it names requirements and tasks too, and
    whoever searches the row for those of the record would count them."""
    assessment_text: str

    @property
    def record_text(self) -> str:
        return "\n".join(f"- {column_name}: {cell_text}" for column_name, cell_text in self.cells.items())


@dataclass(frozen=True)
class PackageRequirement:
    project_id: str
    requirement_id: str
    file_path: Path


@dataclass(frozen=True)
class WorkPackage:
    """`project_id` is the project where the work happens, and where every task is written."""
    package_name: str
    roadmap_path: Path
    row_text: str
    project_id: str
    project_root: Path
    requirements: tuple[PackageRequirement, ...]
    registered_roots: dict[str, Path]

    @property
    def roadmap_project(self) -> str:
        return self.package_name.split("/")[0]

    @property
    def package_number(self) -> str:
        return self.package_name.split("/")[1]

    def requirement_name(self, requirement: PackageRequirement) -> str:
        """`R<n>` in the project of the work, and `<project>·R<n>` in another one."""
        is_own = requirement.project_id == self.project_id
        return requirement.requirement_id if is_own else f"{requirement.project_id}·{requirement.requirement_id}"

    @property
    def requirement_names(self) -> tuple[str, ...]:
        return tuple(map(self.requirement_name, self.requirements))

    @property
    def involved_projects(self) -> dict[str, Path]:
        """The projects with the work, the roadmap and the requirements, by id, with their root."""
        project_ids = [self.project_id, self.roadmap_project, *(found.project_id for found in self.requirements)]
        return {project_id: self.registered_roots[project_id] for project_id in dict.fromkeys(project_ids)}

    def record_cell(self) -> str:
        """The Task cell of the record, as it is now; empty when the record is no longer there."""
        try:
            package_row = open_package(self.roadmap_path.read_text(encoding="utf-8"), self.package_number)
        except (InvalidWorkPackage, OSError):
            return ""
        return package_row.cells.get(TASK_COLUMN, "")

    def requirements_by_file(self) -> dict[Path, list[PackageRequirement]]:
        grouped: dict[Path, list[PackageRequirement]] = {}
        for requirement in self.requirements:
            grouped.setdefault(requirement.file_path, []).append(requirement)
        return grouped

    def tasks_of_requirement(self) -> dict[str, list[str]]:
        """The tasks of the project of the work in the Task cell of every requirement, as it is now."""
        cell_of_requirement = {
            (file_path, row.cells[ID_COLUMN]): row.cells.get(TASK_COLUMN, "") for file_path in self.requirements_by_file()
            for row in requirement_rows(file_path.read_text(encoding="utf-8"))
        }
        return {self.requirement_name(found): named_tasks(
                    cell_of_requirement.get((found.file_path, found.requirement_id), ""), found.project_id, self.project_id)
                for found in self.requirements}

    def uncommitted_files(self) -> list[str]:
        """The files of the requirements with a change that nobody has committed. Those of another project have its id."""
        changed_files = []
        for file_path, (requirement, *_) in self.requirements_by_file().items():
            project_root = self.registered_roots[requirement.project_id]
            if has_uncommitted_change(file_path, project_root):
                prefix = "" if requirement.project_id == self.project_id else f"{requirement.project_id}/"
                changed_files.append(f"{prefix}{file_path.relative_to(project_root)}")
        return changed_files


def has_uncommitted_change(file_path: Path, project_root: Path) -> bool:
    completed = subprocess.run(["git", "status", "--porcelain", "--", str(file_path)], cwd=project_root,
                               capture_output=True, text=True)
    if completed.returncode != 0:
        raise InvalidWorkPackage(f"git cannot read {project_root}: {completed.stderr.strip()}")
    return bool(completed.stdout.strip())


def split_cells(line_text: str) -> list[str]:
    return [cell_text.strip() for cell_text in re.split(r"(?<!\\)\|", line_text.strip())[1:-1]]


def table_rows(markdown_text: str) -> Iterator[TableRow]:
    """The rows of every table of a text."""
    column_names: list[str] = []
    for line_number, line_text in enumerate(markdown_text.splitlines()):
        if not line_text.lstrip().startswith("|"):
            column_names = []
            continue
        cells = split_cells(line_text)
        if not column_names:
            column_names = cells
        elif not all(re.fullmatch(r":?-+:?", cell_text) for cell_text in cells):
            yield TableRow(line_number, dict(zip(column_names, cells)), tuple(column_names))


def requirement_rows(markdown_text: str) -> Iterator[TableRow]:
    return (row for row in table_rows(markdown_text) if re.fullmatch(r"R\d+", row.cells.get(ID_COLUMN, "")))


def package_rows(roadmap_text: str) -> Iterator[PackageRow]:
    """The rows of the open work packages, in the order of the file."""
    previous_text, _, following_text = f"\n{roadmap_text}".partition(f"\n{OPEN_PACKAGES_HEADING}\n")
    section_text = re.split(r"^## ", following_text, maxsplit=1, flags=re.M)[0]
    first_line = previous_text.count("\n") + 1
    for row in table_rows(section_text):
        record_cells = {name: cell_text for name, cell_text in row.cells.items() if name != ASSESSMENT_COLUMN}
        yield PackageRow(first_line + row.line_number, record_cells, row.column_names, row.cells.get(ASSESSMENT_COLUMN, ""))


def package_number_of(row: PackageRow) -> str:
    """The number that the first cell begins with; empty when it has none."""
    number_match = re.match(r"\d+", next(iter(row.cells.values()), ""))
    return number_match[0] if number_match else ""


def numbered_rows(roadmap_text: str) -> Iterator[tuple[str, PackageRow]]:
    """Every open work package with its number."""
    return ((package_number, row) for row in package_rows(roadmap_text) if (package_number := package_number_of(row)))


def numbered_packages(roadmap_text: str) -> Iterator[tuple[str, dict[str, str]]]:
    return ((package_number, row.cells) for package_number, row in numbered_rows(roadmap_text))


def open_package_numbers(roadmap_text: str) -> list[str]:
    return [package_number for package_number, _ in numbered_packages(roadmap_text)]


def open_package(roadmap_text: str, package_number: str) -> PackageRow:
    """The row of the open work package with this number."""
    found_rows = [row for found_number, row in numbered_rows(roadmap_text) if found_number == package_number]
    if len(found_rows) != 1:
        raise InvalidWorkPackage(f"{len(found_rows)} open work packages of the roadmap have the number {package_number}")
    return found_rows[0]


def named_tasks(cell_text: str, cell_project: str, task_project: str) -> list[str]:
    """The ids of the tasks of a project in a cell: an id without a project has the one of the file of the cell."""
    return [task_id for project_id, task_id in TASK_MENTION.findall(cell_text) if (project_id or cell_project) == task_project]


RequirementKeys = dict[tuple[str, int], None]


def plain_words(markdown_text: str) -> str:
    """A text without the targets of its links, which repeat the ids, and without the marks of code."""
    return MARKDOWN_LINK.sub(r"\1", markdown_text).replace("`", "")


def named_requirements(row_text: str, roadmap_project: str) -> tuple[RequirementKeys, RequirementKeys]:
    """The requirements that the row names one by one and those inside a range, as project and number, in its order."""
    named_ids: RequirementKeys = {}
    ranged_ids: RequirementKeys = {}
    last_project = roadmap_project
    plain_text = plain_words(row_text)
    for mention in REQUIREMENT_MENTION.finditer(plain_text):
        first_project, first_number, final_project, final_number, single_project, single_number = mention.groups()
        last_project = first_project or single_project or last_project
        if single_number:
            named_ids[last_project, int(single_number)] = None
            continue
        if (final_project or last_project) != last_project:
            raise InvalidWorkPackage(f"a range of requirements goes from a project to another: {mention[0]}")
        named_ids |= {(last_project, int(first_number)): None, (last_project, int(final_number)): None}
        ranged_ids |= {(last_project, number): None for number in range(int(first_number), int(final_number) + 1)}
    return named_ids, {found_id: None for found_id in ranged_ids if found_id not in named_ids}


def requirement_places(project_root: Path) -> dict[str, Path]:
    """The file of every requirement of a project, by id."""
    return {
        row.cells[ID_COLUMN]: file_path for file_path in sorted((project_root / REQUIREMENTS_FOLDER).glob("*.md"))
        for row in requirement_rows(file_path.read_text(encoding="utf-8"))
    }


def existing_requirements(
    named_ids: RequirementKeys, ranged_ids: RequirementKeys, registered_roots: dict[str, Path]
) -> list[PackageRequirement]:
    """The requirements of the row, in its order. A named one that does not exist is an error, and one inside a range is
    not."""
    unknown_projects = sorted({project_id for project_id, _ in named_ids} - registered_roots.keys())
    if unknown_projects:
        raise InvalidWorkPackage(f"not in the registry: {', '.join(unknown_projects)}")
    places = {project_id: requirement_places(registered_roots[project_id]) for project_id, _ in named_ids}
    missing_ids = [f"{project_id}·R{number}" for project_id, number in named_ids if f"R{number}" not in places[project_id]]
    if missing_ids:
        raise InvalidWorkPackage(f"no requirement {', '.join(missing_ids)}")
    return [PackageRequirement(project_id, f"R{number}", places[project_id][f"R{number}"])
            for project_id, number in named_ids | ranged_ids if f"R{number}" in places[project_id]]


def load_work_package(package_name: str, projects: dict[str, str]) -> WorkPackage:
    """The work package `<project of the roadmap>/<its number>`; InvalidWorkPackage when it cannot be prepared."""
    name_parts = PACKAGE_NAME.fullmatch(package_name)
    if name_parts is None:
        raise InvalidWorkPackage("the name of a work package is <project of the roadmap>/<number of the work package>")
    roadmap_project, package_number = name_parts.groups()
    registered_roots = {project_id: Path(project_root).resolve() for project_id, project_root in projects.items()}
    if roadmap_project not in registered_roots:
        raise InvalidWorkPackage(f"not in the registry: {roadmap_project}")
    roadmap_path = registered_roots[roadmap_project] / ROADMAP_PATH
    try:
        row_text = open_package(roadmap_path.read_text(encoding="utf-8"), package_number).record_text
    except OSError as error:
        raise InvalidWorkPackage(f"the roadmap cannot be read: {error}") from None
    named_ids, ranged_ids = named_requirements(row_text, roadmap_project)
    if not named_ids:
        raise InvalidWorkPackage("the row names no requirement")
    requirements = existing_requirements(named_ids, ranged_ids, registered_roots)
    # `most_common` keeps the order of the row between projects with as many requirements
    [(work_project, _)] = Counter(found.project_id for found in requirements).most_common(1)
    requirements.sort(key=lambda found: (found.project_id != work_project, found.project_id, int(found.requirement_id[1:])))
    return WorkPackage(package_name, roadmap_path, row_text, work_project, registered_roots[work_project],
                       tuple(requirements), registered_roots)


def architecture_texts(work_package: WorkPackage) -> dict[str, str]:
    """The files of `architecture/` that the preparation must leave as they are, in every project of the work, by path from
    the folder of the projects. The change requests are left out, and so are the Task cells that the preparation writes."""
    return {
        f"{project_id}/{file_path.relative_to(project_root)}": protected_text(work_package, file_path)
        for project_id, project_root in work_package.involved_projects.items()
        for file_path in sorted((project_root / ARCHITECTURE_FOLDER).rglob("*"))
        if file_path.is_file() and not file_path.is_relative_to(project_root / CHANGE_REQUESTS_FOLDER)
    }


def protected_text(work_package: WorkPackage, file_path: Path) -> str:
    try:
        file_text = file_path.read_bytes().decode("utf-8", errors="surrogateescape")
    except FileNotFoundError:  # another session has just removed it
        return ""
    if file_path == work_package.roadmap_path:
        return without_task_cells(file_text, [row for number, row in numbered_rows(file_text)
                                              if number == work_package.package_number])
    if found_requirements := work_package.requirements_by_file().get(file_path):
        requirement_ids = {found.requirement_id for found in found_requirements}
        return without_task_cells(file_text, [row for row in requirement_rows(file_text)
                                              if row.cells[ID_COLUMN] in requirement_ids])
    return file_text


def without_task_cells(file_text: str, cleared_rows: list[TableRow]) -> str:
    file_lines = file_text.splitlines()
    for row in cleared_rows:
        if TASK_COLUMN in row.cells:
            file_lines[row.line_number] = str({**row.cells, TASK_COLUMN: ""})
    return "\n".join(file_lines)


def changed_paths(texts_before: dict[str, str], texts_after: dict[str, str]) -> list[str]:
    return sorted(file_path for file_path in texts_before.keys() | texts_after.keys()
                  if texts_before.get(file_path) != texts_after.get(file_path))
