"""The preparations in the shuttle: which jobs are one, and what an earlier job of a work package left in its folder.

The job writes `preparation.json` in the folder of its run, with the id of its chat. A preparation made by an earlier
version has no such file.
"""

import json
from dataclasses import dataclass
from itertools import takewhile
from operator import itemgetter
from pathlib import Path

from job_queue import read_json_object, slug_text, unfinished_jobs
from living_chats import living_chats
from preparation_inputs import PreparationInputs
from preparation_outcome import PREPARED
from work_package import InvalidWorkPackage

PREPARATION_SCRIPT = Path(__file__).resolve().parent / "prepare.py"
JOB_KIND = "preparation"
RUN_RECORD = "preparation.json"
CHAT_FIELD = "chat"
PACKAGE_FIELD = "workPackage"
PLAN_OPTION = "--plan-check"
RUNNING_STATUS = "running"
WORKED_STATUSES = (RUNNING_STATUS, "done")
OUTPUT_FILE = "stdout.log"


@dataclass(frozen=True)
class PreparationRun:
    """A preparation that started, from the folder of its run."""
    run_folder: Path
    chat_id: str

    @property
    def job(self) -> dict:
        return read_json_object(self.run_folder / "job.json")

    @property
    def run_state(self) -> dict:
        return read_json_object(self.run_folder / "run.json")

    @property
    def project_root(self) -> str:
        return str(self.job.get("cwd"))

    @property
    def plan_program(self) -> str:
        """The program that the job received; empty without it, and then the check of the plan says that it cannot run."""
        command = list(map(str, self.job.get("command") or []))
        return command[command.index(PLAN_OPTION) + 1] if PLAN_OPTION in command[:-1] else ""

    @property
    def is_interrupted(self) -> bool:
        return self.run_state.get("status") not in WORKED_STATUSES

    @property
    def end_time(self) -> str:
        return str(self.run_state.get("ended_at") or "")

    def ended_prepared(self, package_name: str) -> bool:
        """What the last line of the job says: a question that the human answered later does not change it."""
        try:
            output_lines = (self.run_folder / OUTPUT_FILE).read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return False
        return bool(output_lines) and output_lines[-1].startswith(f"{PREPARED}  {package_name}  ")


def recorded_runs(runs_folder: Path) -> dict[str, list[PreparationRun]]:
    """The preparations that wrote their record, by work package and from the first: the names of the folders begin with
    the time of the job."""
    found_runs: dict[str, list[PreparationRun]] = {}
    for record_path in sorted(runs_folder.glob(f"*/{RUN_RECORD}")):
        run_record = read_json_object(record_path)
        if isinstance(run_record.get(CHAT_FIELD), str) and isinstance(run_record.get(PACKAGE_FIELD), str):
            found_runs.setdefault(run_record[PACKAGE_FIELD], []).append(
                PreparationRun(record_path.parent, run_record[CHAT_FIELD]))
    return found_runs


def packages_prepared_in_a_row(runs_folder: Path) -> list[str]:
    """The work packages of the last preparations that ended, back to the first one with another outcome."""
    ended_runs = [(package_run.run_folder.name, package_name, package_run)
                  for package_name, package_runs in recorded_runs(runs_folder).items() for package_run in package_runs
                  if package_run.run_state.get("status") != RUNNING_STATUS]
    latest_runs = sorted(ended_runs, key=itemgetter(0), reverse=True)
    prepared_runs = takewhile(lambda ended_run: ended_run[2].ended_prepared(ended_run[1]), latest_runs)
    return list(dict.fromkeys(package_name for _, package_name, _ in prepared_runs))[::-1]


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
