"""The conclusion of a task without a conversation, which a program of the plugin of the tasks makes (installed_program.py).

The program runs as `<program> <task> --project-root <root> --reason-file <file>`. It prints `OUTCOME=`, `COMMIT=` when it
has committed, and lines with what stays open, for the human. Its exit code is 0 for a concluded task, also one that was
already concluded, 2 when something stops it and no file has changed, 3 when its commit is not pushed, and any other for a
fault.
"""

import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from installed_program import InstalledProgram
from record_tasks import TaskReference

CONCLUSION_TIMEOUT_SECONDS = 300
STOPPED_CODE = 2
UNPUSHED_CODE = 3


class ConclusionFailed(Exception):
    """The task is not concluded. `has_changed_files` is False when the program declares that it changed none."""

    def __init__(self, reason: str, has_changed_files: bool):
        super().__init__(reason)
        self.has_changed_files = has_changed_files


@dataclass(frozen=True)
class TaskConclusion:
    reference: TaskReference
    output_lines: tuple[str, ...]
    is_pushed: bool

    @property
    def commit(self) -> str:
        return next((line.removeprefix("COMMIT=") for line in self.output_lines if line.startswith("COMMIT=")), "")

    def as_json(self) -> dict:
        return {"task": str(self.reference), "lines": list(self.output_lines)}


def conclude_task(program: InstalledProgram, reference: TaskReference, project_root: Path, reason_text: str) -> TaskConclusion:
    with tempfile.TemporaryDirectory() as reason_folder:
        reason_path = Path(reason_folder, "reason.txt")
        reason_path.write_text(reason_text, encoding="utf-8")
        try:
            completed = subprocess.run(
                [str(program.program_path()), reference.task_id, "--project-root", str(project_root),
                 "--reason-file", str(reason_path)],
                cwd=project_root, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace",
                timeout=CONCLUSION_TIMEOUT_SECONDS)
        except (OSError, subprocess.TimeoutExpired) as error:
            raise ConclusionFailed(f"{reference} non è conclusa: {error}", has_changed_files=True) from None
    output_lines = tuple(completed.stdout.splitlines())
    if completed.returncode in (0, UNPUSHED_CODE):
        return TaskConclusion(reference, output_lines, completed.returncode == 0)
    causes = [line.removeprefix("REASON|") for line in output_lines if line.startswith("REASON|")]
    reason = "; ".join(causes) or completed.stderr.strip() or f"exit code {completed.returncode}"
    raise ConclusionFailed(f"{reference} non è conclusa: {reason}", completed.returncode != STOPPED_CODE)
