"""The points that the work on a Request leaves in the Visions of its project: new ones in its own Vision, and its name
next to the ones that already ask the same question."""

from collections.abc import Sequence
from pathlib import Path

from project_files import FileReader, Project
from repository_file import FileChange, RepositoryFile
from vision_point_rows import PointRow, with_needing_request, with_new_points
from vision_points import OpenPoint, open_points
from work_request import WorkRequest


class VisionPointChanges:
    """`needed_points` are open points of the project that the Request needs. A proposed row whose question is already
    there becomes one of them."""

    def __init__(self, project_id: str, work_request: WorkRequest, needed_points: Sequence[OpenPoint],
                 proposed_rows: Sequence[PointRow]):
        self.project_root: Path = work_request.project_root
        self.request_id = work_request.request_id
        self.own_vision = work_request.vision_path
        self.needed_points = list(needed_points)
        self.new_rows = []
        project_points = open_points(Project(project_id, self.project_root), FileReader())
        for proposed_row in proposed_rows:
            same_point = next((point for point in project_points if point.asks(proposed_row.question)), None)
            if same_point:
                self.needed_points.append(same_point)
            else:
                self.new_rows.append(proposed_row)

    def vision_files(self) -> list[RepositoryFile]:
        """The files that can change, read now."""
        vision_paths = dict.fromkeys([self.own_vision, *(needed_point.path for needed_point in self.needed_points)])
        return [RepositoryFile(self.project_root, vision_path) for vision_path in vision_paths]

    def file_changes(self) -> list[FileChange]:
        found_changes = []
        for vision_file in self.vision_files():
            is_own_vision = vision_file.relative_path == self.own_vision
            new_text = with_new_points(vision_file.original_text, self.new_rows if is_own_vision else [])
            for needed_point in self.needed_points:
                if needed_point.path == vision_file.relative_path:
                    new_text = with_needing_request(new_text, needed_point, self.request_id)
            found_changes.append(FileChange(vision_file, new_text))
        return [vision_change for vision_change in found_changes if not vision_change.is_empty]


def object_cell(changed_object: str) -> str:
    return f"`{' '.join(changed_object.split()).replace('`', '')}`"
