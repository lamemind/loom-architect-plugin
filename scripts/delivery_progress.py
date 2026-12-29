"""What a job on a small Request has reached, in the folder of its execution: the next job begins from what is missing.

The file is written when the job starts and after every step, so a job that is stopped leaves it too. It takes in what
the previous job had reached, and the last execution therefore says everything. Whoever enqueues the next job reads it.
"""

import json
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

from delivery_conversation import DeliveryReport, TestRun, read_delivery_report
from job_queue import read_json_object

PROGRESS_FILE = "delivery.json"
STARTED_OUTCOME = "started"


@dataclass(frozen=True)
class FailedJob:
    run_id: str
    reason: str


@dataclass
class DeliveryProgress:
    """- `outcome` is the first word of the last line of the job, `started` while it works, or `interrupted`
    - `base_commits` are the last commits from before the first job, by the folder of their repository
    - `delivery` holds only the steps that git confirms, and the reason of the one that failed
    - `approval_number` says which approval of the Request the job works on: a later one begins from the first job
    - `change_request` is the path of the blocking one: with it no other job starts by itself
    """
    request: str
    attempt: int
    approval_number: int = 0
    outcome: str = STARTED_OUTCOME
    reason: str = ""
    session: str = ""
    change_request: str = ""
    base_commits: dict[str, str] = field(default_factory=dict)
    patches: list[str] = field(default_factory=list)
    test_runs: list[TestRun] = field(default_factory=list)
    delegated_choices: list[str] = field(default_factory=list)
    delivery: DeliveryReport | None = None
    failed_jobs: list[FailedJob] = field(default_factory=list)

    def save(self, run_folder: Path) -> None:
        partial_path = run_folder / f".{PROGRESS_FILE}.tmp"
        partial_path.write_text(json.dumps(asdict(self), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        partial_path.rename(run_folder / PROGRESS_FILE)

    def following(self, attempt: int) -> "DeliveryProgress":
        """The one of the next job, which has not reached anything else yet."""
        return replace(self, attempt=attempt, outcome=STARTED_OUTCOME, reason="", session="", change_request="")


def read_progress(run_folder: Path) -> DeliveryProgress | None:
    """None when the job has not left the file, or when its form is another one."""
    fields = read_json_object(run_folder / PROGRESS_FILE)
    try:
        return DeliveryProgress(**{
            **fields,
            "test_runs": [TestRun(**test_fields) for test_fields in fields["test_runs"]],
            "delivery": read_delivery_report(fields["delivery"]) if fields["delivery"] else None,
            "failed_jobs": [FailedJob(**job_fields) for job_fields in fields["failed_jobs"]],
        })
    except (KeyError, TypeError):
        return None
