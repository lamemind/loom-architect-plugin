"""The projects of the registry and the text of their files, for the commands that read every project."""

import json
import os
import re
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from shared_project import CLAUDE_FOLDER, REGISTRY_NAME


@dataclass
class Project:
    project_name: str
    root_path: Path

    @cached_property
    def list_path(self) -> Path:
        current_path = self.root_path / "tasks/0-tasks.md"
        return current_path if current_path.exists() else self.root_path / "docs/tasks.md"

    @property
    def tasks_folder(self) -> Path:
        return self.root_path / ("tasks" if self.list_path.name == "0-tasks.md" else "docs/tasks")

    def architecture_files(self, folder_glob: str) -> list[Path]:
        return sorted((self.root_path / "architecture").glob(folder_glob))


class FileReader:
    """Reads the files, and remembers those that cannot be read: a missing entry must not look like an answered one."""

    def __init__(self) -> None:
        self.unreadable_reasons: dict[str, str] = {}

    def report(self, unreadable_path: Path | str, reason: object) -> None:
        self.unreadable_reasons[str(unreadable_path)] = str(reason)

    def read(self, file_path: Path) -> str | None:
        """The text of a file; None when it does not exist, or when it cannot be read."""
        try:
            return file_path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return None
        except (OSError, ValueError) as error:
            self.report(file_path, error)
            return None

    def markdown_files(self, folder_path: Path) -> list[Path]:
        """The markdown files of a folder and of those inside it. A folder that does not exist has none."""
        if not folder_path.exists():
            return []
        found_paths = [
            Path(parent_path, file_name)
            for parent_path, _, file_names in os.walk(folder_path, onerror=self.report_folder)
            for file_name in file_names if file_name.endswith(".md")
        ]
        return sorted(found_paths)

    def names_in(self, folder_path: Path) -> list[str]:
        """The names of what a folder holds; none when it does not exist, or when it cannot be read."""
        try:
            return os.listdir(folder_path)
        except (FileNotFoundError, NotADirectoryError):
            return []
        except OSError as error:
            self.report_folder(error)
            return []

    def report_folder(self, error: OSError) -> None:
        self.report(error.filename, error)

    def unreadable_files(self) -> list[dict[str, str]]:
        """What a command prints next to its list, which can be incomplete."""
        return [{"path": file_path, "reason": reason} for file_path, reason in sorted(self.unreadable_reasons.items())]


def find_registry(given_path: str | None) -> Path:
    if given_path:
        return Path(given_path)
    found_paths = sorted(CLAUDE_FOLDER.glob(f"*/{REGISTRY_NAME}"))
    if len(found_paths) != 1:
        raise SystemExit(f"{len(found_paths)} registries named {REGISTRY_NAME} under {CLAUDE_FOLDER}: use --projects")
    return found_paths[0]


def load_projects(registry_path: Path) -> list[Project]:
    """The projects in the order of the registry."""
    try:
        registered_projects = json.loads(registry_path.read_text(encoding="utf-8"))["projects"]
        return [Project(project_name, Path(root_path)) for project_name, root_path in registered_projects.items()]
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        raise SystemExit(f"the registry {registry_path} is not readable: {error!r}") from None


def read_text(file_path: Path) -> str:
    try:
        return file_path.read_text(encoding="utf-8")
    except (FileNotFoundError, NotADirectoryError):
        return ""


def section_lines(file_text: str, section_title: str) -> list[str]:
    section_match = re.search(rf"^## {re.escape(section_title)}\s*\n(.*?)(?=^## |\Z)", file_text, re.M | re.S)
    return section_match.group(1).splitlines() if section_match else []


def front_matter(file_text: str) -> dict[str, str]:
    header_match = re.match(r"---\n(.*?)\n---", file_text, re.S)
    header_lines = header_match.group(1).splitlines() if header_match else []
    header_pairs = (header_line.partition(":") for header_line in header_lines)
    return {field_name.strip(): field_value.strip() for field_name, _, field_value in header_pairs}


def first_heading(file_text: str) -> str:
    heading_match = re.search(r"^# (.+)$", file_text, re.M)
    return heading_match.group(1) if heading_match else "(no title)"
