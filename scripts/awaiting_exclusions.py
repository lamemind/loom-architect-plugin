"""Which entries do not wait for the human now: the answer is already on its way, or somebody else can still give it.

- a proposal whose answer is a job of the shuttle in the queue or running, also under the delegation, or whose chat is in
  a turn: an answer written in the chat leaves no job
- a question of a task whose chat is in a turn, or is managed by another chat that is in a turn. When the manager stops
  or closes, the answer is up to the human again
- a question of a preparation whose job is in the queue or running, or whose chat is in a turn
- a question of a preflight that the chat of a preparation guides, also when that chat has stopped: its agent answers, and
  asks the human in its own chat what it cannot decide. What it leaves undone is the entry of the preparation
- a question of a task that waits for a blocking change request with a proposal: the change request is the entry of that
  stop, and the question comes back when the request is closed and the task is still waiting

Nothing here changes a file. An entry left out comes back by itself when the job or the turn ends without a closure.
"""

import json
import re
from collections.abc import Iterator
from pathlib import Path

from awaiting_entries import CHANGE_REQUEST, TASK_QUESTION, WORK_REQUEST, AwaitingEntry
from job_queue import unfinished_jobs
from living_chats import living_chats
from preparation_jobs import is_preparation, recorded_runs
from project_files import FileReader, Project

SESSION_LINKS_PATH = Path(".claude", "loom", "session-tasks.jsonl")
STEP_STATES_FOLDER = Path(".claude", "loom", "drive")
# The chat that guides a step, and the one of the step. `lasciato` is a step that its guide has handed over.
STEP_GUIDE = re.compile(r"\AStato: (?:aperto|chiuso) · (\S+)$.*?^- sessionId: (\S+)$", re.M | re.S)
# `shell` is a turn whose command still works in the background
TURN_STATUSES = ("busy", "shell")
TRIAGE_COMMAND = "triage.py"
ANSWER_COMMAND = "run-answer"
CHANGE_REQUEST_PATH = re.compile(r"[^\s`()\[\]<>«»\"']*architecture/change-requests/[\w.-]+\.md")


# <editor-fold desc="The chats">
def chats_in_turn() -> set[str]:
    """The chats that a process of Claude Code is working on now."""
    return {session_id for session_id, chat_status in living_chats().items() if chat_status in TURN_STATUSES}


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


def step_guides(loom_project: Project, file_reader: FileReader) -> dict[str, str]:
    """The chat that guides each step of a task launched by another chat, by the chat of the step."""
    state_texts = (file_reader.read(state_path) or ""
                   for state_path in file_reader.markdown_files(loom_project.root_path / STEP_STATES_FOLDER))
    return {found[2]: found[1] for found in map(STEP_GUIDE.search, state_texts) if found}
# </editor-fold>


def answered_requests(waiting_jobs: list[dict]) -> set[tuple[Path, str]]:
    """The folder of the project and the address of every request whose answer is in the queue or running."""
    found_requests = set()
    for job in waiting_jobs:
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
        self.unfinished_jobs = unfinished_jobs(shuttle_home)
        self.answered_requests = answered_requests(self.unfinished_jobs)
        self.working_chats = chats_in_turn()
        self.preparations = recorded_runs(shuttle_home / "runs")
        self.working_preparations = {
            package_name for package_name, package_runs in self.preparations.items()
            if any(package_run.chat_id in self.working_chats for package_run in package_runs)
            or any(is_preparation(job, package_name) for job in self.unfinished_jobs)
        }
        self.agent_questions = self.chats_of_agents(loom_projects, file_reader)

    def chats_of_agents(self, loom_projects: list[Project], file_reader: FileReader) -> set[str]:
        """The chats whose questions are up to the agent of a preparation: those of a preparation that works, and those of
        every preflight that the chat of a preparation guides."""
        chats_of_package = {package_name: {package_run.chat_id for package_run in package_runs}
                            for package_name, package_runs in self.preparations.items()}
        working_agents = {chat_id for package_name in self.working_preparations for chat_id in chats_of_package[package_name]}
        preparation_chats = set().union(*chats_of_package.values())
        if not preparation_chats:
            return set()
        return working_agents | {
            step_chat for loom_project in loom_projects
            for step_chat, guide_chat in step_guides(loom_project, file_reader).items() if guide_chat in preparation_chats}

    def still_waiting(self, found_entries: list[AwaitingEntry]) -> list[AwaitingEntry]:
        blocking_requests = {
            self.file_path(entry) for entry in found_entries if entry.kind == CHANGE_REQUEST and entry.blocks}
        return [
            entry for entry in found_entries
            if not self.is_answered(entry) and not self.is_chat_working(entry)
            and not (entry.kind == TASK_QUESTION and entry.chat in self.agent_questions)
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
