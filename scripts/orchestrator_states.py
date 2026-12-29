"""The orchestrators with open work in a project: a small Request waits for them.

An orchestrator keeps its state in a file `T<n>.md`, whose name is the task of its perimeter: whoever runs the command
gives the folder, from the root of a project. The first line names the state and the conversation, for example
`Stato: attiva · <id>`, and the line `- membri:` names the tasks of the perimeter.

Three facts together make an orchestrator open: its state is not `ferma`, its conversation has a living process, and its
perimeter is not concluded in the list of the tasks. The state alone is not enough, because nobody rewrites it when a
process dies, or when the work ends and the chat stays open.
"""

import re
from pathlib import Path

from living_chats import living_chats
from project_files import Project, read_text
from work_package import table_rows

# With `passata a` the first id is the one of the successor, which holds the perimeter from then on.
OPEN_STATE = re.compile(r"Stato: (?:attiva|in passaggio|passata a)\b.*?([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})")
MEMBERS_LINE = re.compile(r"^- membri:(.*)$", re.MULTILINE)
TASK_NAME = re.compile(r"T\d+")
TASK_ID_COLUMN = "ID"
PROGRESS_COLUMN = "Prog"
CONCLUDED_MARK = "✔"


def open_orchestrator(feature_project: str, projects: dict[str, str], states_folder: Path) -> str:
    """The perimeter of an open orchestrator, as `<project>·T<n>`; empty when no one works on the project: its state is in
    the project, or in another one and names a task of the project among its members."""
    chat_ids = living_chats().keys()
    for project_id, project_root in projects.items():
        loom_project = Project(project_id, Path(project_root))
        for state_path in sorted((loom_project.root_path / states_folder).glob("T*.md")):
            if not TASK_NAME.fullmatch(state_path.stem):
                continue
            state_text = read_text(state_path)
            state_match = OPEN_STATE.match(state_text)
            if not state_match or state_match[1] not in chat_ids or is_concluded(loom_project, state_path.stem):
                continue
            if project_id == feature_project or names_task_of(feature_project, state_text):
                return f"{project_id}·{state_path.stem}"
    return ""


def is_concluded(loom_project: Project, task_id: str) -> bool:
    """Whether the task is concluded. The list loses a task only after its conclusion, so a missing one counts as such."""
    task_progress = {row.cells.get(TASK_ID_COLUMN): row.cells.get(PROGRESS_COLUMN, "")
                     for row in table_rows(read_text(loom_project.list_path))}
    if not any(TASK_NAME.fullmatch(listed_id or "") for listed_id in task_progress):
        return False  # a list that cannot be read says nothing
    return task_progress.get(task_id, CONCLUDED_MARK).startswith(CONCLUDED_MARK)


def names_task_of(project_id: str, state_text: str) -> bool:
    members_match = MEMBERS_LINE.search(state_text)
    return bool(members_match and re.search(rf"(?<![\w.-]){re.escape(project_id)}·T\d", members_match[1]))
