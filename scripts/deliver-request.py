#!/usr/bin/env -S python3 -IB
"""Realizes a small Request that is approved, from its requirement to the published version, without the human.

Usage:
  deliver-request.py run --projects <registry.json> --project-settings <path> --orchestrator-states <path>
                         [--user-file <file>] <project>·RQ<n>

--projects is the registry, a JSON file with the key `projects`, id -> root. The other two paths start from the root of a
project:
--project-settings     the JSON file with the key `permissionMode`. The work needs `auto`, because in the other modes the
                       commands that write ask a permission, and nobody is there to give it
--orchestrator-states  the folder with the states of the orchestrators (orchestrator_states.py)
--user-file holds the model and the effort that the user chose for the activity `request-delivery`.

`run` is the job, and works only as a job of the shuttle, in the project of the requirement, which can be another than the
one of the Request:

1. an orchestrator with open work in the project keeps the job from starting
2. a conversation (delivery/delivery-contract.md) receives the requirement and works with the rules of the project, in the
   folder that the other sessions use. It writes the code and the tests, and commits nothing
3. with every test green the same conversation commits, pushes and publishes what the rules of the project allow. The
   command checks the commits, the push and the tag on git (delivery_check.py)
4. the command writes the closure: the requirement is satisfied, with the proof and the choices of the conversation, and
   the row of the Request is `closed`, with `delivered <date>`: both, or neither

The last line of the output is one of these:

  delivered  the Request is closed, and the line names the requirement, the version and what happened to the push
  waiting    an orchestrator has open work in the project: nothing changed, and the job can be enqueued again
  failed     the work is not delivered, with the reason
  changed    the Request lost its approval during the work
  skipped    the Request cannot be realized any more, with the reason: no conversation started

Exit codes: 0 the job worked, whatever the outcome · 1 a fault: a conversation, git, or a file that cannot be read ·
2 wrong usage · 143 stopped by SIGTERM.
"""

import argparse
import os
import signal
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I leaves out the folder of the script

from approved_request import ApprovalLost, ApprovedRequest  # noqa: E402
from conversation import ConversationError  # noqa: E402
from delegation import InvalidDelegation, load_projects  # noqa: E402
from delivery_conversation import WRITING_PERMISSION_MODE  # noqa: E402
from job_queue import WrongUsage, absolute_path, project_permission_mode, write_spent_tokens  # noqa: E402
from orchestrator_states import open_orchestrator  # noqa: E402
from repository_file import FormRefused, InvalidRequest  # noqa: E402
from request_delivery import RequestDelivery, WorkFailed  # noqa: E402


def run_delivery(arguments: argparse.Namespace) -> int:
    run_folder = os.environ.get("LOOM_SHUTTLE_RUN_DIR")
    if not run_folder:
        raise WrongUsage("run is a job of the shuttle")
    projects = load_projects(arguments.projects)
    request = ApprovedRequest(arguments.request, projects)
    if reason := request.refusal_reason():
        print(f"skipped  {request.request_name}: {reason}")
        return 0
    place = request.requirement_place()
    if orchestrator_name := open_orchestrator(place.project_id, projects, arguments.orchestrator_states):
        print(f"waiting  {request.request_name}: the orchestrator of {orchestrator_name} has open work in {place.project_id}")
        return 0
    permission_mode = project_permission_mode(place.project_root, arguments.project_settings)
    if permission_mode != WRITING_PERMISSION_MODE:
        raise InvalidRequest(f"the permission mode of {place.project_id} is {permission_mode}, and the work needs "
                             f"{WRITING_PERMISSION_MODE}")
    delivery = RequestDelivery(request, projects, arguments.user_file)
    try:
        print(delivery.execute())
    except WorkFailed as error:
        print(f"failed  {request.request_name}: {error}")
    except ApprovalLost as error:
        print(f"changed  {request.request_name}: {error}")
    finally:
        write_spent_tokens(run_folder, delivery.conversation.spent_tokens)
    return 0


def relative_path(path_text: str) -> str:
    if Path(path_text).is_absolute() or ".." in Path(path_text).parts:
        raise argparse.ArgumentTypeError(f"not a path from the root of a project: {path_text}")
    return path_text


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    run_parser = commands.add_parser("run")
    run_parser.add_argument("--projects", type=absolute_path, required=True, metavar="REGISTRY")
    run_parser.add_argument("--project-settings", type=relative_path, required=True, metavar="PATH")
    run_parser.add_argument("--orchestrator-states", type=relative_path, required=True, metavar="PATH")
    run_parser.add_argument("--user-file", type=absolute_path, metavar="FILE",
                            help="the model and the effort that the user chose for the activity")
    run_parser.add_argument("request", help="the Request, as <project>·RQ<n>")
    return parser.parse_args()


def main() -> int:
    arguments = parse_arguments()
    sys.stdout.reconfigure(line_buffering=True)  # the human reads the log of a job that is still running
    # As an exception, the signal of the shuttle still lets the commits already made be undone.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    try:
        return run_delivery(arguments)
    except WrongUsage as error:
        print(f"deliver-request {arguments.command}: {error}", file=sys.stderr)
        return 2
    except (ConversationError, FormRefused, InvalidDelegation, InvalidRequest, OSError) as error:
        print(f"deliver-request {arguments.command}: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
