"""What a correction has reached, in the folder of its execution: the next job begins from what is missing.

The file is written when the job starts and after every step, so a job that is stopped leaves it too. It takes in what the
previous job had reached, and the last execution therefore says everything.
"""

import json
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

from job_queue import read_json_object

PROGRESS_FILE = "correction.json"
STARTED_OUTCOME = "started"
SKIPPED_OUTCOME = "skipped"
WAITING_OUTCOME = "waiting"
FAILED_OUTCOME = "failed"
INTERRUPTED_OUTCOME = "interrupted"
# The correction has stopped, and a busy roadmap has not received the fact yet.
UNWRITTEN_OUTCOME = "unwritten"
CORRECTED_OUTCOME = "corrected"


@dataclass
class CorrectionProgress:
    """- `outcome` is one of the words above, or `stopped correction` when the job has written it in the cell Assessment
    - `base_commits` are the last commits from before the first job, by the folder of their repository
    - `patches` hold the changes that a job had not committed, and that the command has undone
    - `stop_text` is the text of the fact that stops the correction, also when it is not in the roadmap yet"""
    work_package: str
    outcome: str = STARTED_OUTCOME
    reason: str = ""
    session: str = ""
    task: str = ""
    version: str = ""
    stop_text: str = ""
    base_commits: dict[str, str] = field(default_factory=dict)
    patches: list[str] = field(default_factory=list)

    def save(self, run_folder: Path) -> None:
        partial_path = run_folder / f".{PROGRESS_FILE}.tmp"
        partial_path.write_text(json.dumps(asdict(self), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        partial_path.rename(run_folder / PROGRESS_FILE)

    def following(self) -> "CorrectionProgress":
        """The one of the next job, which has not reached anything else yet."""
        return replace(self, outcome=STARTED_OUTCOME, reason="", session="", task="", version="", stop_text="")


def read_progress(run_folder: Path) -> CorrectionProgress | None:
    """None when the job has not left the file, or when its form is another one."""
    try:
        return CorrectionProgress(**read_json_object(run_folder / PROGRESS_FILE))
    except TypeError:
        return None
