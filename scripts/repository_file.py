"""A file in the working tree of a project: its text, and the commits that hold it with the files of the same change."""

import os
import re
import subprocess
import time
from contextlib import suppress
from pathlib import Path
from typing import NamedTuple, Self

LOCK_ATTEMPTS = 30
LOCK_ERROR = re.compile(r"index\.lock|\.lock': File exists|cannot lock ref")
GIT_ERROR = re.compile(r"^(fatal|error): ", re.MULTILINE)
PUSH_TIMEOUT_SECONDS = 120
PUSH_REFUSAL = re.compile(r"\[(remote )?rejected\]|^(fatal|error): ")


class InvalidRequest(Exception):
    """The file has not the form of its format, or git cannot record it."""


class RequestChanged(Exception):
    """Somebody else closed or changed the request after the triage had read it."""


class RepositoryFile:
    """A file as it was read. A file that does not exist has an empty text, and the first commit creates it."""

    def __init__(self, project_root: Path, relative_path: str):
        self.project_root = project_root
        self.relative_path = relative_path
        self.file_path = project_root / relative_path
        self.original_text = self.read_text()

    # <editor-fold desc="The text">
    def read_text(self) -> str:
        """The text with its own line ends, or the empty string when the file does not exist."""
        try:
            return self.file_path.read_bytes().decode("utf-8")
        except FileNotFoundError:
            return ""
        except (OSError, ValueError) as error:
            raise InvalidRequest(f"{self.relative_path} is not readable: {error}") from None

    def committed_text(self) -> str:
        completed = self.run_git("show", f"HEAD:./{self.relative_path}")
        return completed.stdout.decode("utf-8") if completed.returncode == 0 else ""

    def commit_time(self) -> int:
        """When the last commit of the file was made, in seconds; 0 when no commit holds it."""
        completed = self.run_git("log", "-1", "--format=%ct", "--", self.relative_path)
        return int(completed.stdout) if completed.returncode == 0 and completed.stdout.strip() else 0

    def wait_for_commit(self) -> bool:
        """Reads the file again until it has no change that nobody has committed; False when another session keeps one."""
        for _ in range(LOCK_ATTEMPTS):
            self.original_text = self.read_text()
            if self.original_text == self.committed_text():
                return True
            time.sleep(1)
        return False

    def check_unchanged(self) -> None:
        if self.read_text() != self.original_text:
            raise RequestChanged(f"{self.relative_path} changed meanwhile")

    def write_text(self, new_text: str) -> None:
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        self.file_path.write_bytes(new_text.encode("utf-8"))

    def restore_text(self, new_text: str) -> None:
        """Puts the original text back, unless HEAD records the new one or somebody else has written another."""
        if self.committed_text() == new_text or self.read_text() != new_text:
            return
        if self.original_text:
            self.write_text(self.original_text)
            return
        self.run_unlocked_git("reset", "--quiet", "--", self.relative_path)
        self.file_path.unlink()
        with suppress(OSError):  # the folder of the first object of a type leaves with it, and any other one is not empty
            self.file_path.parent.rmdir()
    # </editor-fold>

    # <editor-fold desc="The commit">
    def commit_text(self, new_text: str, commit_message: str, *companion_changes: "FileChange") -> str:
        """Replaces the file, with the companions of the change, and commits these files alone. Returns what a hook said
        when it refused the commit, else ''.

        The original texts come back whenever HEAD does not record the new ones, also after a signal.
        """
        file_changes = [FileChange(self, new_text), *companion_changes]
        for changed_file, _ in file_changes:
            changed_file.check_unchanged()
        try:
            for changed_file, changed_text in file_changes:
                changed_file.write_text(changed_text)
            return self.run_commit(commit_message, [changed_file for changed_file, _ in file_changes])
        finally:
            for changed_file, changed_text in file_changes:
                changed_file.restore_text(changed_text)

    def run_commit(self, commit_message: str, changed_files: list[Self]) -> str:
        new_paths = [changed_file.relative_path for changed_file in changed_files if not changed_file.original_text]
        if new_paths:  # `commit --only` refuses a path that git does not know
            self.run_unlocked_git("add", "--intent-to-add", "--", *new_paths)
        completed = self.run_unlocked_git("commit", "--only", "--quiet", "-m", commit_message, "--",
                                          *(changed_file.relative_path for changed_file in changed_files))
        if completed.returncode == 0:
            return ""
        error_text = git_message(completed)
        if not error_text or LOCK_ERROR.search(error_text) or GIT_ERROR.search(error_text):
            raise InvalidRequest(f"git did not commit {self.relative_path}: {error_text}")
        return error_text

    def push_commit(self) -> str:
        """Pushes the current branch where git is configured to, never by force. Returns why git did not, else ''."""
        try:
            completed = self.run_git("push", "--quiet", timeout=PUSH_TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            return f"no answer in {PUSH_TIMEOUT_SECONDS} seconds"
        if completed.returncode == 0:
            return ""
        error_lines = completed.stderr.decode("utf-8", "replace").strip().splitlines() or ["git gave no reason"]
        return next((line for line in error_lines if PUSH_REFUSAL.search(line.strip())), error_lines[-1]).strip()

    def run_unlocked_git(self, *git_arguments: str) -> subprocess.CompletedProcess:
        """Waits while another session is committing in the same working tree."""
        for _ in range(LOCK_ATTEMPTS):
            completed = self.run_git(*git_arguments)
            if completed.returncode == 0 or not LOCK_ERROR.search(git_message(completed)):
                break
            time.sleep(1)
        return completed

    def run_git(self, *git_arguments: str, timeout: int | None = None) -> subprocess.CompletedProcess:
        # English for GIT_ERROR, and no prompt: nobody is there to write a password.
        git_environment = {**os.environ, "LANGUAGE": "en", "GIT_TERMINAL_PROMPT": "0"}
        return subprocess.run(["git", *git_arguments], cwd=self.project_root, env=git_environment, capture_output=True,
                              timeout=timeout)
    # </editor-fold>


class FileChange(NamedTuple):
    """A file with the text that a commit gives it."""
    changed_file: RepositoryFile
    new_text: str


def git_message(completed: subprocess.CompletedProcess) -> str:
    return (completed.stderr + completed.stdout).decode("utf-8", "replace").strip()
