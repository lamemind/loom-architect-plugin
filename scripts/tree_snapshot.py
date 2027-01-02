"""The files of some projects that change while a conversation works in them, whoever changes them."""

from collections.abc import Iterable
from pathlib import Path

from work_tree import WorkTree


class TreeSnapshot:
    """The working trees of the projects when the object is created."""

    def __init__(self, project_roots: Iterable[Path]):
        self.work_tree = WorkTree(*project_roots)
        self.contents_before = self.work_tree.changed_contents()
        self.commits_before = self.work_tree.head_commits()

    def changed_paths(self) -> list[Path]:
        """The files with another content than at the beginning, committed meanwhile or not."""
        contents_after = self.work_tree.changed_contents()
        found_paths = {file_path for file_path in self.contents_before.keys() | contents_after.keys()
                       if (file_path in self.contents_before) != (file_path in contents_after)
                       or self.contents_before[file_path] != contents_after[file_path]}
        for repository in self.work_tree.repositories:
            changed_names = repository.run_checked_git(
                "diff", "--name-only", "-z", self.commits_before[str(repository.project_root)], "HEAD")
            found_paths |= {repository.project_root / file_name for file_name in changed_names.split("\0") if file_name}
        return sorted(found_paths)
