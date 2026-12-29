"""Commits that stand together, also in two repositories: every one of them, or none."""

import time
from collections.abc import Callable, Sequence

from repository_file import FileChange, FormRefused, InvalidRequest, RepositoryFile, commit_changes, undo_commit

MAX_WAIT_SECONDS = 600
MAX_WRITES = 5


def wait_for_commits(repository_files: Sequence[RepositoryFile], wait_seconds: int | None = None) -> None:
    """Waits until no file has a change that its session has not committed; InvalidRequest when one keeps it. A commit
    holds whole files, with what another session left in them."""
    deadline = time.monotonic() + (MAX_WAIT_SECONDS if wait_seconds is None else wait_seconds)
    while pending_paths := [repository_file.relative_path for repository_file in repository_files
                            if not repository_file.reload_committed()]:
        if time.monotonic() >= deadline:
            raise InvalidRequest(f"a change of another session is not committed: {', '.join(pending_paths)}")
        time.sleep(1)


def hook_refusal(change_groups: Sequence[Sequence[FileChange]]) -> str:
    """What the pre-commit hooks would say of some commits, one group of changes for each, else ''. Nothing is written."""
    refusal_texts = [file_changes[0].changed_file.pre_commit_refusal(file_changes) for file_changes in change_groups]
    return "\n".join(filter(None, refusal_texts))


def commit_together(commits: Sequence[tuple[Sequence[FileChange], str]], undo_message: str,
                    last_step: Callable[[], None] = lambda: None) -> None:
    """Makes the commits in their order, each with its changes and its message, and then the last step. A failure, also a
    signal, undoes with new commits what was already committed. FormRefused when a hook refuses one of them."""
    started_changes: list[Sequence[FileChange]] = []
    try:
        for file_changes, commit_message in commits:
            started_changes.append(file_changes)
            if refusal_text := commit_changes(file_changes, commit_message):
                raise FormRefused(refusal_text)
        last_step()
    except BaseException:
        for file_changes in reversed(started_changes):
            undo_commit(file_changes, undo_message)
        raise
