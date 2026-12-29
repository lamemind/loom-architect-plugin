"""The queue of the shuttle, for the commands that write jobs in it, and what those commands share.

A job is a file of `<home>/queue`, which the shuttle moves to `<home>/runs/<id>/job.json` when it launches it.
"""

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path

PERMISSION_MODES = ["acceptEdits", "auto", "manual", "dontAsk", "plan"]
DEFAULT_PERMISSION_MODE = "manual"


class WrongUsage(Exception):
    """The command cannot start with these arguments."""


def absolute_path(path_text: str) -> Path:
    return Path(path_text).expanduser().resolve()


def project_path(path_text: str) -> str:
    """The argument of a command that names a path from the root of any project."""
    if Path(path_text).is_absolute() or ".." in Path(path_text).parts:
        raise argparse.ArgumentTypeError(f"not a path from the root of a project: {path_text}")
    return path_text


def read_json_object(json_path: Path) -> dict:
    """The object of a file, or an empty one: the shuttle moves the files while a command reads them."""
    try:
        content = json.loads(json_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return content if isinstance(content, dict) else {}


def unfinished_jobs(shuttle_home: Path) -> list[dict]:
    """The jobs in the queue and the running ones."""
    # The shuttle moves a job from the queue to the runs: read in this order, no job can be missed.
    waiting_jobs = [read_json_object(job_path) for job_path in (shuttle_home / "queue").glob("*.json")]
    running_jobs = [
        read_json_object(state_path.with_name("job.json")) for state_path in (shuttle_home / "runs").glob("*/run.json")
        if read_json_object(state_path).get("status") == "running"
    ]
    return waiting_jobs + running_jobs


def request_of_job(job: dict, script_name: str, job_command: str) -> tuple[str, str] | None:
    """The root and the address of the request of a job that runs `<script> <command> ... <request>`, else None."""
    command = job.get("command")
    if not isinstance(command, list) or len(command) < 3 or command[1] != job_command:
        return None
    return (job.get("cwd"), command[-1]) if Path(str(command[0])).name == script_name else None


def requests_of_jobs(jobs: list[dict], script_name: str, job_command: str) -> set[tuple[str, str]]:
    return {found_key for job in jobs if (found_key := request_of_job(job, script_name, job_command))}


def write_spent_tokens(run_folder: str, spent_tokens: int) -> None:
    if spent_tokens:  # without the file the number is unknown, and not zero
        Path(run_folder, "tokens.txt").write_text(f"{spent_tokens}\n", encoding="utf-8")


def utc_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


def slug_text(plain_text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", plain_text.lower()).strip("-")


class HeldJob:
    """A job written in the folder of the queue, which the shuttle sees only when it is released."""

    def __init__(self, queue_folder: Path, job_name: str, job: dict):
        self.job_path = queue_folder / f"{job_name}.json"
        self.held_path = queue_folder / f".{job_name}.json.tmp"
        self.held_path.write_text(json.dumps(job, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    def release(self) -> None:
        self.held_path.rename(self.job_path)

    def drop(self) -> None:
        """Removes the job, unless it was released."""
        self.held_path.unlink(missing_ok=True)


def write_job(queue_folder: Path, job_name: str, job: dict) -> None:
    HeldJob(queue_folder, job_name, job).release()


def check_shuttle_home(shuttle_home: Path | None) -> None:
    if shuttle_home is None or not (shuttle_home / "queue").is_dir():
        raise WrongUsage("--shuttle-home, or $LOOM_SHUTTLE_HOME, must name the folder of the shuttle with its queue")


def project_permission_mode(project_root: Path, settings_path: str | None) -> str:
    """The mode that the project declares for its conversations, except one that skips the permissions."""
    declared_mode = read_json_object(project_root / settings_path).get("permissionMode") if settings_path else None
    return declared_mode if declared_mode in PERMISSION_MODES else DEFAULT_PERMISSION_MODE
