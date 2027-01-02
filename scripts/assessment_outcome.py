"""What an Assessment leaves in the folder of its execution, for the job that follows it and for whoever reads its proofs.

The shuttle knows whether the job ended, and this file what the job has reached. A report that could not be written in the
projects stays here, and the next job writes it without another conversation.
"""

import json
from dataclasses import asdict, dataclass, field, replace
from datetime import date
from pathlib import Path

from assessment_report import AssessmentReport, read_report
from conversation import ConversationError
from job_queue import read_json_object

OUTCOME_FILE = "assessment.json"
RUNNING_OUTCOME = "running"
SKIPPED_OUTCOME = "skipped"
CHANGED_OUTCOME = "changed"
UNWRITTEN_OUTCOME = "unwritten"
INTERRUPTED_OUTCOME = "interrupted"


@dataclass
class AssessmentOutcome:
    """`outcome` is one of the words above, or the one of the fact that the job has written in the cell Assessment."""
    work_package: str
    outcome: str = RUNNING_OUTCOME
    reason: str = ""
    session: str = ""
    assessment_day: str = field(default_factory=lambda: date.today().isoformat())
    tasks: tuple[str, ...] = ()
    requirements_digest: str = ""
    is_quoting: bool = False
    report: AssessmentReport | None = None

    def save(self, run_folder: Path) -> None:
        saved_fields = {**asdict(self), "report": self.report.as_json() if self.report else None}
        (run_folder / OUTCOME_FILE).write_text(json.dumps(saved_fields, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    def concerns(self, tasks: tuple[str, ...], requirements_digest: str) -> bool:
        return set(self.tasks) == set(tasks) and self.requirements_digest == requirements_digest


def read_outcome(run_folder: Path) -> AssessmentOutcome | None:
    """None when the job has written none."""
    saved_fields = read_json_object(run_folder / OUTCOME_FILE)
    try:
        saved_report = saved_fields.pop("report", None)
        outcome = AssessmentOutcome(**{**saved_fields, "tasks": tuple(saved_fields.get("tasks", ()))})
        return replace(outcome, report=read_report(saved_report) if saved_report else None)
    except (TypeError, ConversationError):
        return None
