"""The changes of one conversation in a working tree that other sessions change too, and how they are undone.

A file belongs to the conversation when its transcript shows it written with a tool, or when the conversation declares it.
Before a file is undone, its content is compared with the one that the conversation has left: when they differ another
session has changed the file meanwhile, and nobody touches it.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from delivery_conversation import ReportedFile
from job_queue import slug_text
from work_tree import WorkTree, is_writable_content
from written_files import real_path, same_content, written_contents


@dataclass(frozen=True)
class UndoneChanges:
    """`kept_paths` are the files of the conversation that another session has changed. Nobody knows who has changed the
    ones of `unknown_paths` since the work began."""
    patch_paths: tuple[Path, ...]
    kept_paths: tuple[Path, ...]
    unknown_paths: tuple[Path, ...]

    def notes(self) -> list[str]:
        """What the output of the job says of them."""
        return [
            *([f"changes undone, and saved in {', '.join(patch_path.name for patch_path in self.patch_paths)}"]
              if self.patch_paths else []),
            *(f"not undone, because another session has changed it too: {file_path}" for file_path in self.kept_paths),
            *(f"changed during the work, and nobody knows by whom: {file_path}" for file_path in self.unknown_paths)]


class OwnChanges:
    """`base_commits` are the last ones when the conversation began, by the folder of their repository."""

    def __init__(self, work_tree: WorkTree, session_id: str, base_commits: dict[str, str]):
        self.work_tree = work_tree
        self.session_id = session_id
        self.base_commits = base_commits
        self.contents_before = work_tree.changed_contents()
        self.contents_after: dict[Path, bytes | None] = {}
        self.reported_files: dict[Path, bool] = {}

    # <editor-fold desc="What belongs to the conversation">
    def read_contents(self) -> None:
        """To call as soon as a turn ends: the files written by a program have no other trace."""
        self.contents_after = self.work_tree.changed_contents()

    def add_reported(self, reported_files: Iterable[ReportedFile]) -> None:
        self.reported_files |= {real_path(reported.path): reported.is_from_command for reported in reported_files}

    def content_before(self, file_path: Path) -> bytes | None:
        if file_path in self.contents_before:
            return self.contents_before[file_path]
        repository = self.work_tree.repository_of(file_path)
        return repository.committed_content(file_path, self.base_commits[str(repository.project_root)]) if repository else None

    def left_contents(self) -> dict[Path, bytes | None]:
        """The content that the conversation has left in each of its files."""
        written = {file_path: content for file_path, content in written_contents(self.session_id, self.content_before).items()
                   if self.work_tree.repository_of(file_path)}
        reported = {file_path: self.contents_after[file_path] for file_path, is_from_command in self.reported_files.items()
                    if file_path in self.contents_after and (is_from_command or file_path not in written)}
        return written | reported

    def pending_paths(self) -> list[Path]:
        """The files of the conversation with a change that nobody has committed."""
        current_contents = self.work_tree.changed_contents()
        return [file_path for file_path in self.left_contents()
                if file_path in current_contents and not self.is_as_before(file_path, current_contents[file_path])]

    def uncommitted_paths(self, committed_repositories: Iterable[Path]) -> list[Path]:
        """What a concluded work must not leave: its pending files and, when it has committed in a submodule, the change of
        the repository that holds the submodule."""
        changed_paths = self.work_tree.changed_contents().keys() - self.contents_before.keys()
        return sorted({*(file_path for file_path in self.pending_paths() if not file_path.is_dir()),
                       *(changed_paths & set(committed_repositories))})

    def busy_paths(self) -> list[Path]:
        """The files that the conversation has changed although another session was already changing them."""
        return [file_path for file_path in self.pending_paths() if file_path in self.contents_before]

    def is_as_before(self, file_path: Path, current_content: bytes | None) -> bool:
        return file_path in self.contents_before and same_content(current_content, self.contents_before[file_path])
    # </editor-fold>

    def undo(self, patch_folder: Path) -> UndoneChanges:
        """Saves the changes of the conversation as patches, one for each repository, and then undoes them."""
        left_contents = self.left_contents()
        current_contents = self.work_tree.changed_contents()
        undoable_paths, kept_paths = [], []
        for file_path in self.pending_paths():
            has_same_content = same_content(current_contents.get(file_path), left_contents[file_path])
            can_come_back = is_writable_content(self.contents_before.get(file_path)) and not file_path.is_dir()
            (undoable_paths if has_same_content and can_come_back else kept_paths).append(file_path)
        clean_paths = [file_path for file_path in undoable_paths if file_path not in self.contents_before]
        patch_paths = self.save_patches(clean_paths, patch_folder)
        for repository, file_paths in self.by_repository(clean_paths):
            repository.undo_changes(file_paths)
        for file_path in undoable_paths:
            if file_path in self.contents_before:
                self.write_back(file_path)
        unknown_paths = current_contents.keys() - left_contents.keys() - self.contents_before.keys()
        return UndoneChanges(tuple(patch_paths), tuple(kept_paths), tuple(sorted(unknown_paths)))

    def save_patches(self, file_paths: Sequence[Path], patch_folder: Path) -> list[Path]:
        patch_paths = []
        for repository, own_paths in self.by_repository(file_paths):
            patch_path = patch_folder / f"changes-{slug_text(repository.project_root.name)}-{len(patch_paths) + 1}.patch"
            patch_path.write_bytes(repository.patch_of(own_paths))
            patch_paths.append(patch_path)
        return patch_paths

    def by_repository(self, file_paths: Sequence[Path]) -> list[tuple]:
        """Every repository with its files, when it has any."""
        found_groups = [(repository, [file_path for file_path in file_paths
                                      if self.work_tree.repository_of(file_path) is repository])
                        for repository in self.work_tree.repositories]
        return [(repository, own_paths) for repository, own_paths in found_groups if own_paths]

    def write_back(self, file_path: Path) -> None:
        earlier_content = self.contents_before[file_path]
        if earlier_content is None:
            file_path.unlink(missing_ok=True)
        else:
            file_path.write_bytes(earlier_content)
