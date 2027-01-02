"""The processes of a job of the shuttle, also those that left its process group.

The shuttle gives every job its id in the environment, and ends the process group of the job. A preflight runs in a group
of its own, and inherits the environment: the id finds it, also in the moment between its start and the first trace that
its launcher writes. The search needs /proc, as the shuttle does.
"""

import os
import signal
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from pathlib import Path

JOB_ID_VARIABLE = "LOOM_SHUTTLE_JOB_ID"
STOPPED_EXIT_CODE = 128 + signal.SIGTERM
GRACE_SECONDS = 5  # the shuttle kills the job 10 seconds after its signal
KILL_SECONDS = 2
POLL_SECONDS = 0.1


def exit_on_stop_signal() -> None:
    """SIGTERM becomes an exception, so that whoever started a process can end it."""
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(STOPPED_EXIT_CODE))


@contextmanager
def time_limit(limit_seconds: int, error_type: type[Exception]) -> Iterator[None]:
    """The job ends its own work before the shuttle does it, so that the failure counts and leaves nothing behind."""
    def stop_work(*_: object) -> None:
        raise error_type(f"the work did not end in {limit_seconds // 60} minutes")

    signal.signal(signal.SIGALRM, stop_work)
    signal.alarm(limit_seconds)
    try:
        yield
    finally:
        signal.alarm(0)


def job_processes(job_id: str) -> list[int]:
    """The living processes of the job, without this one."""
    environment_entry = os.fsencode(f"{JOB_ID_VARIABLE}={job_id}")
    found_processes = []
    for environment_path in Path("/proc").glob("[0-9]*/environ"):
        with suppress(OSError):  # the process has ended, or belongs to another user
            if environment_entry in environment_path.read_bytes().split(b"\0"):
                found_processes.append(int(environment_path.parent.name))
    return [process_id for process_id in found_processes if process_id != os.getpid()]


def end_job_processes(job_id: str) -> None:
    """Ends every process of the job, and those that they start meanwhile. A signal does not interrupt the search."""
    previous_handler = signal.signal(signal.SIGTERM, signal.SIG_IGN)
    time_limit = time.monotonic() + GRACE_SECONDS
    signalled_processes: set[int] = set()
    while time.monotonic() < time_limit + KILL_SECONDS and (living_processes := job_processes(job_id)):
        is_late = time.monotonic() >= time_limit
        for process_id in living_processes:
            if is_late or process_id not in signalled_processes:
                with suppress(ProcessLookupError):
                    os.kill(process_id, signal.SIGKILL if is_late else signal.SIGTERM)
                signalled_processes.add(process_id)
        time.sleep(POLL_SECONDS)
    signal.signal(signal.SIGTERM, previous_handler)
