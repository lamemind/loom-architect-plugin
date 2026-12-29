#!/usr/bin/env -S python3 -IB
"""Judges whether a Request is small, i.e. whether it can be realized without the human, and writes the outcome.

Usage:
  judge-request.py enqueue --project <id> --projects <registry.json> --shared <folder> --project-settings <path>
                           --orchestrator-states <path> [--user-file <file>] [--shuttle-home <folder>] <request>
  judge-request.py run <the same options, without --shuttle-home> <request>

<request> is `RQ<n>`, or `architecture/architecture-work-requests.md#RQ<n>`. --projects is the registry, a JSON file with
the key `projects`, id -> root. --shared is the folder `architecture/` with the objects common to several projects.
--user-file holds the model and the effort that the user chose for the activities `request-judgment` and `blind-reader`.
--project-settings and --orchestrator-states are for the job that realizes an approved Request (deliver-request.py).

`enqueue` writes one job in the lane `triage` of the queue of the shuttle: --shuttle-home, or $LOOM_SHUTTLE_HOME. The
lane runs one job at a time in a repository, and the triages write the same files. It writes nothing for a Request that
is not `taken`, that is already approved, that has no Vision or one whose points cannot be read, that has a change that
nobody has committed, or whose judgment is in the queue or running. A Request that was judged can be judged again: the
new judgment replaces the block of the earlier one.

`run` is the job, and works only as a job of the shuttle, in the project of the Request:

1. the vision architect (judgment/vision-architect-contract.md) receives the Request, its Vision and the open points of
   the project. It returns the requirement with its verification, the objects that the work changes, the choices of the
   human, and the points; or a proposal to discard, unless the human has already rejected one
2. when four of the five conditions are true (request_conditions.py) and the hooks of the repositories accept the
   texts, a blind reader (judgment/blind-reader-contract.md) judges the proposed text alone. With blocking points the
   architect corrects the text once, and a new reader judges it again
3. the outcome is written once the files have no change of another session, for which it waits up to 10 minutes. With
   the five conditions true the requirement goes into the project that describes the feature, the row records
   `approve <date>, regola di ADR94`, and the job of deliver-request.py is enqueued in that project: all three, or none

The last line of the output is one of these, with what happened to the push:

  approved          the Request is small, and the line names the requirement
  not-small         the row stays `taken`: the section of the Request reports the false conditions, and its Vision the points
  discard-proposed  the row is `proposed`, with the reason, and waits for the human
  refused           a hook refused the texts, also after the corrections: nothing is written
  changed           the row or the section of the Request changed during the judgment: nothing is written
  skipped           the Request cannot be judged any more, with the reason: no conversation started

While deliver-request.py is missing both commands refuse every Request, because nothing would realize an approved one.

Exit codes of `run`: 0 the job worked, whatever the outcome · 1 a fault: a conversation, git, or a file that cannot be
read · 2 wrong usage · 143 stopped by SIGTERM. Exit codes of `enqueue`: 0 job written · 2 nothing written.
"""

import argparse
import os
import signal
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I leaves out the folder of the script

from conversation import ConversationError  # noqa: E402
from delegation import InvalidDelegation, load_projects  # noqa: E402
from delivery_job import DeliveryOptions  # noqa: E402
from job_queue import (  # noqa: E402
    WrongUsage, absolute_path, check_shuttle_home, project_path, requests_of_jobs, slug_text, unfinished_jobs, utc_stamp,
    write_job, write_spent_tokens,
)
from repository_file import InvalidRequest, RequestChanged  # noqa: E402
from request_examination import FormRefused  # noqa: E402
from request_judgment import RequestJudgment, judgment_refusal  # noqa: E402
from work_request import WorkRequest, named_request_id  # noqa: E402

JUDGMENT_LANE = "triage"
TIMEOUT_SECONDS = 3600


def named_work_request(project_root: Path, given_request: str) -> WorkRequest:
    request_id = named_request_id(given_request)
    if not request_id:
        raise WrongUsage(f"not a Request: {given_request}")
    return WorkRequest(project_root, request_id)


def project_root_of(arguments: argparse.Namespace) -> Path:
    projects = load_projects(arguments.projects)
    if arguments.project_id not in projects:
        raise WrongUsage(f"not in the registry: {arguments.project_id}")
    return Path(projects[arguments.project_id]).resolve()


def delivery_options_of(arguments: argparse.Namespace) -> DeliveryOptions:
    return DeliveryOptions(arguments.projects, arguments.project_settings, arguments.orchestrator_states,
                           arguments.user_file)


def judgment_job(work_request: WorkRequest, arguments: argparse.Namespace) -> dict:
    return {
        "kind": "command",
        "lane": JUDGMENT_LANE,
        "cwd": str(work_request.project_root),
        "timeout_seconds": TIMEOUT_SECONDS,
        "command": [
            str(Path(__file__).resolve()), "run", "--project", arguments.project_id, "--shared", str(arguments.shared),
            *delivery_options_of(arguments).command_arguments(), work_request.request_address,
        ],
        "label": f"giudizio · {arguments.project_id}/{work_request.request_id}",
    }


def enqueue_judgment(arguments: argparse.Namespace) -> int:
    check_shuttle_home(arguments.shuttle_home)
    work_request = named_work_request(project_root_of(arguments), arguments.request)
    busy_requests = requests_of_jobs(unfinished_jobs(arguments.shuttle_home), Path(__file__).name, "run")
    is_busy = (str(work_request.project_root), work_request.request_address) in busy_requests
    reason = "its judgment is already in the queue or running" if is_busy else judgment_refusal(work_request)
    if reason:
        raise WrongUsage(f"{arguments.project_id}·{work_request.request_id}: {reason}")
    job_name = f"{utc_stamp()}-judge-{slug_text(f'{arguments.project_id}-{work_request.request_id}')}"
    write_job(arguments.shuttle_home / "queue", job_name, judgment_job(work_request, arguments))
    print(f"judgment of {arguments.project_id}·{work_request.request_id} enqueued as {job_name}")
    return 0


def run_judgment(arguments: argparse.Namespace) -> int:
    run_folder = os.environ.get("LOOM_SHUTTLE_RUN_DIR")
    if not run_folder:
        raise WrongUsage("run is a job of the shuttle: write it with enqueue")
    work_request = named_work_request(project_root_of(arguments), arguments.request)
    reason = judgment_refusal(work_request)
    if reason:
        print(f"skipped  {work_request.request_address}: {reason}")
        return 0
    shuttle_home = Path(run_folder).resolve().parent.parent  # the folder of a job is <home>/runs/<id>
    judgment = RequestJudgment(work_request, arguments.project_id, load_projects(arguments.projects), arguments.shared,
                               shuttle_home, delivery_options_of(arguments))
    try:
        print(judgment.judge())
    except FormRefused as error:
        print(f"{error}\nrefused  {work_request.request_address}")
    except RequestChanged:
        print(f"changed  {work_request.request_address}")
    finally:
        write_spent_tokens(run_folder, judgment.spent_tokens)
    return 0


def parse_arguments() -> argparse.Namespace:
    shared_arguments = argparse.ArgumentParser(add_help=False)
    shared_arguments.add_argument("--project", required=True, dest="project_id", metavar="ID")
    shared_arguments.add_argument("--projects", type=absolute_path, required=True, metavar="REGISTRY")
    shared_arguments.add_argument("--shared", type=absolute_path, required=True, metavar="FOLDER")
    shared_arguments.add_argument("--project-settings", type=project_path, required=True, metavar="PATH")
    shared_arguments.add_argument("--orchestrator-states", type=project_path, required=True, metavar="PATH")
    shared_arguments.add_argument("--user-file", type=absolute_path, metavar="FILE",
                                  help="the model and the effort that the user chose for the activities")
    shared_arguments.add_argument("request", help="the Request, as its id or its address")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    enqueue_parser = commands.add_parser("enqueue", parents=[shared_arguments])
    enqueue_parser.add_argument("--shuttle-home", type=absolute_path, default=os.environ.get("LOOM_SHUTTLE_HOME"))
    commands.add_parser("run", parents=[shared_arguments])
    return parser.parse_args()


def main() -> int:
    arguments = parse_arguments()
    sys.stdout.reconfigure(line_buffering=True)  # the human reads the log of a job that is still running
    # As an exception, the signal of the shuttle still lets the commits already made be undone.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    is_enqueue = arguments.command == "enqueue"
    try:
        return enqueue_judgment(arguments) if is_enqueue else run_judgment(arguments)
    except WrongUsage as error:
        print(f"judge-request {arguments.command}: {error}", file=sys.stderr)
        return 2
    except (ConversationError, InvalidDelegation, InvalidRequest, OSError) as error:
        print(f"judge-request {arguments.command}: {error}", file=sys.stderr)
        return 2 if is_enqueue else 1


if __name__ == "__main__":
    sys.exit(main())
