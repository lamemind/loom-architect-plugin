"""The preparations in the shuttle: which jobs are one, and what an earlier job of a work package left in its folder.

The job writes `preparation.json` in the folder of its run, with the id of its chat. A preparation made by an earlier
version has no such file.
"""

import json
from pathlib import Path

from job_queue import read_json_object, slug_text, unfinished_jobs
from living_chats import living_chats
from preparation_inputs import PreparationInputs
from work_package import InvalidWorkPackage

PREPARATION_SCRIPT = Path(__file__).resolve().parent / "prepare.py"
JOB_KIND = "preparation"
RUN_RECORD = "preparation.json"
CHAT_FIELD = "chat"
PACKAGE_FIELD = "workPackage"


def is_preparation(job: dict, package_name: str) -> bool:
    command = job.get("command")
    return (isinstance(command, list) and len(command) > 2 and command[1] == "run" and command[-1] == package_name
            and Path(str(command[0])).name == PREPARATION_SCRIPT.name)


def earlier_runs(shuttle_home: Path, package_name: str) -> list[Path]:
    """The folders of the runs of this preparation, from the first: their names begin with the time of the job."""
    return [run_folder for run_folder in sorted((shuttle_home / "runs").glob(f"*-{JOB_KIND}-{slug_text(package_name)}"))
            if is_preparation(read_json_object(run_folder / "job.json"), package_name)]


def write_run_record(run_folder: Path, chat_id: str, package_name: str) -> None:
    run_record = {CHAT_FIELD: chat_id, PACKAGE_FIELD: package_name}
    (run_folder / RUN_RECORD).write_text(json.dumps(run_record, ensure_ascii=False) + "\n", encoding="utf-8")


def check_no_preparation(shuttle_home: Path, package_name: str) -> None:
    """InvalidWorkPackage when a preparation of the same work package can still write."""
    if any(is_preparation(job, package_name) for job in unfinished_jobs(shuttle_home)):
        raise InvalidWorkPackage(f"the preparation of {package_name} is already in the queue or running")
    open_chats = living_chats().keys()
    for run_folder in earlier_runs(shuttle_home, package_name):
        chat_id = read_json_object(run_folder / RUN_RECORD).get(CHAT_FIELD)
        if chat_id in open_chats:
            raise InvalidWorkPackage(f"the chat of an earlier preparation of {package_name} is open: go on in the chat "
                                     f"{chat_id}, or close it")


def inherited_inputs(shuttle_home: Path, package_name: str) -> PreparationInputs:
    """What the last job of the same work package received: whoever launches it again does not look for the commit."""
    found_runs = earlier_runs(shuttle_home, package_name)
    if not found_runs:
        return PreparationInputs()
    return PreparationInputs.from_job(list(map(str, read_json_object(found_runs[-1] / "job.json")["command"])))
