"""The job of the shuttle that realizes a small Request, as whoever approves the Request enqueues it."""

from dataclasses import dataclass
from pathlib import Path

from job_queue import HeldJob, slug_text, utc_stamp

DELIVERY_SCRIPT = Path(__file__).resolve().parent / "deliver-request.py"
DELIVERY_LANE = "default"
DELIVERY_TIMEOUT_SECONDS = 7200
ATTEMPT_OPTION = "--attempt"
PREVIOUS_RUN_OPTION = "--previous-run"
REPORT_OPTION = "--report-failure"


@dataclass(frozen=True)
class DeliveryOptions:
    """What every job receives. The settings and the states are paths from the root of a project."""
    registry_path: Path
    settings_path: str
    states_path: str
    user_file: Path | None = None

    def command_arguments(self) -> list[str]:
        return [*self.registry_arguments(), "--project-settings", self.settings_path, "--orchestrator-states", self.states_path]

    def registry_arguments(self) -> list[str]:
        """Those of a job that changes nothing in a project."""
        return ["--projects", str(self.registry_path), *(["--user-file", str(self.user_file)] if self.user_file else [])]


def missing_delivery_reason() -> str:
    """Why no Request can be approved: an approval would leave a work that nothing executes. Empty when one can."""
    return "" if DELIVERY_SCRIPT.is_file() else f"this version has no {DELIVERY_SCRIPT.name}, which realizes a small Request"


def delivery_job(feature_root: Path, request_address: str, delivery_options: DeliveryOptions, attempt: int = 1,
                 previous_run: str = "", is_report: bool = False) -> dict:
    """`request_address` is `<project>·RQ<n>`: the work happens in the project of the requirement, which can be another."""
    return {
        "kind": "command",
        "lane": DELIVERY_LANE,
        "cwd": str(feature_root),
        "timeout_seconds": DELIVERY_TIMEOUT_SECONDS,
        "command": [
            str(DELIVERY_SCRIPT), "run", *delivery_options.command_arguments(), ATTEMPT_OPTION, str(attempt),
            *([PREVIOUS_RUN_OPTION, previous_run] if previous_run else []), *([REPORT_OPTION] if is_report else []),
            request_address,
        ],
        "label": f"lavoro · {request_address}",
    }


def hold_delivery(shuttle_home: Path, feature_root: Path, request_address: str, delivery_options: DeliveryOptions,
                  attempt: int = 1, previous_run: str = "", is_report: bool = False) -> HeldJob:
    job_name = f"{utc_stamp()}-deliver-{slug_text(request_address)}"
    return HeldJob(shuttle_home / "queue", job_name, delivery_job(
        feature_root, request_address, delivery_options, attempt, previous_run, is_report))
