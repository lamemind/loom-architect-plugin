"""The working tree of a project with its submodules, which several sessions change at the same time.

Whoever works in it tells its own changes from those of the others by the content of the files: a path that git reports
as changed, with its bytes. The paths are absolute, because a project can have several repositories.
"""

import os
import tempfile
from collections.abc import Sequence
from contextlib import suppress
from pathlib import Path

from repository_file import GitFolder, InvalidRequest, git_message

MAX_CONTENT_BYTES = 5_000_000
# What stands for a content that cannot be written back: it can be compared, and nothing more.
UNREADABLE_MARK = b"\0content not kept: "


def file_content(file_path: Path) -> bytes | None:
    """The bytes of a file; None when it does not exist."""
    if file_path.is_symlink():
        return UNREADABLE_MARK + os.fsencode(os.readlink(file_path))
    if file_path.is_dir():  # a submodule: its content is its commit
        return UNREADABLE_MARK + GitFolder(file_path).run_git("rev-parse", "HEAD").stdout
    try:
        file_state = file_path.stat()
        if file_state.st_size > MAX_CONTENT_BYTES:
            return UNREADABLE_MARK + f"{file_state.st_size} {file_state.st_mtime_ns}".encode()
        return file_path.read_bytes()
    except (FileNotFoundError, NotADirectoryError):
        return None
    except OSError as error:
        raise InvalidRequest(f"{file_path} is not readable: {error}") from None


def is_writable_content(content: bytes | None) -> bool:
    return content is None or not content.startswith(UNREADABLE_MARK)


class WorkRepository(GitFolder):
    """A repository of the project, from its top folder."""

    def changed_paths(self) -> list[Path]:
        """The files with a change that nobody has committed, also the new ones. A submodule counts when its commit is
        another one, and not for the files inside it, which belong to its own repository."""
        completed = self.run_git("--no-optional-locks", "status", "--porcelain=v1", "-z", "--no-renames",
                                 "--untracked-files=all", "--ignore-submodules=dirty")
        if completed.returncode != 0:
            raise InvalidRequest(f"git status failed: {git_message(completed)}")
        # every entry is two letters, a space and the path from the top folder
        return [self.project_root / os.fsdecode(status_entry[3:]) for status_entry in completed.stdout.split(b"\0")
                if status_entry]

    def head_commit(self) -> str:
        return self.run_checked_git("rev-parse", "HEAD")

    def committed_content(self, file_path: Path, commit_id: str = "HEAD") -> bytes | None:
        completed = self.run_git("cat-file", "--filters", f"{commit_id}:{self.relative_name(file_path)}")
        return completed.stdout if completed.returncode == 0 else None

    def patch_of(self, file_paths: Sequence[Path]) -> bytes:
        """The changes of some files against the last commit, also of the new ones. The index of the others is not used."""
        with tempfile.TemporaryDirectory() as index_folder:
            index_environment = {"GIT_INDEX_FILE": str(Path(index_folder, "index"))}
            self.run_checked_git("read-tree", "HEAD", environment=index_environment)
            self.run_checked_git("--literal-pathspecs", "add", "--all", "--", *map(self.relative_name, file_paths),
                                 environment=index_environment)
            return self.run_git("diff", "--cached", "--binary", "HEAD", environment=index_environment).stdout

    def undo_changes(self, file_paths: Sequence[Path]) -> None:
        """Brings back the files of the last commit, and removes those that it does not have."""
        for file_path in file_paths:
            file_name = self.relative_name(file_path)
            if self.run_git("cat-file", "-e", f"HEAD:{file_name}").returncode == 0:
                completed = self.run_unlocked_git("--literal-pathspecs", "restore", "--source=HEAD", "--staged", "--worktree",
                                                  "--", file_name)
                if completed.returncode != 0:
                    raise InvalidRequest(f"{file_name} is not restored: {git_message(completed)}")
                continue
            self.run_unlocked_git("--literal-pathspecs", "reset", "--quiet", "--", file_name)
            file_path.unlink(missing_ok=True)
            with suppress(OSError):  # the folders that the file has created leave with it, and one with other files stays
                for parent_folder in file_path.relative_to(self.project_root).parents[:-1]:
                    (self.project_root / parent_folder).rmdir()

    def relative_name(self, file_path: Path) -> str:
        return file_path.relative_to(self.project_root).as_posix()

    def is_ancestor(self, commit_id: str, later_commit: str) -> bool:
        return self.run_git("merge-base", "--is-ancestor", commit_id, later_commit).returncode == 0

    def commits_since(self, commit_id: str) -> list[str]:
        """The hash and the title of every commit after another one, from the first."""
        return self.run_checked_git("log", "--reverse", "--format=%H %s", f"{commit_id}..HEAD").splitlines()


class WorkTree:
    """The repositories of some folders, i.e. of the project and of the objects that its work can write, with those of
    their submodules at any depth."""

    def __init__(self, *work_folders: Path):
        found_folders: dict[Path, None] = {}
        for work_folder in work_folders:
            top_folder = Path(GitFolder(work_folder).run_checked_git("rev-parse", "--show-toplevel"))
            submodule_folders = GitFolder(top_folder).run_checked_git(
                "submodule", "--quiet", "foreach", "--recursive", "pwd").splitlines()
            found_folders |= dict.fromkeys([top_folder, *map(Path, submodule_folders)])
        self.repositories = [WorkRepository(folder_path) for folder_path in found_folders]

    def repository_of(self, file_path: Path) -> WorkRepository | None:
        """The innermost repository with the file; None when the file is outside the project."""
        containing = [repository for repository in self.repositories if file_path.is_relative_to(repository.project_root)]
        return max(containing, key=lambda repository: len(repository.project_root.parts), default=None)

    def repository_at(self, folder_path: Path) -> WorkRepository | None:
        return next((repository for repository in self.repositories if repository.project_root == folder_path), None)

    def changed_contents(self) -> dict[Path, bytes | None]:
        """The content of every file with a change that nobody has committed."""
        return {file_path: file_content(file_path) for repository in self.repositories
                for file_path in repository.changed_paths()}

    def head_commits(self) -> dict[str, str]:
        return {str(repository.project_root): repository.head_commit() for repository in self.repositories}
