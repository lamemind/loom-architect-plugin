#!/usr/bin/env -S python3 -IB
"""The preparation of a work that the human approved: its tasks, their preflights and the plan, by one agent in a job.

Usage:
  prepare.py enqueue --projects <registry.json> --project-settings <path> --session-links <path>
                     --plan-check <plugin>@<marketplace>:<path> [--user-file <file>]
                     [--vision <project>·AV<n> --approval-commit <sha>] [--note-file <file>]
                     [--shuttle-home <folder>] [--dry-run] <work package>
  prepare.py run     <the same options, without the last two and with the text of the note> <work package>

<work package> is `<project of the roadmap>/<number of the work package>`: the roadmap is `architecture/roadmap.md` of
that project. --projects is the registry, a JSON file with the key `projects`, id -> root. The job works in the project
that holds the most requirements of the record and, when some hold as many, in the one of the first requirement that the
record names. The other paths start from the root of that project:
--project-settings  the JSON file with the key `permissionMode`. The preparation needs `auto`, because in the other modes
                    the commands that write a task ask a permission, and nobody is there to give it
--session-links     the file with the task of every conversation, where the job finds the preflights
--plan-check is the program of the installed plugin of the tasks that checks a plan (installed_program.py). The agent
finds in the folder of the same plugin the script that writes a question.

--vision and --approval-commit name the approved part, whose delegated points and page are read at that commit, and
--note-file holds what the agent must pay attention to (preparation_inputs.py). Without any of the three, the job takes
those of the last preparation of the same work package.

`enqueue` writes one job in the lane `default` of the queue of the shuttle: --shuttle-home, or $LOOM_SHUTTLE_HOME. It
refuses, with the reason and writing nothing:
- a row that is not an open work package, or that names no requirement or one that does not exist
- a preparation of the same work package that is in the queue or running, or whose chat is still open
- a project without the permission mode `auto` or without the list of the tasks
- a file of the requirements with a change that is not committed
- an approved part that the commit does not hold, and a note that cannot be read
- a program of --plan-check that is not installed
An open orchestrator does not hold the preparation back. --dry-run checks the same things and writes nothing.

`run` is the job: one conversation, which receives the contract of the preparation and does the whole work
(preparation_agent.py). A row that can no longer be prepared ends the job with the last line `skipped`.

Exit codes of `run`: 0 the job worked, whatever the outcome · 1 a fault of the conversation, or a file that cannot be
read · 2 wrong usage. Exit codes of `enqueue`: 0 job written or valid · 2 nothing written.
"""

import argparse
import os
import sys
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PLUGIN_ROOT / "scripts"))  # -I leaves out the folder of the script

from activity_models import activity_setting  # noqa: E402
from conversation import ConversationError  # noqa: E402
from delegation import InvalidDelegation, load_projects  # noqa: E402
from installed_program import InstalledProgram, MissingProgram  # noqa: E402
from job_queue import (  # noqa: E402
    WrongUsage, absolute_path, check_shuttle_home, project_permission_mode, slug_text, utc_stamp, write_job,
    write_spent_tokens,
)
from preparation_agent import PERMISSION_MODE, PreparationAgent, contract_text, work_text  # noqa: E402
from preparation_inputs import (  # noqa: E402
    NOTE_OPTION, PreparationInputs, add_input_options, approved_part, read_note,
)
from preparation_jobs import JOB_KIND, check_no_preparation, inherited_inputs  # noqa: E402
from project_files import Project  # noqa: E402
from work_package import InvalidWorkPackage, WorkPackage, load_work_package  # noqa: E402

PREPARATION_LANE = "default"
PREPARATION_ACTIVITY = "preparation"
JOB_TIMEOUT_SECONDS = 3 * 3600


# <editor-fold desc="enqueue">
def checked_package(arguments: argparse.Namespace) -> WorkPackage:
    """The work package, in a project where the preparation can write."""
    work_package = load_work_package(arguments.package_name, load_projects(arguments.projects))
    project_root = work_package.project_root
    permission_mode = project_permission_mode(project_root, arguments.project_settings)
    if permission_mode != PERMISSION_MODE:
        raise InvalidWorkPackage(f"the permission mode of {work_package.project_id} is {permission_mode}, "
                                 f"and the preparation needs {PERMISSION_MODE}")
    if not Project(work_package.project_id, project_root).list_path.is_file():
        raise InvalidWorkPackage(f"{work_package.project_id} has no list of the tasks")
    uncommitted_files = work_package.uncommitted_files()
    if uncommitted_files:
        raise InvalidWorkPackage(f"not committed yet: {', '.join(uncommitted_files)}")
    return work_package


def requested_inputs(arguments: argparse.Namespace) -> PreparationInputs:
    given_inputs = PreparationInputs(arguments.vision, arguments.approval_commit, read_note(arguments.note_file))
    return given_inputs or inherited_inputs(arguments.shuttle_home, arguments.package_name)


def enqueue_preparation(arguments: argparse.Namespace) -> int:
    check_shuttle_home(arguments.shuttle_home)
    work_package = checked_package(arguments)
    package_name = work_package.package_name
    check_no_preparation(arguments.shuttle_home, package_name)
    InstalledProgram(arguments.plan_check).program_path()
    inputs = requested_inputs(arguments)
    architecture_part = approved_part(inputs, work_package.registered_roots)
    job_label = f"preparazione · {package_name}"
    job_name = f"{utc_stamp()}-{JOB_KIND}-{slug_text(package_name)}"
    if not arguments.dry_run:
        write_job(arguments.shuttle_home / "queue", job_name, {
            "kind": "command",
            "lane": PREPARATION_LANE,
            "cwd": str(work_package.project_root),
            "timeout_seconds": JOB_TIMEOUT_SECONDS,
            "command": [
                str(Path(__file__).resolve()), "run", "--projects", str(arguments.projects),
                "--project-settings", arguments.project_settings, "--session-links", arguments.session_links,
                "--plan-check", arguments.plan_check,
                *(["--user-file", str(arguments.user_file)] if arguments.user_file else []),
                *inputs.job_arguments(), package_name,
            ],
            "label": job_label,
        })
    print(f"{job_label}: {', '.join(work_package.requirement_names)} in {work_package.project_id}")
    if architecture_part:
        print(f"approved part: {architecture_part.vision_address} at {architecture_part.approval_commit}, "
              f"{len(architecture_part.delegated_points)} delegated points")
    if inputs.note_text:
        print(f"note: {len(inputs.note_text.splitlines())} lines")
    print("valid (dry run)" if arguments.dry_run else f"enqueued as {job_name}")
    return 0
# </editor-fold>


# <editor-fold desc="run">
def run_preparation(arguments: argparse.Namespace) -> int:
    run_folder = os.environ.get("LOOM_SHUTTLE_RUN_DIR")
    if not run_folder:
        raise WrongUsage("run is a job of the shuttle: write it with enqueue")
    inputs = PreparationInputs(arguments.vision, arguments.approval_commit, arguments.note_text)
    try:
        work_package = checked_package(arguments)
        architecture_part = approved_part(inputs, work_package.registered_roots)
    except InvalidWorkPackage as error:
        print(f"skipped  {arguments.package_name}: {error}")
        return 0
    task_plugin = InstalledProgram(arguments.plan_check).plugin_root()
    setting = activity_setting(PREPARATION_ACTIVITY, arguments.user_file)
    agent = PreparationAgent(work_package, setting, [task_plugin])
    print(f"conversation {agent.session_id}  {setting.model} {setting.effort}")
    result = agent.send_message(f"{contract_text(work_package).strip()}\n\n---\n\n"
                                f"{work_text(work_package, architecture_part, inputs.note_text, task_plugin, '')}")
    print(str(result.get("result") or "").strip())
    write_spent_tokens(run_folder, agent.spent_tokens)
    return 0
# </editor-fold>


def relative_path(path_text: str) -> str:
    if Path(path_text).is_absolute() or ".." in Path(path_text).parts:
        raise argparse.ArgumentTypeError(f"not a path from the root of a project: {path_text}")
    return path_text


def parse_arguments() -> argparse.Namespace:
    package_arguments = argparse.ArgumentParser(add_help=False)
    package_arguments.add_argument("--projects", type=absolute_path, required=True, metavar="REGISTRY")
    package_arguments.add_argument("--project-settings", type=relative_path, required=True, metavar="PATH")
    package_arguments.add_argument("--session-links", type=relative_path, required=True, metavar="PATH")
    package_arguments.add_argument("--plan-check", required=True, metavar="PROGRAM")
    package_arguments.add_argument("--user-file", type=absolute_path, metavar="FILE",
                                   help="the model and the effort that the user chose for the activities")
    add_input_options(package_arguments)
    package_arguments.add_argument("package_name", metavar="work-package",
                                   help="<project of the roadmap>/<number of the work package>")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    enqueue_parser = commands.add_parser("enqueue", parents=[package_arguments])
    enqueue_parser.add_argument("--shuttle-home", type=absolute_path, default=os.environ.get("LOOM_SHUTTLE_HOME"))
    enqueue_parser.add_argument("--note-file", type=absolute_path, metavar="FILE", help="what the agent must pay attention to")
    enqueue_parser.add_argument("--dry-run", action="store_true")
    run_parser = commands.add_parser("run", parents=[package_arguments])
    run_parser.add_argument(NOTE_OPTION, default="", metavar="TEXT")
    return parser.parse_args()


def main() -> int:
    arguments = parse_arguments()
    sys.stdout.reconfigure(line_buffering=True)  # the human reads the log of a job that is still running
    try:
        if arguments.command == "enqueue":
            return enqueue_preparation(arguments)
        return run_preparation(arguments)
    except WrongUsage as error:
        print(f"prepare {arguments.command}: {error}", file=sys.stderr)
        return 2
    except (ConversationError, InvalidWorkPackage, InvalidDelegation, MissingProgram, OSError) as error:
        print(f"prepare {arguments.command}: {error}", file=sys.stderr)
        return 2 if arguments.command == "enqueue" else 1


if __name__ == "__main__":
    sys.exit(main())
