"""What waits for the human in the files of a project and in the folder of the shuttle, one entry for each thing.

The texts of an entry are copied from the files. The section `## Awaiting Answer` of a task file belongs to the plugin of
the tasks, and is read here in the form in which its script writes it.
"""

import os
import re
import subprocess
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path

from change_request import (
    REQUESTS_FOLDER, SUMMARY_LABEL, InvalidRequest, open_fences, proposal_outcome,
    proposal_summary,
)
from project_files import Project, first_heading, front_matter, section_lines
from theme_and_moment import MOMENT_FIELD
from work_request import (
    CONCLUDED_STATUSES, OUTCOME_LABEL, SESSION_LABEL, WORK_REQUESTS_PATH, parse_row, request_ids, request_section, row_line,
)

TASK_QUESTION = "task-question"
CHANGE_REQUEST = "change-request"
WORK_REQUEST = "request"
OPEN_QUESTION = "open-question"
DRAFT = "draft"
KILL_SWITCH = "kill-switch"

ARCHITECTURE_FOLDER = "architecture"
QUESTIONS_FOLDER = "architecture/open-questions"
QUESTION_HEADING = "## Awaiting Answer"
QUESTION_LINE = re.compile(r"^- \*\*([DW][1-9]\d*)\*\* — (\S.*)$")
QUESTION_FIELD = re.compile(r"^ {2,}- \*\*(Recommendation|Blocks|Asked|Chat)\*\*: *(\S.*)$")
MOMENT_LABEL = re.compile(r"^\*\*Momento\*\*: `([^`]+)`", re.MULTILINE)
KNOWN_REQUEST_STATUSES = ("open", "proposed", *CONCLUDED_STATUSES)
# A proposal written again in a request that is already `proposed` changes its summary alone.
PROPOSAL_CHANGE = r"^(status: proposed|\*\*Sintesi\*\*:)"
KILL_SWITCH_NAME = "kill-switch"


@dataclass(frozen=True)
class AwaitingEntry:
    kind: str
    project: str | None
    path: str
    object_id: str
    question: str
    question_id: str | None = None
    recommendation: str | None = None
    blocks: str | None = None
    stops_work: bool = False
    moment: str | None = None
    waiting_since: str | None = None
    chat: str | None = None


class FileReader:
    """Reads the files, and remembers those that cannot be read: a missing entry must not look like an answered one."""

    def __init__(self) -> None:
        self.unreadable_reasons: dict[str, str] = {}

    def report(self, unreadable_path: Path | str, reason: object) -> None:
        self.unreadable_reasons[str(unreadable_path)] = str(reason)

    def read(self, file_path: Path) -> str | None:
        """The text of a file; None when it does not exist, or when it cannot be read."""
        try:
            return file_path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return None
        except (OSError, ValueError) as error:
            self.report(file_path, error)
            return None

    def markdown_files(self, folder_path: Path) -> list[Path]:
        """The markdown files of a folder and of those inside it. A folder that does not exist has none."""
        if not folder_path.exists():
            return []
        found_paths = [
            Path(parent_path, file_name)
            for parent_path, _, file_names in os.walk(folder_path, onerror=self.report_folder)
            for file_name in file_names if file_name.endswith(".md")
        ]
        return sorted(found_paths)

    def report_folder(self, error: OSError) -> None:
        self.report(error.filename, error)


def instant_text(date_text: str) -> str | None:
    """A date of a file as an instant with its offset; None when it is missing or wrong. A day alone is its midnight."""
    try:
        return datetime.fromisoformat(date_text).astimezone().isoformat(timespec="seconds")
    except ValueError:
        return None


def modification_instant(file_path: Path) -> str | None:
    try:
        return datetime.fromtimestamp(file_path.stat().st_mtime).astimezone().isoformat(timespec="seconds")
    except OSError:
        return None


def git_log(project_root: Path, *log_arguments: str) -> str:
    """The output of `git log`; empty when git gives none, as in a folder without a repository."""
    log_command = ["git", "-c", "core.quotePath=false", "log", "--relative", *log_arguments]
    completed = subprocess.run(log_command, cwd=project_root, capture_output=True, encoding="utf-8", errors="replace")
    return completed.stdout if completed.returncode == 0 else ""


# <editor-fold desc="The questions of the tasks">
@dataclass
class TaskQuestion:
    question_id: str
    question: str
    fields: dict[str, str] = field(default_factory=dict)


def question_section(file_text: str) -> list[str]:
    """The lines of the section, without its heading: a task file can also quote the heading in a block of code."""
    file_lines = file_text.splitlines()
    heading_indexes = [index for index, (line, fence) in enumerate(zip(file_lines, open_fences(file_lines)))
                       if line.startswith("## ") and not fence]
    for index, next_index in zip(heading_indexes, [*heading_indexes[1:], len(file_lines)]):
        if file_lines[index].rstrip() == QUESTION_HEADING:
            return file_lines[index + 1:next_index]
    return []


def parse_questions(text_lines: list[str]) -> tuple[list[TaskQuestion], list[str]]:
    """The questions of the section, and the lines that belong to none."""
    found_questions: list[TaskQuestion] = []
    foreign_lines: list[str] = []
    for line in filter(str.strip, text_lines):
        if question_match := QUESTION_LINE.match(line):
            found_questions.append(TaskQuestion(question_match[1], question_match[2].strip()))
        elif found_questions and (field_match := QUESTION_FIELD.match(line)):
            found_questions[-1].fields.setdefault(field_match[1], field_match[2].strip())
        elif not (found_questions and line.startswith(" ")):
            foreign_lines.append(line)
    return found_questions, foreign_lines


def task_question_entries(loom_project: Project, file_reader: FileReader) -> list[AwaitingEntry]:
    found_entries = []
    for file_path in file_reader.markdown_files(loom_project.tasks_folder):
        file_text = file_reader.read(file_path) or ""
        if QUESTION_HEADING not in file_text:
            continue
        found_questions, foreign_lines = parse_questions(question_section(file_text))
        if foreign_lines:
            file_reader.report(file_path, f"a line of `{QUESTION_HEADING}` has another form: {foreign_lines[0]}")
        found_entries += [
            AwaitingEntry(
                kind=TASK_QUESTION, project=loom_project.project_name,
                path=file_path.relative_to(loom_project.root_path).as_posix(), object_id=file_path.stem.split("-")[0],
                question=task_question.question, question_id=task_question.question_id,
                recommendation=task_question.fields.get("Recommendation"), blocks=task_question.fields.get("Blocks"),
                waiting_since=instant_text(task_question.fields.get("Asked", "")), chat=task_question.fields.get("Chat"),
            )
            for task_question in found_questions
        ]
    return found_entries
# </editor-fold>


# <editor-fold desc="The objects of the architecture">
def proposal_text(outcome: str, summary: str) -> str | None:
    return " — ".join(filter(None, (outcome, summary))) or None


def change_request_entry(base_entry: AwaitingEntry, file_text: str, fields: dict[str, str]) -> AwaitingEntry:
    blocked_work = fields.get("blocking", "no")
    return replace(
        base_entry, kind=CHANGE_REQUEST,
        recommendation=proposal_text(proposal_outcome(file_text), proposal_summary(file_text)),
        blocks=None if blocked_work in ("", "no") else blocked_work,
        moment=fields.get(MOMENT_FIELD) or None, chat=fields.get("triage-session") or None,
    )


def open_question_entry(base_entry: AwaitingEntry, file_text: str, fields: dict[str, str]) -> AwaitingEntry:
    return replace(
        base_entry, kind=OPEN_QUESTION, recommendation="\n".join(section_lines(file_text, "Default")).strip() or None,
        waiting_since=instant_text(fields.get("date", "")), chat=fields.get("session") or None,
    )


def draft_entry(base_entry: AwaitingEntry, fields: dict[str, str]) -> AwaitingEntry:
    return replace(
        base_entry, kind=DRAFT, waiting_since=instant_text(fields.get("declared", "")), chat=fields.get("session") or None)


def object_entries(loom_project: Project, file_reader: FileReader) -> list[AwaitingEntry]:
    """The proposals on the change requests, the open questions and the drafts of every type."""
    found_entries = []
    for file_path in file_reader.markdown_files(loom_project.root_path / ARCHITECTURE_FOLDER):
        file_text = file_reader.read(file_path)
        if file_text is None:
            continue
        relative_path = file_path.relative_to(loom_project.root_path)
        parent_folder = relative_path.parent.as_posix()
        fields = front_matter(file_text)
        if parent_folder in (REQUESTS_FOLDER, QUESTIONS_FOLDER) and not fields.get("status"):
            file_reader.report(file_path, "the front matter has no status")
            continue
        base_entry = AwaitingEntry(
            kind="", project=loom_project.project_name, path=relative_path.as_posix(),
            object_id=fields.get("id") or file_path.stem, question=first_heading(file_text))
        match parent_folder, fields.get("status"):
            case _, "draft":
                found_entries.append(draft_entry(base_entry, fields))
            case (folder, "proposed") if folder == REQUESTS_FOLDER:
                found_entries.append(change_request_entry(base_entry, file_text, fields))
            case (folder, "open") if folder == QUESTIONS_FOLDER:
                found_entries.append(open_question_entry(base_entry, file_text, fields))
    return with_proposal_dates(loom_project, found_entries)


def with_proposal_dates(loom_project: Project, found_entries: list[AwaitingEntry]) -> list[AwaitingEntry]:
    """The change requests with the date of the commit that wrote their proposal; a file without it has its own date."""
    if not any(entry.kind == CHANGE_REQUEST for entry in found_entries):
        return found_entries
    commit_dates: dict[str, str] = {}
    log_output = git_log(
        loom_project.root_path, "--format=%x00%cI", "--name-only", "-G", PROPOSAL_CHANGE, "--", REQUESTS_FOLDER)
    for commit_text in log_output.split("\0")[1:]:
        commit_date, *changed_paths = filter(None, commit_text.splitlines())
        for changed_path in changed_paths:
            commit_dates.setdefault(changed_path, commit_date)
    return [
        replace(entry, waiting_since=instant_text(commit_dates.get(entry.path, ""))
                or modification_instant(loom_project.root_path / entry.path))
        if entry.kind == CHANGE_REQUEST else entry
        for entry in found_entries
    ]
# </editor-fold>


# <editor-fold desc="The Requests">
def label_text(label_pattern: re.Pattern, section_text: str) -> str:
    label_match = label_pattern.search(section_text)
    return label_match[1].strip() if label_match else ""


def work_request_entry(loom_project: Project, file_text: str, request_id: str) -> AwaitingEntry | None:
    """The entry of a Request with a proposal, else None; InvalidRequest when its row cannot be read."""
    request_line = row_line(file_text, request_id)
    request_row = parse_row(request_line)
    if request_row.status not in KNOWN_REQUEST_STATUSES:
        raise InvalidRequest(f"the row has no valid status: «{request_row.status}»")
    if request_row.status != "proposed":
        return None
    section_text = request_section(file_text, request_id)
    summary = label_text(SUMMARY_LABEL, section_text)
    proposal_date = git_log(loom_project.root_path, "-1", "--format=%cI", f"-S{summary or request_line}", "--",
                            WORK_REQUESTS_PATH)
    return AwaitingEntry(
        kind=WORK_REQUEST, project=loom_project.project_name, path=WORK_REQUESTS_PATH, object_id=request_id,
        question=request_row.request_words,
        recommendation=proposal_text(label_text(OUTCOME_LABEL, section_text), summary),
        moment=label_text(MOMENT_LABEL, section_text) or None,
        waiting_since=instant_text(proposal_date.strip())
        or modification_instant(loom_project.root_path / WORK_REQUESTS_PATH),
        chat=label_text(SESSION_LABEL, section_text) or None,
    )


def work_request_entries(loom_project: Project, file_reader: FileReader) -> list[AwaitingEntry]:
    requests_path = loom_project.root_path / WORK_REQUESTS_PATH
    file_text = file_reader.read(requests_path) or ""
    found_entries = []
    for request_id in request_ids(file_text):
        try:
            found_entries.append(work_request_entry(loom_project, file_text, request_id))
        except InvalidRequest as error:
            file_reader.report(f"{requests_path}#{request_id}", error)
    return [entry for entry in found_entries if entry]
# </editor-fold>


def kill_switch_entries(shuttle_home: Path, file_reader: FileReader) -> list[AwaitingEntry]:
    switch_path = shuttle_home / KILL_SWITCH_NAME
    if not switch_path.exists():
        return []
    # the switch stops the shuttle also when its reason cannot be read
    return [AwaitingEntry(
        kind=KILL_SWITCH, project=None, path=str(switch_path), object_id=KILL_SWITCH_NAME,
        question=(file_reader.read(switch_path) or "").strip(), blocks="shuttle",
        waiting_since=modification_instant(switch_path),
    )]


def project_entries(loom_project: Project, file_reader: FileReader) -> list[AwaitingEntry]:
    if not loom_project.root_path.is_dir():
        file_reader.report(loom_project.root_path, "the folder of the project does not exist")
        return []
    return [
        *task_question_entries(loom_project, file_reader),
        *object_entries(loom_project, file_reader),
        *work_request_entries(loom_project, file_reader),
    ]
