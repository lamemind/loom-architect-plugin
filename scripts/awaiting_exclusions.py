"""Which entries do not wait for the human now: the answer is already on its way, or somebody else can still give it.

- a proposal whose answer is a job of the shuttle in the queue or running, also under the delegation, or whose chat is in
  a turn: an answer written in the chat leaves no job
- a question of a task whose chat is in a turn, or is managed by another chat that is in a turn. When the manager stops
  or closes, the answer is up to the human again
- a question of a task that waits for a blocking change request with a proposal: the change request is the entry of that
  stop, and the question comes back when the request is closed and the task is still waiting

Nothing here changes a file. An entry left out comes back by itself when the job or the turn ends without a closure.
"""

import json
import re
from collections.abc import Iterator
from pathlib import Path

from awaiting_entries import CHANGE_REQUEST, TASK_QUESTION, WORK_REQUEST, AwaitingEntry, FileReader
from job_queue import read_json_object, unfinished_jobs
from project_files import Project
from shared_project import CLAUDE_FOLDER

SESSION_LINKS_PATH = Path(".claude", "loom", "session-tasks.jsonl")
# `shell` is a turn whose command still works in the background
TURN_STATUSES = ("busy", "shell")
START_TIME_INDEX = 22 - 3
TRIAGE_COMMAND = "triage.py"
ANSWER_COMMAND = "run-answer"
CHANGE_REQUEST_PATH = re.compile(r"[^\s`()\[\]<>«»\"']*architecture/change-requests/[\w.-]+\.md")


# <editor-fold desc="The chats">
def process_start(process_id: int) -> str | None:
    """When a process started, in ticks from the boot; None when it has ended, or on a system without /proc."""
    try:
        process_state = Path(f"/proc/{process_id}/stat").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    # the second field, the name of the program, can hold spaces and parentheses: the third follows the last one
    return process_state.rpartition(")")[2].split()[START_TIME_INDEX]


def chats_in_turn() -> set[str]:
    """The chats that a process of Claude Code is working on now.

    Claude Code keeps a file for each of its processes. The file of a killed process stays, and the system gives its
    number to another program: only the start time tells them apart.
    """
    working_chats = set()
    for state_path in (CLAUDE_FOLDER / "sessions").glob("*.json"):
        process_state = read_json_object(state_path)
        is_in_turn = state_path.stem.isdecimal() and process_state.get("status") in TURN_STATUSES
        if is_in_turn and process_start(int(state_path.stem)) == str(process_state.get("procStart")):
            working_chats.add(process_state.get("sessionId"))
    return working_chats - {None}


def chat_managers(links_text: str) -> dict[str, str]:
    """The chat that manages each chat of a project: the last line that names it wins, and an empty one frees the chat."""
    managers = {}
    for record_line in links_text.splitlines():
        try:
            record = json.loads(record_line)
        except ValueError:
            continue  # the line that another process is writing
        if isinstance(record, dict) and isinstance(record.get("orchestratorSession"), str):
            managers[record.get("sessionId")] = record["orchestratorSession"]
    return managers
# </editor-fold>


def answered_requests(shuttle_home: Path) -> set[tuple[Path, str]]:
    """The folder of the project and the address of every request whose answer is in the queue or running."""
    found_requests = set()
    for job in unfinished_jobs(shuttle_home):
        command = job.get("command")
        if not isinstance(command, list) or len(command) < 3 or not isinstance(job.get("cwd"), str):
            continue
        if Path(str(command[0])).name == TRIAGE_COMMAND and command[1] == ANSWER_COMMAND:
            found_requests.add((Path(job["cwd"]).resolve(), str(command[-1])))
    return found_requests


class AnsweringState:
    """The chats in a turn and the answers on their way, read before the files of the projects.

    An answer that ends while the files are read has already closed its object, or leaves it out until the next reading.
    Read after the files, it would show an object that the human has answered.
    """

    def __init__(self, loom_projects: list[Project], shuttle_home: Path, file_reader: FileReader) -> None:
        self.projects = {loom_project.project_name: loom_project for loom_project in loom_projects}
        self.managers = {
            loom_project.project_name: chat_managers(file_reader.read(loom_project.root_path / SESSION_LINKS_PATH) or "")
            for loom_project in loom_projects
        }
        self.answered_requests = answered_requests(shuttle_home)
        self.working_chats = chats_in_turn()

    def still_waiting(self, found_entries: list[AwaitingEntry]) -> list[AwaitingEntry]:
        blocking_requests = {
            self.file_path(entry) for entry in found_entries if entry.kind == CHANGE_REQUEST and entry.blocks}
        return [
            entry for entry in found_entries
            if not self.is_answered(entry) and not self.is_chat_working(entry)
            and not (entry.kind == TASK_QUESTION and blocking_requests.intersection(self.named_requests(entry)))
        ]

    def file_path(self, entry: AwaitingEntry) -> Path:
        return (self.projects[entry.project].root_path / entry.path).resolve()

    def is_chat_working(self, entry: AwaitingEntry) -> bool:
        if entry.kind == TASK_QUESTION and self.managers[entry.project].get(entry.chat) in self.working_chats:
            return True
        return entry.kind in (TASK_QUESTION, CHANGE_REQUEST, WORK_REQUEST) and entry.chat in self.working_chats

    def is_answered(self, entry: AwaitingEntry) -> bool:
        if entry.kind not in (CHANGE_REQUEST, WORK_REQUEST):
            return False
        request_address = f"{entry.path}#{entry.object_id}" if entry.kind == WORK_REQUEST else entry.path
        return (self.projects[entry.project].root_path.resolve(), request_address) in self.answered_requests

    def named_requests(self, entry: AwaitingEntry) -> Iterator[Path]:
        """The change requests in the texts of a question, as paths from the root of the project or from the task file."""
        project_root = self.projects[entry.project].root_path
        entry_text = "\n".join(filter(None, (entry.question, entry.recommendation, entry.blocks)))
        for request_path in CHANGE_REQUEST_PATH.findall(entry_text):
            yield (project_root / request_path).resolve()
            yield (project_root / entry.path).parent.joinpath(request_path).resolve()
