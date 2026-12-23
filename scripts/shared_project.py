"""Finds the project with the objects that concern several projects: the one whose index declares the Strategic level.

The registry of the projects is found by its name in the folder of Claude Code. On a PC without the registry, or when no
project or more than one declares the level, there is no shared project.
"""

import json
import os
import re
from pathlib import Path
from typing import NamedTuple

CLAUDE_FOLDER = Path(os.environ.get("CLAUDE_CONFIG_DIR", Path.home() / ".claude"))
REGISTRY_NAME = "loom-projects.json"
STRATEGIC_LEVEL = re.compile(r"^\*\*Livello: Strategic Architecture\.\*\*", re.M)


class SharedProject(NamedTuple):
    project_name: str
    architecture_folder: Path


def registered_projects() -> dict[str, str]:
    registry_paths = list(CLAUDE_FOLDER.glob(f"*/{REGISTRY_NAME}"))
    if len(registry_paths) != 1:
        return {}
    try:
        return dict(json.loads(registry_paths[0].read_text(encoding="utf-8"))["projects"])
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def declares_strategic_level(architecture_folder: Path) -> bool:
    try:
        return bool(STRATEGIC_LEVEL.search((architecture_folder / "INDEX.md").read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return False


def find_shared_project() -> SharedProject | None:
    strategic_projects = [
        SharedProject(project_name, Path(project_root) / "architecture")
        for project_name, project_root in registered_projects().items()
        if declares_strategic_level(Path(project_root) / "architecture")
    ]
    return strategic_projects[0] if len(strategic_projects) == 1 else None
