#!/usr/bin/env -S python3 -IB
"""Realizes a small Request that is approved, from its requirement to the published version, without the human.

Usage:
  deliver-request.py enqueue --projects <registry.json> --project-settings <path> --orchestrator-states <path>
                             [--user-file <file>] [--shuttle-home <folder>] [--dry-run]
                             (--project <id> RQ<n> | --every-project)
  deliver-request.py run --projects <registry.json> --project-settings <path> --orchestrator-states <path>
                         [--user-file <file>] [--attempt 1|2] [--previous-run <id>] [--report-failure] <project>·RQ<n>
  deliver-request.py reject --project <id> --projects <registry.json> --words-file <file> [--shuttle-home <folder>] RQ<n>

--projects is the registry, a JSON file with the key `projects`, id -> root. The other two paths start from the root of a
project:
--project-settings     the JSON file with the key `permissionMode`. The work needs `auto`, because in the other modes the
                       commands that write ask a permission, and nobody is there to give it
--orchestrator-states  the folder with the states of the orchestrators (orchestrator_states.py)
--user-file holds the model and the effort that the user chose for the activity `request-delivery`.
--attempt is 2 for the job that follows a failed one, and the last. --previous-run is the execution that the job resumes:
the last one on the same Request, whether it failed, waited or was interrupted. With --report-failure the job only writes
the change request, which the execution of --previous-run could not write.

`enqueue` writes jobs in the lane `default` of the queue of the shuttle: --shuttle-home, or $LOOM_SHUTTLE_HOME.

- --every-project is the recurring command, and finds the approved Requests whose work is not in the queue, running or
  delivered. The last execution says which job follows (delivery_queue.py): the first, the same again when it waited or
  was interrupted, the second at least one hour after a failure, or the change request alone when the shuttle stopped
  the second. A Request that an orchestrator keeps waiting, or that waits for the decision on its change request,
  receives no job, and the output says why
- a named Request begins again from the first job, also after the change request, and without repeating what is already
  published. Whoever executes the decision on the change request runs it. The job is written with an orchestrator open
  too: it ends with `waiting`, and the recurring command enqueues it again

`reject` writes the answer of the human who rejects a Request, delivered or only approved. A chat runs it, with the words of
the human in --words-file, where `-` is the standard input. The row goes back to `taken` with `rejected <date>`, and the
requirement to `non soddisfatto` with those words. No file of code changes, and no judgment starts by itself. It refuses a
Request whose job is running, because the job could still publish the work; a job in the queue ends with `skipped`.

`run` is the job, and works only as a job of the shuttle, in the project of the requirement, which can be another than the
one of the Request:

1. an orchestrator with open work in the project keeps the job from starting
2. a conversation (delivery/delivery-contract.md) receives the requirement and works with the rules of the project, in the
   folder that the other sessions use. It writes the code and the tests, and commits nothing
3. with every test green the same conversation commits, pushes and publishes what the rules of the project allow. The
   command checks the commits, the push and the tag on git (delivery_check.py)
4. the command writes the closure: the requirement is satisfied, with the proof and the choices of the conversation, and
   the row of the Request is `closed`, with `delivered <date>`: both, or neither

A job that resumes another one begins from the first step that is missing: the work with the patch of the previous job, the
push, the version, or the closure alone, without a conversation. What each job reaches is in the file `delivery.json` of
its execution (delivery_progress.py).

Whatever ends the work before the delivery, the changes that the conversation has not committed are saved as a patch in
the execution and undone. Those of the other sessions stay as they are (own_changes.py).

The last line of the output is one of these:

  delivered  the Request is closed, and the line names the requirement, the version and what happened to the push
  waiting    an orchestrator has open work in the project: nothing changed, and the job can be enqueued again
  withdrawn  the requirement was not enough, or the rules of the project reserve the delivery to the human: the Request
             lost its approval, and its Vision has the points
  failed     the work is not delivered, with the reason. After the second job, or when no job can work in the project, the
             line names the blocking change request that the command has written
  changed    the Request lost its approval during the work
  skipped    the Request cannot be realized any more, with the reason: no conversation started

Exit codes of `run`: 0 the job worked, whatever the outcome · 1 a fault: a conversation, git, or a file that cannot be read, which
for the Request counts as a failed job · 2 wrong usage · 143 stopped by SIGTERM. Exit codes of `enqueue`: 0 jobs written
or listed, also none · 2 nothing written. Exit codes of `reject`: 0 rejected · 1 a fault, or a hook that refuses the words,
and the files are the original ones · 2 wrong usage, or a Request that cannot be rejected.
"""

import argparse
import os
import signal
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I leaves out the folder of the script

from approved_request import ApprovalLost, ApprovedRequest  # noqa: E402
from delegation import InvalidDelegation, load_projects  # noqa: E402
from delivery_executions import ShuttleDeliveries  # noqa: E402
from delivery_job import ATTEMPT_OPTION, PREVIOUS_RUN_OPTION, REPORT_OPTION, DeliveryOptions  # noqa: E402
from delivery_queue import DeliveryQueue  # noqa: E402
from delivery_record import DeliveryRecord  # noqa: E402
from delivery_run import JOB_FAULTS, LAST_ATTEMPT, DeliveryRun  # noqa: E402
from job_queue import WrongUsage, absolute_path, check_shuttle_home, project_path  # noqa: E402
from work_request import named_request_id  # noqa: E402


def delivery_options_of(arguments: argparse.Namespace) -> DeliveryOptions:
    return DeliveryOptions(arguments.projects, arguments.project_settings, arguments.orchestrator_states,
                           arguments.user_file)


def enqueue_deliveries(arguments: argparse.Namespace) -> int:
    check_shuttle_home(arguments.shuttle_home)
    if arguments.every_project == bool(arguments.project_id) or bool(arguments.project_id) != bool(arguments.request):
        raise WrongUsage("name a Request with --project <id> RQ<n>, or use --every-project alone")
    delivery_queue = DeliveryQueue(load_projects(arguments.projects), arguments.shuttle_home, delivery_options_of(arguments),
                                   arguments.dry_run)
    job_count = (delivery_queue.enqueue_every_project() if arguments.every_project
                 else delivery_queue.enqueue_named(arguments.project_id, arguments.request))
    print(f"deliver-request enqueue: {job_count} jobs{' (dry run)' if arguments.dry_run else ''}")
    return 0


def run_delivery(arguments: argparse.Namespace) -> int:
    given_folder = os.environ.get("LOOM_SHUTTLE_RUN_DIR")
    if not given_folder:
        raise WrongUsage("run is a job of the shuttle")
    run_folder = Path(given_folder).resolve()
    previous_run = run_folder.parent / arguments.previous_run if arguments.previous_run else None
    if previous_run and not previous_run.is_dir():
        raise WrongUsage(f"no execution {arguments.previous_run}")
    projects = load_projects(arguments.projects)
    if arguments.report_failure and not previous_run:
        raise WrongUsage(f"{REPORT_OPTION} goes with {PREVIOUS_RUN_OPTION}")
    delivery_run = DeliveryRun(ApprovedRequest(arguments.request, projects), projects, delivery_options_of(arguments),
                               run_folder, arguments.attempt, previous_run)
    print(delivery_run.report_failure() if arguments.report_failure else delivery_run.execute())
    return 0


def reject_request(arguments: argparse.Namespace) -> int:
    check_shuttle_home(arguments.shuttle_home)
    projects = load_projects(arguments.projects)
    request = ApprovedRequest(f"{arguments.project_id}·{named_request_id(arguments.request)}", projects)
    human_words = sys.stdin.read() if arguments.words_file == "-" else Path(arguments.words_file).read_text(encoding="utf-8")
    if not human_words.strip():
        raise WrongUsage("the words of the human are empty")
    if ShuttleDeliveries(arguments.shuttle_home).is_running(request.request_name):
        raise WrongUsage(f"{request.request_name}: its job is running, and can be rejected when it ends")
    try:
        if refusal_reason := request.rejection_refusal():
            raise ApprovalLost(refusal_reason)
        push_outcome = DeliveryRecord(request.request_name, projects).reject(human_words)
    except ApprovalLost as error:
        raise WrongUsage(f"{request.request_name}: {error}") from None
    print(f"rejected  {request.request_name}  {request.requirement_place().requirement_name}  {push_outcome}")
    return 0


def execution_id(id_text: str) -> str:
    if Path(id_text).name != id_text:
        raise argparse.ArgumentTypeError(f"not the id of an execution: {id_text}")
    return id_text


def parse_arguments() -> argparse.Namespace:
    registry_arguments = argparse.ArgumentParser(add_help=False)
    registry_arguments.add_argument("--projects", type=absolute_path, required=True, metavar="REGISTRY")
    job_arguments = argparse.ArgumentParser(add_help=False, parents=[registry_arguments])
    job_arguments.add_argument("--project-settings", type=project_path, required=True, metavar="PATH")
    job_arguments.add_argument("--orchestrator-states", type=project_path, required=True, metavar="PATH")
    job_arguments.add_argument("--user-file", type=absolute_path, metavar="FILE",
                               help="the model and the effort that the user chose for the activity")
    queue_arguments = argparse.ArgumentParser(add_help=False)
    queue_arguments.add_argument("--shuttle-home", type=absolute_path, default=os.environ.get("LOOM_SHUTTLE_HOME"))
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    enqueue_parser = commands.add_parser("enqueue", parents=[job_arguments, queue_arguments])
    enqueue_parser.add_argument("--project", default="", dest="project_id", metavar="ID")
    enqueue_parser.add_argument("--every-project", action="store_true",
                                help="every approved Request whose work has not started, or must start again")
    enqueue_parser.add_argument("--dry-run", action="store_true")
    enqueue_parser.add_argument("request", nargs="?", default="", help="the Request, as its id or its address")
    run_parser = commands.add_parser("run", parents=[job_arguments])
    run_parser.add_argument(ATTEMPT_OPTION, type=int, choices=range(1, LAST_ATTEMPT + 1), default=1)
    run_parser.add_argument(PREVIOUS_RUN_OPTION, type=execution_id, metavar="ID")
    run_parser.add_argument(REPORT_OPTION, action="store_true")
    run_parser.add_argument("request", help="the Request, as <project>·RQ<n>")
    reject_parser = commands.add_parser("reject", parents=[registry_arguments, queue_arguments])
    reject_parser.add_argument("--project", required=True, dest="project_id", metavar="ID")
    reject_parser.add_argument("--words-file", required=True, metavar="FILE",
                               help="the file with the words of the human; - is the standard input")
    reject_parser.add_argument("request", help="the Request, as its id or its address")
    return parser.parse_args()


COMMANDS = {"enqueue": enqueue_deliveries, "reject": reject_request, "run": run_delivery}


def main() -> int:
    arguments = parse_arguments()
    sys.stdout.reconfigure(line_buffering=True)  # the human reads the log of a job that is still running
    # As an exception, the signal of the shuttle still lets the changes and the commits already made be undone.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    is_enqueue = arguments.command == "enqueue"
    try:
        return COMMANDS[arguments.command](arguments)
    except WrongUsage as error:
        print(f"deliver-request {arguments.command}: {error}", file=sys.stderr)
        return 2
    except (*JOB_FAULTS, InvalidDelegation) as error:
        print(f"deliver-request {arguments.command}: {error}", file=sys.stderr)
        return 2 if is_enqueue else 1


if __name__ == "__main__":
    sys.exit(main())
