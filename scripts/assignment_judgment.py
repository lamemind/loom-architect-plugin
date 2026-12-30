"""The judgment of a Request that has just received its Vision.

The triage enqueues it as anybody would, with the command of judge-request.py in a process of its own: the checks are the
same, and no error of theirs reaches an assignment that is already committed.
"""

import subprocess
from pathlib import Path

from delivery_job import DeliveryOptions

JUDGMENT_SCRIPT = Path(__file__).resolve().parent / "judge-request.py"


def enqueue_judgment(project_id: str, request_address: str, shared_folder: Path, shuttle_home: Path,
                     delivery_options: DeliveryOptions) -> str:
    """Returns what happened, for the output of the triage: the name of the job, or why there is none."""
    missing_options = [option_name for option_name, option_value in (
        ("--project-settings", delivery_options.settings_path), ("--orchestrator-states", delivery_options.states_path),
    ) if not option_value]
    if missing_options:
        return f"judgment not enqueued: the triage did not receive {' and '.join(missing_options)}"
    try:
        completed = subprocess.run(
            [str(JUDGMENT_SCRIPT), "enqueue", "--project", project_id, "--shared", str(shared_folder),
             "--shuttle-home", str(shuttle_home), *delivery_options.command_arguments(), request_address],
            capture_output=True, encoding="utf-8", errors="replace")
    except OSError as error:
        return f"judgment not enqueued: {error}"
    if completed.returncode != 0:
        return f"judgment not enqueued: {completed.stderr.strip()}"
    return completed.stdout.strip()
