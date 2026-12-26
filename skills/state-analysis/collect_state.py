#!/usr/bin/env python3
"""Prints the open work of every registered project: tasks, change requests, open questions, Requests, drafts and gaps.

Reads the files of the projects and never writes. The position of a task is the first true condition: `running`, in a
roadmap, `blocked by` an open dependency, `unplaced`. The Requests that are open, or that have a proposal of the triage,
are printed for every project, also below the attention threshold, because an idea of the human waits there. A gap is
something the architecture already wants, that is missing and has no task: an increment of a capability, a row of an
assessment, a requirement.

Usage: collect_state.py [--above project,project,...] [--shared <project>] [--projects <registry>]
       collect_state.py --last-message <session id>

The shared project is the one with the common objects, whose roadmap wins over the others: without `--shared` it is the
project of the current folder. The registry is found by its name in the folder of Claude Code.
"""

import argparse
import json
import os
import re
import subprocess
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from functools import cache, cached_property
from pathlib import Path

WAITING_STATUSES = {"open", "proposed"}
OPEN_REQUIREMENT_STATES = ("non soddisfatto", "in parte", "rinviato")
REQUEST_STATUSES = {*WAITING_STATUSES, "taken", "closed", "discarded"}
CLAUDE_FOLDER = Path(os.environ.get("CLAUDE_CONFIG_DIR", Path.home() / ".claude"))
REGISTRY_NAME = "loom-projects.json"
RECENT_CHAT_AGE = timedelta(days=14)
CLOSED_GLYPH = "✔"
RUNNING_GLYPH = "🟡"
LAST_ORDER = 10**6
GAP_TEXT_LENGTH = 160

# The same forms that perimeter.py of loom-works reads in `## Dependencies`, in `Parent Task` and in `## Membri`.
TASK_REFERENCE = re.compile(r"(?<![\w.-])(?:([A-Za-z0-9][\w.-]*)[*`]*·[*`]*)?(T\d+)(?!\d)")
SPACED_REFERENCE = re.compile(r"(?<![\w.-])(?!T\d+\b)([A-Za-z][\w.-]*)[*`]*(?:[ \t]+·[ \t]*|·[ \t]+)[*`]*(T\d+)(?!\d)")
NO_DEPENDENCY = re.compile(r"^-\s+[*_`]*\s*nessun", re.IGNORECASE)


@dataclass
class Task:
    project_name: str
    task_id: str
    priority_glyph: str
    progress_glyph: str
    task_title: str
    file_path: Path | None
    parent_reference: str | None = None
    open_dependencies: list[str] = field(default_factory=list)
    unreadable_dependencies: list[str] = field(default_factory=list)

    @property
    def task_reference(self) -> str:
        return f"{self.project_name}·{self.task_id}"


@dataclass
class Project:
    project_name: str
    root_path: Path

    @cached_property
    def display_order(self) -> int:
        config_text = read_text(self.root_path / ".claude/loom-works.json")
        return json.loads(config_text).get("order", LAST_ORDER) if config_text else LAST_ORDER

    @cached_property
    def list_path(self) -> Path:
        current_path = self.root_path / "tasks/0-tasks.md"
        return current_path if current_path.exists() else self.root_path / "docs/tasks.md"

    @property
    def tasks_folder(self) -> Path:
        return self.root_path / ("tasks" if self.list_path.name == "0-tasks.md" else "docs/tasks")

    def architecture_files(self, folder_glob: str) -> list[Path]:
        return sorted((self.root_path / "architecture").glob(folder_glob))


def read_text(file_path: Path) -> str:
    try:
        return file_path.read_text(encoding="utf-8")
    except (FileNotFoundError, NotADirectoryError):
        return ""


def section_lines(file_text: str, section_title: str) -> list[str]:
    section_match = re.search(rf"^## {re.escape(section_title)}\s*\n(.*?)(?=^## |\Z)", file_text, re.M | re.S)
    return section_match.group(1).splitlines() if section_match else []


def row_cells(table_row: str) -> list[str]:
    row_text = table_row.strip().removeprefix("|").removesuffix("|")
    return [cell_text.strip() for cell_text in re.split(r"(?<!\\)\|", row_text)]


def table_records(file_text: str) -> list[dict[str, str]]:
    """The rows of every table of a file, with the names of the columns as keys."""
    parsed_records: list[dict[str, str]] = []
    column_names: list[str] = []
    for text_line in file_text.splitlines():
        if not text_line.startswith("|"):
            column_names = []
        elif not column_names:
            column_names = row_cells(text_line)
        elif not re.fullmatch(r"[|\s:-]+", text_line):
            parsed_records.append(dict(zip(column_names, row_cells(text_line))))
    return parsed_records


def front_matter(file_text: str) -> dict[str, str]:
    header_match = re.match(r"---\n(.*?)\n---", file_text, re.S)
    header_lines = header_match.group(1).splitlines() if header_match else []
    header_pairs = (header_line.partition(":") for header_line in header_lines)
    return {field_name.strip(): field_value.strip() for field_name, _, field_value in header_pairs}


def first_heading(file_text: str) -> str:
    heading_match = re.search(r"^# (.+)$", file_text, re.M)
    return heading_match.group(1) if heading_match else "(no title)"


def qualified_references(source_text: str, project_name: str) -> list[str]:
    return [f"{owner_name or project_name}·{task_id}" for owner_name, task_id in TASK_REFERENCE.findall(source_text)]


def git_output(root_path: Path, *git_arguments: str) -> str:
    git_command = ["git", "-C", str(root_path), *git_arguments]
    completed_process = subprocess.run(git_command, capture_output=True, text=True, check=False)
    return completed_process.stdout.strip()


def find_registry(given_path: str | None) -> Path:
    if given_path:
        return Path(given_path)
    found_paths = sorted(CLAUDE_FOLDER.glob(f"*/{REGISTRY_NAME}"))
    if len(found_paths) != 1:
        raise SystemExit(f"{len(found_paths)} registries named {REGISTRY_NAME} under {CLAUDE_FOLDER}: use --projects")
    return found_paths[0]


def project_of_folder(loom_projects: list[Project], current_folder: Path) -> str | None:
    for loom_project in loom_projects:
        if current_folder.is_relative_to(loom_project.root_path.resolve()):
            return loom_project.project_name
    return None


def load_projects(registry_path: Path) -> list[Project]:
    registered_projects = json.loads(registry_path.read_text(encoding="utf-8"))["projects"]
    loom_projects = [Project(project_name, Path(root_path)) for project_name, root_path in registered_projects.items()]
    return sorted(loom_projects, key=lambda loom_project: (loom_project.display_order, loom_project.project_name))


def load_open_tasks(loom_project: Project) -> list[Task]:
    task_paths = sorted(loom_project.tasks_folder.glob("T*-*.md"), reverse=True)
    files_by_id = {task_path.name.split("-")[0]: task_path for task_path in task_paths}
    open_tasks = []
    for table_row in section_lines(read_text(loom_project.list_path), "Tasks Overview"):
        row_values = row_cells(table_row)
        if len(row_values) >= 4 and re.fullmatch(r"T\d+", row_values[0]) and CLOSED_GLYPH not in row_values[2]:
            file_path = files_by_id.get(row_values[0])
            open_tasks.append(Task(loom_project.project_name, *row_values[:4], file_path))
    return open_tasks


def read_relations(open_task: Task, open_references: set[str], project_names: set[str]) -> None:
    file_text = read_text(open_task.file_path) if open_task.file_path else ""
    parent_match = re.search(r"^- \*\*Parent Task\*\*:(.*)$", file_text, re.M)
    parent_references = qualified_references(parent_match.group(1), open_task.project_name) if parent_match else []
    open_task.parent_reference = parent_references[0] if parent_references else None

    for dependency_entry in section_lines(file_text, "Dependencies"):
        if not dependency_entry.startswith("-") or NO_DEPENDENCY.match(dependency_entry):
            continue
        # only the first reference of an entry is a dependency: the rest is prose, as in loom-works
        tight_match, spaced_match = TASK_REFERENCE.search(dependency_entry), SPACED_REFERENCE.search(dependency_entry)
        if spaced_match and (not tight_match or spaced_match.start() < tight_match.start()):
            open_task.unreadable_dependencies.append(spaced_match.group(0))
        elif tight_match:
            owner_name = tight_match.group(1) or open_task.project_name
            task_reference = f"{owner_name}·{tight_match.group(2)}"
            if owner_name not in project_names:
                open_task.unreadable_dependencies.append(task_reference)
            elif task_reference in open_references:
                open_task.open_dependencies.append(task_reference)


def roadmap_places(loom_project: Project) -> dict[str, str]:
    """The tasks of the column Task of a roadmap. The other columns name tasks too, for example in a condition."""
    task_places: dict[str, str] = {}
    current_section, task_column = "", None
    for text_line in read_text(loom_project.root_path / "architecture/roadmap.md").splitlines():
        if text_line.startswith("## "):
            current_section, task_column = text_line[3:].strip(), None
        elif text_line.startswith("|"):
            row_values = row_cells(text_line)
            if task_column is None:
                is_task_header = [cell_text.startswith("Task") for cell_text in row_values]
                task_column = is_task_header.index(True) if any(is_task_header) else None
            elif task_column < len(row_values):
                for task_reference in qualified_references(row_values[task_column], loom_project.project_name):
                    task_places.setdefault(task_reference, f"roadmap {loom_project.project_name}, {current_section}")
    return task_places


def waits_for_itself(open_task: Task, tasks_by_reference: dict[str, Task]) -> bool:
    pending_references, visited_references = list(open_task.open_dependencies), set()
    while pending_references:
        task_reference = pending_references.pop()
        if task_reference == open_task.task_reference:
            return True
        if task_reference not in visited_references:
            visited_references.add(task_reference)
            pending_references.extend(tasks_by_reference[task_reference].open_dependencies)
    return False


def position_of(open_task: Task, tasks_by_reference: dict[str, Task], task_places: dict[str, str]) -> str:
    if RUNNING_GLYPH in open_task.progress_glyph:
        roadmap_place = task_places.get(open_task.task_reference)
        return f"running ({roadmap_place})" if roadmap_place else "running"
    if open_task.task_reference in task_places:
        return task_places[open_task.task_reference]
    if open_task.open_dependencies and not waits_for_itself(open_task, tasks_by_reference):
        return "blocked by " + ", ".join(open_task.open_dependencies)
    if open_task.parent_reference in task_places:
        return f"{task_places[open_task.parent_reference]}, via {open_task.parent_reference}"
    return "unplaced"


def json_records(file_path: Path) -> list[dict]:
    parsed_records = []
    for record_line in read_text(file_path).splitlines():
        try:
            parsed_records.append(json.loads(record_line))
        except json.JSONDecodeError:
            continue  # the last line of a live conversation can be half written
    return parsed_records


@cache
def transcripts_by_session() -> dict[str, Path]:
    return {transcript_path.stem: transcript_path for transcript_path in (CLAUDE_FOLDER / "projects").glob("*/*.jsonl")}


def recent_chats(loom_project: Project, task_ids: set[str]) -> dict[str, str]:
    """The last conversation of each task, when it is recent: a preflight can wait there for the human."""
    session_records = json_records(loom_project.root_path / ".claude/loom/session-tasks.jsonl")
    last_sessions = {record["taskId"]: record["sessionId"] for record in session_records if record.get("taskId") in task_ids}
    chat_notes = {}
    for task_id, session_id in last_sessions.items():
        transcript_path = transcripts_by_session().get(session_id)
        if transcript_path is not None:
            changed_at = datetime.fromtimestamp(transcript_path.stat().st_mtime)
            if datetime.now() - changed_at < RECENT_CHAT_AGE:
                chat_notes[task_id] = f"last chat {changed_at:%Y-%m-%d %H:%M} {session_id}"
    return chat_notes


def message_text(message_record: dict) -> str:
    message_content = message_record["message"]["content"]
    if isinstance(message_content, str):
        return message_content
    return "\n".join(content_block["text"] for content_block in message_content if content_block.get("type") == "text")


def print_last_message(session_id: str) -> None:
    transcript_path = transcripts_by_session().get(session_id)
    if transcript_path is None:
        raise SystemExit(f"no transcript for the session {session_id}")
    chat_records = [
        record
        for record in json_records(transcript_path)
        if record.get("type") in ("user", "assistant") and not record.get("isSidechain") and message_text(record)
    ]
    if not chat_records:
        raise SystemExit(f"no message in the session {session_id}")
    print(f"{chat_records[-1]['type']}, {chat_records[-1].get('timestamp')}\n\n{message_text(chat_records[-1])}")


def last_change(loom_project: Project, open_task: Task) -> str:
    if open_task.file_path is None:
        return "-"
    return git_output(loom_project.root_path, "log", "-1", "--format=%cs", "--", str(open_task.file_path))


def print_tasks(loom_project: Project, project_tasks: list[Task], task_positions: dict[str, str]) -> None:
    chat_notes = recent_chats(loom_project, {open_task.task_id for open_task in project_tasks})
    for open_task in project_tasks:
        task_warnings = [chat_notes[open_task.task_id]] if open_task.task_id in chat_notes else []
        if open_task.file_path is None:
            task_warnings.append("no task file")
        if open_task.unreadable_dependencies:
            task_warnings.append("unreadable dependency " + ", ".join(open_task.unreadable_dependencies))
        task_state = [task_positions[open_task.task_reference], last_change(loom_project, open_task)]
        task_columns = [open_task.task_reference, open_task.priority_glyph, *task_state, open_task.task_title]
        print("- " + " | ".join([*task_columns, *task_warnings]))


def open_objects(loom_project: Project, folder_name: str) -> list[tuple[Path, str, dict[str, str]]]:
    """The path, the text and the front matter of every object that waits for the human: a proposal of the triage does too."""
    file_texts = [(file_path, read_text(file_path)) for file_path in loom_project.architecture_files(f"{folder_name}/*.md")]
    all_objects = [(file_path, file_text, front_matter(file_text)) for file_path, file_text in file_texts]
    return [found_object for found_object in all_objects if found_object[2].get("status") in WAITING_STATUSES]


def draft_objects(loom_project: Project) -> list[tuple[Path, str]]:
    file_texts = [(file_path, read_text(file_path)) for file_path in loom_project.architecture_files("**/*.md")]
    return [file_pair for file_pair in file_texts if front_matter(file_pair[1]).get("status") == "draft"]


def work_requests(loom_project: Project) -> list[tuple[str, str, str, str]]:
    """The id, the date, the words and the status of every Request. An empty status marks a row that is not readable."""
    file_text = read_text(loom_project.root_path / "architecture/architecture-work-requests.md")
    found_requests = []
    for table_row in re.findall(r"^\| *RQ\d+\b.*$", file_text, re.M):
        request_id, request_date, request_words, request_status, *_ = [*row_cells(table_row), "", "", ""]
        known_status = request_status if request_status in REQUEST_STATUSES else ""
        found_requests.append((request_id, request_date, request_words, known_status))
    return found_requests


def waiting_request_count(loom_project: Project) -> int:
    return sum(request_status in WAITING_STATUSES for *_, request_status in work_requests(loom_project))


def folder_records(loom_project: Project, folder_name: str) -> list[tuple[str, dict[str, str]]]:
    return [
        (file_path.stem, table_record)
        for file_path in loom_project.architecture_files(f"{folder_name}/*.md")
        for table_record in table_records(read_text(file_path))
    ]


def architecture_gaps(loom_project: Project) -> list[tuple[str, str, str]]:
    """The name, the state and the text of what is wanted and missing. A gap with a task is already among the tasks."""
    found_gaps = []
    for capability_name, table_record in folder_records(loom_project, "capabilities"):
        if table_record.get("Stato") == "target" and not table_record.get("Task"):
            gap_name = f"{capability_name}, increment {table_record.get('Increment')}"
            found_gaps.append((gap_name, "target", table_record.get("Che cosa consegna", "")))
    for assessment_name, table_record in folder_records(loom_project, "capability-assessments"):
        if table_record.get("Voluto") == "sì" and table_record.get("Oggi") != "in uso":
            found_gaps.append((assessment_name, table_record.get("Oggi", ""), next(iter(table_record.values()))))
    for _, table_record in folder_records(loom_project, "requirements"):
        requirement_state = table_record.get("Stato", "")
        is_open_requirement = requirement_state.startswith(OPEN_REQUIREMENT_STATES)
        if is_open_requirement and not table_record.get("Task"):
            found_gaps.append((table_record.get("Id", ""), requirement_state, table_record.get("Requirement", "")))
    return found_gaps


def shortened_text(full_text: str) -> str:
    return full_text if len(full_text) <= GAP_TEXT_LENGTH else full_text[:GAP_TEXT_LENGTH].rstrip() + "…"


def print_gaps(loom_project: Project) -> None:
    for gap_name, gap_state, gap_text in architecture_gaps(loom_project):
        gap_reference = f"{loom_project.project_name}·{gap_name}"
        print(f"- GAP {gap_reference} | {shortened_text(gap_state)} | {shortened_text(gap_text)}")


def print_requests(loom_project: Project, line_indent: str = "") -> None:
    for request_id, request_date, request_words, request_status in work_requests(loom_project):
        request_reference = f"{loom_project.project_name}·{request_id}"
        proposal_note = " | has a proposal" if request_status == "proposed" else ""
        if request_status in WAITING_STATUSES:
            print(f"{line_indent}- RQ {request_reference} | {request_date} | {request_words}{proposal_note}")
        elif not request_status:
            print(f"{line_indent}- UNREADABLE RQ {request_reference} | the row has no valid status")


def print_architecture(loom_project: Project) -> None:
    for file_path, file_text, file_header in open_objects(loom_project, "change-requests"):
        blocked_work = file_header.get("blocking", "no")
        proposal_note = " | has a proposal" if "\n## Proposal" in file_text else ""
        print(f"- CR {file_path.stem} | blocking: {blocked_work} | {first_heading(file_text)}{proposal_note}")
    for _, file_text, file_header in open_objects(loom_project, "open-questions"):
        question_reference = f"{loom_project.project_name}·{file_header.get('id')}"
        print(f"- OQ {question_reference} | {file_header.get('date')} | {first_heading(file_text)}")
    print_requests(loom_project)
    for file_path, file_text in draft_objects(loom_project):
        print(f"- DRAFT {file_path.relative_to(loom_project.root_path)} | {first_heading(file_text)}")
    print_gaps(loom_project)


def print_project(loom_project: Project, project_tasks: list[Task], task_positions: dict[str, str]) -> None:
    uncommitted_count = len(git_output(loom_project.root_path, "status", "--short").splitlines())
    unpushed_count = git_output(loom_project.root_path, "rev-list", "--count", "@{upstream}..HEAD") or "unknown"
    print(f"\n## {loom_project.project_name} — {loom_project.root_path}")
    print(f"uncommitted files: {uncommitted_count} · unpushed commits: {unpushed_count}")
    print_tasks(loom_project, project_tasks, task_positions)
    print_architecture(loom_project)


def print_below_threshold(loom_project: Project, project_tasks: list[Task], task_positions: dict[str, str]) -> None:
    open_requests = open_objects(loom_project, "change-requests")
    unplaced_count = sum(task_positions[open_task.task_reference] == "unplaced" for open_task in project_tasks)
    task_counts = f"{len(project_tasks)} open tasks, {unplaced_count} unplaced"
    print(f"- {loom_project.project_name}: {task_counts}, {len(open_requests)} open CR")
    for file_path, file_text, file_header in open_requests:
        blocked_work = file_header.get("blocking", "no")
        if blocked_work not in ("", "no"):
            print(f"  - BLOCKING CR {file_path} | blocks {blocked_work} | {first_heading(file_text)}")
    print_requests(loom_project, line_indent="  ")


def parse_arguments() -> argparse.Namespace:
    argument_parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    argument_parser.add_argument("--above", default="", help="projects above the threshold, in order; all when absent")
    argument_parser.add_argument("--shared", help="project with the common objects; the one of the current folder when absent")
    argument_parser.add_argument("--projects", metavar="REGISTRY", help="registry of the projects; found by name when absent")
    argument_parser.add_argument("--last-message", metavar="SESSION", help="print only the last message of a chat")
    return argument_parser.parse_args()


def names_above(requested_names: str, registered_names: list[str]) -> list[str]:
    above_names = [project_name.strip() for project_name in requested_names.split(",") if project_name.strip()]
    unknown_names = [project_name for project_name in above_names if project_name not in registered_names]
    if unknown_names:
        raise SystemExit(f"projects missing from the registry: {', '.join(unknown_names)}")
    return above_names or registered_names


def all_roadmap_places(loom_projects: list[Project], shared_name: str | None) -> dict[str, str]:
    """The places of every roadmap. For a task in two roadmaps the shared one counts."""
    task_places: dict[str, str] = {}
    for loom_project in sorted(loom_projects, key=lambda sorted_project: sorted_project.project_name != shared_name):
        task_places = {**roadmap_places(loom_project), **task_places}
    return task_places


def print_totals(shown_projects: list[Project], task_positions: dict[str, str]) -> None:
    shown_names = {loom_project.project_name for loom_project in shown_projects}
    unplaced_count = sum(
        task_position == "unplaced" and task_reference.partition("·")[0] in shown_names
        for task_reference, task_position in task_positions.items()
    )
    request_count = sum(len(open_objects(loom_project, "change-requests")) for loom_project in shown_projects)
    question_count = sum(len(open_objects(loom_project, "open-questions")) for loom_project in shown_projects)
    idea_count = sum(waiting_request_count(loom_project) for loom_project in shown_projects)
    draft_count = sum(len(draft_objects(loom_project)) for loom_project in shown_projects)
    architecture_counts = f"{request_count} CR, {question_count} OQ, {idea_count} RQ, {draft_count} DRAFT"
    print(f"total: {architecture_counts}, {unplaced_count} unplaced tasks")


def print_open_work(requested_names: str, registry_path: Path, given_shared: str | None) -> None:
    projects_by_name = {loom_project.project_name: loom_project for loom_project in load_projects(registry_path)}
    if given_shared and given_shared not in projects_by_name:
        raise SystemExit(f"project missing from the registry: {given_shared}")
    shared_name = given_shared or project_of_folder(list(projects_by_name.values()), Path.cwd().resolve())
    above_names = names_above(requested_names, list(projects_by_name))
    below_names = [project_name for project_name in projects_by_name if project_name not in above_names]

    tasks_by_project = {
        project_name: load_open_tasks(loom_project) for project_name, loom_project in projects_by_name.items()
    }
    open_tasks = [open_task for project_tasks in tasks_by_project.values() for open_task in project_tasks]
    tasks_by_reference = {open_task.task_reference: open_task for open_task in open_tasks}
    for open_task in open_tasks:
        read_relations(open_task, set(tasks_by_reference), set(projects_by_name))
    task_places = all_roadmap_places(list(projects_by_name.values()), shared_name)
    task_positions = {
        open_task.task_reference: position_of(open_task, tasks_by_reference, task_places) for open_task in open_tasks
    }

    print("# Open work of the projects above the attention threshold, in order")
    print_totals([projects_by_name[project_name] for project_name in above_names], task_positions)
    for project_name in above_names:
        print_project(projects_by_name[project_name], tasks_by_project[project_name], task_positions)
    print("\n# Projects below the threshold: only the counts, what blocks a work and the Requests that wait")
    print_totals([projects_by_name[project_name] for project_name in below_names], task_positions)
    for project_name in below_names:
        print_below_threshold(projects_by_name[project_name], tasks_by_project[project_name], task_positions)


def run_command() -> None:
    command_arguments = parse_arguments()
    if command_arguments.last_message:
        print_last_message(command_arguments.last_message)
    else:
        registry_path = find_registry(command_arguments.projects)
        print_open_work(command_arguments.above, registry_path, command_arguments.shared)


if __name__ == "__main__":
    run_command()
