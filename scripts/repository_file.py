"""A file in the working tree of a project: its text, and the commits that hold it with the files of the same change."""

import os
import re
import subprocess
import tempfile
import time
from collections.abc import Sequence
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


class FormRefused(Exception):
    """A hook refuses the texts that a command must commit. The message is the one of the hook."""


class GitFolder:
    """A folder of a repository, where git runs without asking anything."""

    def __init__(self, project_root: Path):
        self.project_root = project_root

    def run_checked_git(self, *git_arguments: str, **run_options: object) -> str:
        completed = self.run_git(*git_arguments, **run_options)
        if completed.returncode != 0:
            raise InvalidRequest(f"git {git_arguments[0]} failed: {git_message(completed)}")
        return completed.stdout.decode("utf-8").strip()

    def run_unlocked_git(self, *git_arguments: str) -> subprocess.CompletedProcess:
        """Waits while another session is committing in the same working tree."""
        for _ in range(LOCK_ATTEMPTS):
            completed = self.run_git(*git_arguments)
            if completed.returncode == 0 or not LOCK_ERROR.search(git_message(completed)):
                break
            time.sleep(1)
        return completed

    def run_git(self, *git_arguments: str, timeout: int | None = None, input_text: str = "",
                environment: dict[str, str] | None = None) -> subprocess.CompletedProcess:
        # English for GIT_ERROR, and no prompt: nobody is there to write a password.
        git_environment = {**os.environ, "LANGUAGE": "en", "GIT_TERMINAL_PROMPT": "0", **(environment or {})}
        return subprocess.run(["git", *git_arguments], cwd=self.project_root, env=git_environment, capture_output=True,
                              timeout=timeout, input=input_text.encode("utf-8"))


class RepositoryFile(GitFolder):
    """A file as it was read. A file that does not exist has an empty text, and the first commit creates it."""

    def __init__(self, project_root: Path, relative_path: str):
        super().__init__(project_root)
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
            if self.reload_committed():
                return True
            time.sleep(1)
        return False

    def reload_committed(self) -> bool:
        """Reads the file again, and says whether git has committed what it holds."""
        self.original_text = self.read_text()
        return self.original_text == self.committed_text()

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
        return refusal_text(completed, self.relative_path)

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

    def pre_commit_refusal(self, file_changes: Sequence["FileChange"]) -> str:
        """What the pre-commit hook would say of these changes, all of this repository, else ''. No file changes and
        nothing is committed: the hook reads an index of its own."""
        folder_prefix = self.run_git("rev-parse", "--show-prefix").stdout.decode("utf-8").strip()
        with tempfile.TemporaryDirectory() as index_folder:
            index_environment = {"GIT_INDEX_FILE": str(Path(index_folder, "index"))}
            self.run_checked_git("read-tree", "HEAD", environment=index_environment)
            for changed_file, new_text in file_changes:
                blob_id = self.run_checked_git("hash-object", "-w", "--stdin", input_text=new_text)
                self.run_checked_git(
                    "update-index", "--add", "--cacheinfo", f"100644,{blob_id},{folder_prefix}{changed_file.relative_path}",
                    environment=index_environment)
            completed = self.run_git("hook", "run", "--ignore-missing", "pre-commit", environment=index_environment)
        return refusal_text(completed, self.relative_path)
    # </editor-fold>


class FileChange(NamedTuple):
    """A file with the text that a commit gives it."""
    changed_file: RepositoryFile
    new_text: str

    @property
    def is_empty(self) -> bool:
        return self.new_text == self.changed_file.original_text


def commit_changes(file_changes: Sequence[FileChange], commit_message: str) -> str:
    """One commit with changes of one repository. Returns what a hook said when it refused the commit, else ''."""
    (main_file, main_text), *companion_changes = file_changes
    return main_file.commit_text(main_text, commit_message, *companion_changes)


def undo_commit(file_changes: Sequence[FileChange], commit_message: str) -> None:
    """Brings back, with a new commit, the texts from before a commit of `commit_changes`; nothing when HEAD does not
    record it. InvalidRequest when somebody changed one of its files since."""
    recorded_files = [changed_file for changed_file, new_text in file_changes if changed_file.committed_text() == new_text]
    if not recorded_files:
        return
    for changed_file, new_text in file_changes:
        if changed_file.read_text() != new_text:
            raise InvalidRequest(f"{changed_file.relative_path} changed after its commit, which cannot be undone")
    for changed_file, _ in file_changes:
        if changed_file.original_text:
            changed_file.write_text(changed_file.original_text)
        else:
            changed_file.file_path.unlink()
    changed_paths = [changed_file.relative_path for changed_file, _ in file_changes]
    hook_refusal = refusal_text(recorded_files[0].run_unlocked_git(
        "commit", "--only", "--quiet", "-m", commit_message, "--", *changed_paths), changed_paths[0])
    if hook_refusal:
        raise InvalidRequest(f"the commit of {', '.join(changed_paths)} is not undone: {hook_refusal}")


def refusal_text(completed: subprocess.CompletedProcess, relative_path: str) -> str:
    """What a hook said when it refused, else ''; InvalidRequest when it was git that failed."""
    if completed.returncode == 0:
        return ""
    error_text = git_message(completed)
    if not error_text or LOCK_ERROR.search(error_text) or GIT_ERROR.search(error_text):
        raise InvalidRequest(f"git did not commit {relative_path}: {error_text}")
    return error_text


def git_message(completed: subprocess.CompletedProcess) -> str:
    return (completed.stderr + completed.stdout).decode("utf-8", "replace").strip()
