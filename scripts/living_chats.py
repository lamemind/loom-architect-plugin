"""The chats of Claude Code that a process keeps open now, on a system with /proc.

Claude Code keeps a file for each of its processes. The file of a killed process stays, and the system gives its number
to another program: only the start time tells them apart.
"""

from pathlib import Path

from job_queue import read_json_object
from shared_project import CLAUDE_FOLDER

START_TIME_INDEX = 22 - 3


def process_start(process_id: int) -> str | None:
    """When a process started, in ticks from the boot; None when it has ended, or on a system without /proc."""
    try:
        process_state = Path(f"/proc/{process_id}/stat").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    # the second field, the name of the program, can hold spaces and parentheses: the third follows the last one
    return process_state.rpartition(")")[2].split()[START_TIME_INDEX]


def living_chats() -> dict[str, str]:
    """The status of every chat with a process, by the id of the chat."""
    found_chats = {}
    for state_path in (CLAUDE_FOLDER / "sessions").glob("*.json"):
        process_state = read_json_object(state_path)
        if not state_path.stem.isdecimal() or not isinstance(process_state.get("sessionId"), str):
            continue
        if process_start(int(state_path.stem)) == str(process_state.get("procStart")):
            found_chats[process_state["sessionId"]] = str(process_state.get("status"))
    return found_chats
