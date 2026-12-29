#!/usr/bin/env -S python3 -IB
"""Realizes a small Request that is approved, from its requirement to the published version, without the human.

Usage:
  deliver-request.py run --projects <registry.json> --project-settings <path> --orchestrator-states <path>
                         [--user-file <file>] [--attempt 1|2] [--previous-run <id>] <project>·RQ<n>

--projects is the registry, a JSON file with the key `projects`, id -> root. The other two paths start from the root of a
project:
--project-settings     the JSON file with the key `permissionMode`. The work needs `auto`, because in the other modes the
                       commands that write ask a permission, and nobody is there to give it
--orchestrator-states  the folder with the states of the orchestrators (orchestrator_states.py)
--user-file holds the model and the effort that the user chose for the activity `request-delivery`.
--attempt is 2 for the job that follows a failed one, and the last. --previous-run is the execution that the job resumes:
the last one on the same Request, whether it failed, waited or was interrupted.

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

Exit codes: 0 the job worked, whatever the outcome · 1 a fault: a conversation, git, or a file that cannot be read, which
for the Request counts as a failed job · 2 wrong usage · 143 stopped by SIGTERM.
"""

import argparse
import os
import signal
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I leaves out the folder of the script

from approved_request import ApprovedRequest  # noqa: E402
from delegation import InvalidDelegation, load_projects  # noqa: E402
from delivery_run import JOB_FAULTS, LAST_ATTEMPT, DeliveryRun, ProjectOptions  # noqa: E402
from job_queue import WrongUsage, absolute_path  # noqa: E402


def run_delivery(arguments: argparse.Namespace) -> int:
    given_folder = os.environ.get("LOOM_SHUTTLE_RUN_DIR")
    if not given_folder:
        raise WrongUsage("run is a job of the shuttle")
    run_folder = Path(given_folder).resolve()
    previous_run = run_folder.parent / arguments.previous_run if arguments.previous_run else None
    if previous_run and not previous_run.is_dir():
        raise WrongUsage(f"no execution {arguments.previous_run}")
    projects = load_projects(arguments.projects)
    project_options = ProjectOptions(arguments.project_settings, Path(arguments.orchestrator_states), arguments.user_file)
    print(DeliveryRun(ApprovedRequest(arguments.request, projects), projects, project_options, run_folder,
                      arguments.attempt, previous_run).execute())
    return 0


def relative_path(path_text: str) -> str:
    if Path(path_text).is_absolute() or ".." in Path(path_text).parts:
        raise argparse.ArgumentTypeError(f"not a path from the root of a project: {path_text}")
    return path_text


def execution_id(id_text: str) -> str:
    if Path(id_text).name != id_text:
        raise argparse.ArgumentTypeError(f"not the id of an execution: {id_text}")
    return id_text


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    run_parser = commands.add_parser("run")
    run_parser.add_argument("--projects", type=absolute_path, required=True, metavar="REGISTRY")
    run_parser.add_argument("--project-settings", type=relative_path, required=True, metavar="PATH")
    run_parser.add_argument("--orchestrator-states", type=relative_path, required=True, metavar="PATH")
    run_parser.add_argument("--user-file", type=absolute_path, metavar="FILE",
                            help="the model and the effort that the user chose for the activity")
    run_parser.add_argument("--attempt", type=int, choices=range(1, LAST_ATTEMPT + 1), default=1)
    run_parser.add_argument("--previous-run", type=execution_id, metavar="ID")
    run_parser.add_argument("request", help="the Request, as <project>·RQ<n>")
    return parser.parse_args()


def main() -> int:
    arguments = parse_arguments()
    sys.stdout.reconfigure(line_buffering=True)  # the human reads the log of a job that is still running
    # As an exception, the signal of the shuttle still lets the changes and the commits already made be undone.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    try:
        return run_delivery(arguments)
    except WrongUsage as error:
        print(f"deliver-request {arguments.command}: {error}", file=sys.stderr)
        return 2
    except (*JOB_FAULTS, InvalidDelegation) as error:
        print(f"deliver-request {arguments.command}: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
