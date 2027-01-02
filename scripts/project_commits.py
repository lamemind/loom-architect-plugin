"""The commit and the push of the changes that a command has planned in one project."""

from collections.abc import Sequence

from repository_file import FileChange, FormRefused, RepositoryFile, commit_changes


def commit_project_changes(file_changes: Sequence[FileChange], commit_message: str) -> str:
    """One commit with changes of one project. Returns its short hash; FormRefused when a hook refuses it."""
    if refusal_text := commit_changes(file_changes, commit_message):
        raise FormRefused(refusal_text)
    return file_changes[0].changed_file.run_checked_git("rev-parse", "--short", "HEAD")


def push_failure(concerned_files: Sequence[RepositoryFile], is_behind: bool = False) -> str:
    """Pushes the project when a commit of one of the files has not left yet, also one of an interrupted command, or when
    the caller knows it. Returns why git did not, else ''. A project without a remote has nothing to push."""
    main_file = concerned_files[0]
    if not main_file.run_git("remote").stdout.strip():
        return ""
    return main_file.push_commit() if is_behind or any(map(has_unpushed_commit, concerned_files)) else ""


def has_unpushed_commit(repository_file: RepositoryFile) -> bool:
    completed = repository_file.run_git("log", "-1", "--format=%h", "HEAD", "--not", "--remotes", "--",
                                        repository_file.relative_path)
    return bool(completed.stdout.strip())
