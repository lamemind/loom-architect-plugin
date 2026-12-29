"""The job of the shuttle that realizes a small Request, as whoever approves the Request enqueues it."""

from pathlib import Path

from job_queue import HeldJob, slug_text, utc_stamp

DELIVERY_SCRIPT = Path(__file__).resolve().parent / "deliver-request.py"
DELIVERY_LANE = "default"
DELIVERY_TIMEOUT_SECONDS = 7200


def missing_delivery_reason() -> str:
    """Why no Request can be approved: an approval would leave a work that nothing executes. Empty when one can."""
    return "" if DELIVERY_SCRIPT.is_file() else f"this version has no {DELIVERY_SCRIPT.name}, which realizes a small Request"


def delivery_job(feature_root: Path, request_address: str, registry_path: Path) -> dict:
    """`request_address` is `<project>·RQ<n>`: the work happens in the project of the requirement, which can be another."""
    return {
        "kind": "command",
        "lane": DELIVERY_LANE,
        "cwd": str(feature_root),
        "timeout_seconds": DELIVERY_TIMEOUT_SECONDS,
        "command": [str(DELIVERY_SCRIPT), "run", "--projects", str(registry_path), request_address],
        "label": f"lavoro · {request_address}",
    }


def hold_delivery(shuttle_home: Path, feature_root: Path, request_address: str, registry_path: Path) -> HeldJob:
    job_name = f"{utc_stamp()}-deliver-{slug_text(request_address)}"
    return HeldJob(shuttle_home / "queue", job_name, delivery_job(feature_root, request_address, registry_path))
