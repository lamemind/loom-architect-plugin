"""Which entries stop a work, and the order of the list: a script computes it, so that two readings agree.

A draft or an open question stops a work when the row of an open work package names it, with a link to its file or its
numbered id, as `OQ7`, or `<project>·OQ7` in the roadmap of another project. An id made of words is not searched, because
the same words can be the subject of a work package. Every other entry that says what it blocks stops it.
"""

import re
from collections import defaultdict
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote

from awaiting_entries import DRAFT, KILL_SWITCH, OPEN_QUESTION, TASK_QUESTION, AwaitingEntry
from project_files import FileReader, Project
from theme_and_moment import BEFORE_LAUNCH
from work_package import ROADMAP_PATH, numbered_packages

MARKDOWN_LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
NUMBERED_ID = re.compile(r"(?<![\w·./-])(?:([\w.-]+)·)?([A-Z]+\d+)(?![\w-])")
LATEST_INSTANT = datetime.max.replace(tzinfo=timezone.utc)


class NamedObjects:
    """The open work packages of every roadmap that name an object, by the path of its file and by its numbered id."""

    def __init__(self, loom_projects: list[Project], file_reader: FileReader) -> None:
        self.project_roots = {loom_project.project_name: loom_project.root_path for loom_project in loom_projects}
        self.packages_of_file: dict[Path, list[str]] = defaultdict(list)
        self.packages_of_id: dict[tuple[str, str], list[str]] = defaultdict(list)
        for loom_project in loom_projects:
            roadmap_text = file_reader.read(loom_project.root_path / ROADMAP_PATH) or ""
            for package_number, package_cells in numbered_packages(roadmap_text):
                package_name = f"{loom_project.project_name}/{package_number}"
                self.add_package(loom_project, package_name, "\n".join(package_cells.values()))

    def add_package(self, roadmap_project: Project, package_name: str, row_text: str) -> None:
        roadmap_folder = (roadmap_project.root_path / ROADMAP_PATH).parent
        for link_target in MARKDOWN_LINK.findall(row_text):
            self.packages_of_file[(roadmap_folder / unquote(link_target.partition("#")[0])).resolve()].append(package_name)
        # the text of a link can hold the id without its project: the target already names the object
        for project_name, numbered_id in NUMBERED_ID.findall(MARKDOWN_LINK.sub(" ", row_text)):
            self.packages_of_id[project_name or roadmap_project.project_name, numbered_id].append(package_name)

    def packages_naming(self, entry: AwaitingEntry) -> list[str]:
        file_path = (self.project_roots[entry.project] / entry.path).resolve()
        naming_packages = [*self.packages_of_file.get(file_path, []),
                           *self.packages_of_id.get((entry.project, entry.object_id), [])]
        return list(dict.fromkeys(naming_packages))


def with_stopped_work(entry: AwaitingEntry, named_objects: NamedObjects) -> AwaitingEntry:
    if entry.kind in (DRAFT, OPEN_QUESTION):
        entry = replace(entry, blocks=", ".join(named_objects.packages_naming(entry)) or None)
    # a question of a task and the kill switch stop a work by themselves, also when the file does not say which one. The
    # outcome of a preparation has the same kind and no id of a question: the work has not begun, and nothing stops
    is_asked_question = entry.kind == TASK_QUESTION and entry.question_id is not None
    return replace(entry, stops_work=is_asked_question or entry.kind == KILL_SWITCH or entry.blocks is not None)


def group_rank(entry: AwaitingEntry) -> int:
    if entry.stops_work:
        return 0
    moment_name = (entry.moment or "").partition(" ")[0]
    return {"now": 1, BEFORE_LAUNCH: 2}.get(moment_name, 3)


def order_key(entry: AwaitingEntry) -> tuple:
    """The group, then the longest wait; an entry without a date is the last of its group. The names decide a tie,
    and the length of its id puts D2 before D10."""
    waiting_instant = datetime.fromisoformat(entry.waiting_since) if entry.waiting_since else LATEST_INSTANT
    question_id = entry.question_id or ""
    entry_names = (entry.project or "", entry.path, entry.object_id, len(question_id), question_id, entry.chat or "")
    return group_rank(entry), waiting_instant, entry_names


def ordered_entries(
        found_entries: list[AwaitingEntry], loom_projects: list[Project], file_reader: FileReader) -> list[AwaitingEntry]:
    named_objects = NamedObjects(loom_projects, file_reader)
    return sorted((with_stopped_work(entry, named_objects) for entry in found_entries), key=order_key)
