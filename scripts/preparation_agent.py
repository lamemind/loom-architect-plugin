"""The conversation of the preparation: one agent does the whole work, with the delegation and the steps of its contract.

`preparation/preparation-contract.md` is the first part of its first message. The second one, «Il lavoro», holds what
changes from a work to another: the record, the requirements, the delegated points, the approved page, the note and the
commands.
"""

import os
import re
from collections.abc import Iterable
from pathlib import Path

from activity_models import ModelSetting
from conversation import Conversation, projects_description, read_rule
from preparation_inputs import ApprovedPart
from work_package import WorkPackage

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
CONTRACT_PATH = PLUGIN_ROOT / "preparation" / "preparation-contract.md"
CONTRACT_PLACEHOLDER = re.compile(r"\{\{(.+?)\}\}")
PERMISSION_MODE = "auto"
NO_POINTS = "Nessuno."
NO_PAGE = "Nessuna: il lavoro non ha una parte approvata, e non ha punti delegati."
NO_NOTE = "Nessuna."


# <editor-fold desc="The first message">
def contract_text(work_package: WorkPackage) -> str:
    """The contract with the values of this work: a placeholder without a value is an error of the contract."""
    placeholder_values = {
        "il numero del record": work_package.package_number,
        "il path della roadmap": os.path.relpath(work_package.roadmap_path, work_package.project_root),
    }
    return CONTRACT_PLACEHOLDER.sub(lambda found: placeholder_values[found[1]], CONTRACT_PATH.read_text(encoding="utf-8"))


def requirement_lines(work_package: WorkPackage) -> str:
    return "\n".join(
        f"  - {', '.join(map(work_package.requirement_name, requirements))}: "
        f"`{os.path.relpath(file_path, work_package.project_root)}`"
        for file_path, requirements in work_package.requirements_by_file().items())


def page_text(architecture_part: ApprovedPart | None) -> str:
    if architecture_part is None:
        return NO_PAGE
    file_lines = "\n".join(f"  - `{file_name}`" for file_name in architecture_part.file_names)
    return (f"L'umano ha approvato una parte di `{architecture_part.vision_address}`, nel commit "
            f"`{architecture_part.approval_commit}` di `{architecture_part.project_root}`. Un file si legge con "
            f"`git -C {architecture_part.project_root} show {architecture_part.approval_commit}:./<path>`. Fra le cartelle "
            f"`v<n>/` la versione approvata è quella con il numero più alto. I file:\n\n{file_lines}")


def work_text(work_package: WorkPackage, architecture_part: ApprovedPart | None, note_text: str, task_plugin: Path,
              cells_command: str) -> str:
    delegated_points = architecture_part.delegated_points if architecture_part else ()
    points_text = "\n".join(f"- {delegated_point}" for delegated_point in delegated_points) or NO_POINTS
    projects_text = projects_description(
        {project_id: str(project_root) for project_id, project_root in work_package.registered_roots.items()})
    return f"""\
# Il lavoro

- work package: {work_package.package_number} della roadmap di `{work_package.roadmap_project}`, in `{work_package.roadmap_path}`
- progetto in cui lavori: `{work_package.project_id}`, nella cartella corrente
- requirement:
{requirement_lines(work_package)}
- cartella del plugin delle task: `{task_plugin}`
- comando delle celle Task, con un argomento per ogni task. Senza un'epica ometti `--epic`:

      {cells_command}

{projects_text}
## Il record della roadmap

{work_package.row_text}

## I punti delegati

{points_text}

## La pagina approvata

{page_text(architecture_part)}

## Le attenzioni di chi ha approvato la parte

{note_text or NO_NOTE}
"""
# </editor-fold>


class PreparationAgent(Conversation):
    """It works with the permission mode of the project, and what would ask a permission is denied, because nobody is there
    to give it. No rule denies the roadmap: the agent reads such a rule as a ban on the command that writes the Task cells
    too, and the last line of the job already names every other change of that file."""

    def __init__(self, work_package: WorkPackage, setting: ModelSetting, other_readable_roots: Iterable[Path]):
        readable_roots = [*work_package.registered_roots.values(), PLUGIN_ROOT, *other_readable_roots]
        super().__init__(work_package.project_root, f"preparazione · {work_package.package_name}", setting, [
            "--permission-mode", PERMISSION_MODE, "--permission-prompts", "none",
            "--allowedTools", *(read_rule(readable_root / "**") for readable_root in readable_roots),
            "--disallowedTools", "AskUserQuestion", "Agent",
        ])
