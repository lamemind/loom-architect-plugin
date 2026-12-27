"""The preflights of the tasks, one at a time: each is a headless turn that another program launches and describes.

The launcher is a command with these subcommands, all with `--root <project>`:
- `open <task> preflight --context -` starts the turn in a process of its own, with a text of the input added to its
  prompt, and prints a line `sessionId: <id>`
- `status <id> --wait <seconds> --json` waits for its end and prints `state.pid` and `outcome.result.text`. Its exit code
  is 0 when the turn has ended, 4 when a permission was denied in it, 3 while it works, and 1 when it failed

The launcher records which conversation manages a turn only for a perimeter of tasks, which a work package is not. The
file of the links of the project says it instead: one JSON object for each line, in which the last line that names a field
of a conversation wins. Without a manager a preflight that stops on a question looks like any other chat that has ended.
"""

import json
import os
import re
import signal
import subprocess
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from activity_models import answer_records
from conversation import usage_tokens
from preparation_conversations import PLUGIN_ROOT, question_blocks

PREFLIGHT_NOTE_PATH = PLUGIN_ROOT / "preparation" / "preflight-note.md"
COMPLETED_LINES = ("✅ Preflight completato", "🛫 Nessuna ambiguità rilevata")
QUESTION_LINE = "❓ Domanda per l'orchestrator"
SESSION_LINE = re.compile(r"^sessionId:\s*(\S+)", re.M)
WAIT_SECONDS = 60
WORKING_EXIT_CODE = 3
ENDED_EXIT_CODES = (0, 4)
STOP_SECONDS = 5  # the shuttle kills the job 10 seconds after its signal


class PreflightError(Exception):
    """The preflight did not start, or it ended without a text."""


class StopSignal:
    """SIGTERM as an exception, which can wait for the end of a step that must not be cut in the middle."""

    def __init__(self):
        self.is_deferred = False
        self.is_received = False
        signal.signal(signal.SIGTERM, self.handle_signal)

    def handle_signal(self, *_: object) -> None:
        self.is_received = True
        if not self.is_deferred:
            sys.exit(143)

    @contextmanager
    def deferred(self) -> Iterator[None]:
        self.is_deferred = True
        try:
            yield
        finally:
            self.is_deferred = False
        if self.is_received:
            sys.exit(143)


@dataclass(frozen=True)
class PreflightEnd:
    session_id: str
    final_text: str

    @property
    def is_completed(self) -> bool:
        return any(line_text.replace("**", "").strip().startswith(COMPLETED_LINES)
                   for line_text in self.final_text.splitlines())

    @property
    def questions(self) -> dict[str, str]:
        return {} if self.is_completed else question_blocks(self.final_text)

    @property
    def is_marked(self) -> bool:
        """Whether the text begins with the line that shows the chat among those that wait for the human."""
        return self.final_text.replace("**", "").replace("`", "").lstrip().startswith(QUESTION_LINE)


class SessionLinks:
    """The file of the links of the project, which other programs read and write too."""

    def __init__(self, links_path: Path, manager_id: str, package_name: str):
        self.links_path = links_path
        self.manager_id = manager_id
        self.package_name = package_name

    def append_link(self, session_id: str, **link_fields: str) -> None:
        link = {"sessionId": session_id, **link_fields, "ts": datetime.now(timezone.utc).isoformat()}
        self.links_path.parent.mkdir(parents=True, exist_ok=True)
        with self.links_path.open("a", encoding="utf-8") as links_file:
            links_file.write(json.dumps(link, ensure_ascii=False) + "\n")

    def record_manager(self, session_id: str) -> None:
        self.append_link(session_id, orchestratorSession=self.manager_id, preparation=self.package_name)

    def release_earlier_preflights(self, task_id: str, new_session_id: str) -> None:
        """The preflight of an earlier preparation asks about texts that have changed: it no longer waits for the human."""
        known_links: dict[str, dict] = {}
        for line_text in self.links_path.read_text(encoding="utf-8").splitlines():
            try:
                link = json.loads(line_text)
                known_links.setdefault(link["sessionId"], {}).update(link)
            except (ValueError, KeyError, TypeError):  # a line that another program is writing
                continue
        for session_id, link in known_links.items():
            is_managed = link.get("orchestratorSession") and link.get("preparation") == self.package_name
            if is_managed and link.get("taskId") == task_id and session_id != new_session_id:
                self.append_link(session_id, orchestratorSession="")


class PreflightRunner:
    def __init__(self, launcher: str, project_root: Path, session_links: SessionLinks, stop_signal: StopSignal,
                 timeout_seconds: int):
        self.launcher = launcher
        self.project_root = project_root
        self.session_links = session_links
        self.stop_signal = stop_signal
        self.timeout_seconds = timeout_seconds

    def run_preflight(self, task_id: str) -> PreflightEnd:
        with self.stop_signal.deferred():  # a turn whose id is lost could not be stopped
            session_id = self.open_turn(task_id)
        try:
            self.session_links.record_manager(session_id)
            self.session_links.release_earlier_preflights(task_id, session_id)
            print(f"preflight {task_id}: conversation {session_id}")
            return PreflightEnd(session_id, self.wait_for_text(session_id))
        finally:
            self.stop_turn(session_id)

    def open_turn(self, task_id: str) -> str:
        # In a session of its own, because the signal of the shuttle reaches every process of the group of the job.
        completed = self.run_launcher("open", task_id, "preflight", "--context", "-", is_detached=True,
                                      input_text=PREFLIGHT_NOTE_PATH.read_text(encoding="utf-8"))
        session_match = SESSION_LINE.search(completed.stdout)
        if completed.returncode != 0 or session_match is None:
            raise PreflightError(f"the preflight of {task_id} did not start: {completed.stderr.strip()[:500]}")
        return session_match[1]

    def wait_for_text(self, session_id: str) -> str:
        time_limit = time.monotonic() + self.timeout_seconds
        while time.monotonic() < time_limit:
            exit_code, status_fields = self.read_status(session_id, WAIT_SECONDS)
            if exit_code == WORKING_EXIT_CODE:
                continue
            outcome = status_fields.get("outcome") or {}
            result = outcome.get("result") or {}
            if exit_code not in ENDED_EXIT_CODES or not str(result.get("text") or "").strip():
                raise PreflightError(f"the preflight {session_id} failed: {outcome.get('reason') or result.get('text')}")
            for denial in result.get("denials") or []:
                print(f"denied in {session_id}: {denial}")
            return result["text"]
        raise PreflightError(f"the preflight {session_id} did not end in {self.timeout_seconds} seconds")

    def read_status(self, session_id: str, wait_seconds: int) -> tuple[int, dict]:
        completed = self.run_launcher("status", session_id, "--wait", str(wait_seconds), "--json")
        try:
            return completed.returncode, json.loads(completed.stdout)
        except ValueError:
            raise PreflightError(f"no status of the preflight {session_id}: {completed.stderr.strip()[:500]}") from None

    def stop_turn(self, session_id: str) -> None:
        """Ends the turn when it still works: its process is outside the group that the shuttle ends."""
        try:
            exit_code, status_fields = self.read_status(session_id, 0)
            process_id = (status_fields.get("state") or {}).get("pid")
            if exit_code != WORKING_EXIT_CODE or not process_id:
                return
            os.killpg(process_id, signal.SIGTERM)
            time_limit = time.monotonic() + STOP_SECONDS
            while time.monotonic() < time_limit:
                os.killpg(process_id, 0)
                time.sleep(0.2)
            os.killpg(process_id, signal.SIGKILL)
        except ProcessLookupError:
            return
        except PreflightError as error:
            print(f"the preflight could not be stopped: {error}")

    def run_launcher(
        self, subcommand: str, *arguments: str, input_text: str | None = None, is_detached: bool = False
    ) -> subprocess.CompletedProcess:
        input_option = {"stdin": subprocess.DEVNULL} if input_text is None else {"input": input_text}
        try:
            return subprocess.run([self.launcher, subcommand, *arguments, "--root", str(self.project_root)], text=True,
                                  capture_output=True, start_new_session=is_detached, **input_option)
        except OSError as error:
            raise PreflightError(f"{self.launcher} did not start: {error}") from None


def transcript_tokens(session_id: str) -> int | None:
    """The tokens of a conversation that another program launched; None when its transcript has no answer."""
    usage_of_message = {}
    for record in answer_records(session_id):  # from the last one, and an answer with several blocks has several records
        usage_of_message.setdefault(record["message"].get("id"), record["message"].get("usage") or {})
    return sum(map(usage_tokens, usage_of_message.values())) if usage_of_message else None
