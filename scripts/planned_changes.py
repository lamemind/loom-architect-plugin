"""The changes of an answer in the files of several projects, composed before any of them is written.

A file that another session is changing would enter the commit with its change, so a file to change is waited for. A file
that already has the new text is left out: a repeated answer writes only what is missing.
"""

import time
from collections.abc import Callable
from pathlib import Path

from joint_commits import wait_for_commits
from repository_file import FileChange, RepositoryFile

COMMIT_WAIT_SECONDS = 30


class PlannedChanges:
    def __init__(self, project_roots: dict[str, Path]):
        self.project_roots = project_roots
        self.files: dict[tuple[str, str], RepositoryFile] = {}
        self.new_texts: dict[tuple[str, str], str] = {}
        self.wait_deadline = time.monotonic() + COMMIT_WAIT_SECONDS

    def edit(self, project_id: str, relative_path: str, edit_text: Callable[[str], str]) -> None:
        """Changes a text, after the earlier changes of the same file. InvalidRequest when another session does not commit
        its own in time."""
        file_key = project_id, relative_path
        changed_file = self.files.setdefault(file_key, RepositoryFile(self.project_roots[project_id], relative_path))
        current_text = self.new_texts.get(file_key, changed_file.original_text)
        if edit_text(current_text) == current_text:
            return
        if file_key not in self.new_texts:
            wait_for_commits([changed_file], max(0, int(self.wait_deadline - time.monotonic())))
            current_text = changed_file.original_text
        self.new_texts[file_key] = edit_text(current_text)

    def changes_of(self, project_id: str) -> list[FileChange]:
        file_changes = [FileChange(changed_file, self.new_texts[file_key]) for file_key, changed_file in self.files.items()
                        if file_key[0] == project_id and file_key in self.new_texts]
        return [file_change for file_change in file_changes if not file_change.is_empty]

    def files_of(self, project_id: str) -> list[RepositoryFile]:
        """Every file that the answer concerns, also one that an interrupted answer has already changed."""
        return [found_file for (file_project, _), found_file in self.files.items() if file_project == project_id]

    def project_ids(self, last_project: str) -> list[str]:
        """The projects with a file, and at the end the one whose commit must follow the others."""
        found_projects = dict.fromkeys(project_id for project_id, _ in self.files if project_id != last_project)
        return [*found_projects, last_project]
