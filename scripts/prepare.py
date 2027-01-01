#!/usr/bin/env -S python3 -IB
"""The preparation of a work that the human approved: its tasks, their preflights and the plan, by one agent in a job.

Usage:
  prepare.py enqueue --projects <registry.json> --project-settings <path> --session-links <path>
                     --plan-check <plugin>@<marketplace>:<path> [--user-file <file>]
                     [--vision <project>·AV<n> --approval-commit <sha>] [--note-file <file>]
                     [--shuttle-home <folder>] [--dry-run] <work package>
  prepare.py run     <the same options, without the last two and with the text of the note> <work package>
  prepare.py record-tasks --projects <registry.json> [--epic T<n>] <work package> T<n>=<requirement>[,<requirement>...] ...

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
After the job is written, a line `prepared in a row` names the work packages of the last preparations, when all of them
ended `prepared` and the work packages are at least three: the prompt that replaces a refused preparation is then no
longer needed.

`run` is the job:

1. a row that can no longer be prepared ends the job: `skipped`
2. one conversation receives the contract of the preparation and does the whole work (preparation_agent.py). Its id goes in
   the folder of the run, for whoever looks for the chat (preparation_jobs.py)
3. when the files say that something is missing and no question waits for the human, the same conversation receives once
   the list of what is missing (prepared_work.py)

The last line names the outcome, which comes from the files (preparation_outcome.py), the epic, the tasks and the number of the questions:
- `waiting`     at least one question waits for the answer of the human, in the chat of the preparation
- `prepared`    every requirement has a task, every preflight has ended, there is no second epic and, with an epic, its
                plan passes the check
- `incomplete`  something is missing, and the line names it
The line also names a roadmap that does not hold the ids of the tasks, and the files of `architecture/` that changed
meanwhile and that the preparation must not touch, in every project of the work: another session can have changed them.

`record-tasks` is for the agent: it writes the ids of the tasks in the cells of their requirements and, with the one of the
epic, in the record of the roadmap (task_cells.py). A requirement is `R<n>` in the project of the work, and
`<project>·R<n>` in another one; a task without requirements is `T<n>=`.

Exit codes of `run`: 0 the job worked, whatever the outcome · 1 a fault of the conversation, or a file that cannot be
read · 2 wrong usage · 143 stopped by SIGTERM, which also ends the preflight in progress. Exit codes of the other two:
0 written or valid · 2 nothing written.
"""

import argparse
import os
import re
import shlex
import sys
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PLUGIN_ROOT / "scripts"))  # -I leaves out the folder of the script

from activity_models import activity_setting  # noqa: E402
from conversation import ConversationError  # noqa: E402
from delegation import InvalidDelegation, load_projects  # noqa: E402
from installed_program import InstalledProgram, MissingProgram  # noqa: E402
from job_processes import JOB_ID_VARIABLE, end_job_processes, exit_on_stop_signal  # noqa: E402
from job_queue import (  # noqa: E402
    WrongUsage, absolute_path, check_shuttle_home, project_permission_mode, slug_text, utc_stamp, write_job,
    write_spent_tokens,
)
from preparation_agent import PERMISSION_MODE, PreparationAgent, contract_text, work_text  # noqa: E402
from preparation_inputs import (  # noqa: E402
    NOTE_OPTION, PreparationInputs, add_input_options, approved_part, read_note,
)
from preparation_jobs import (  # noqa: E402
    JOB_KIND, PLAN_OPTION, check_no_preparation, inherited_inputs, packages_prepared_in_a_row, recorded_runs,
    write_run_record,
)
from preparation_outcome import PreparationState  # noqa: E402
from preparation_tokens import PreflightTokens, transcript_tokens  # noqa: E402
from prepared_work import PreparedWork, questions_of_chats, read_prepared_work  # noqa: E402
from project_files import Project  # noqa: E402
from repository_file import FormRefused, InvalidRequest, RequestChanged  # noqa: E402
from task_cells import TaskCells  # noqa: E402
from work_package import (  # noqa: E402
    InvalidWorkPackage, WorkPackage, architecture_texts, changed_paths, has_uncommitted_change, load_work_package,
)

PREPARATION_LANE = "default"
PREPARATION_ACTIVITY = "preparation"
JOB_TIMEOUT_SECONDS = 3 * 3600
RUN_FOLDER_VARIABLE = "LOOM_SHUTTLE_RUN_DIR"
RECORD_COMMAND = "record-tasks"
PROVING_PACKAGE_COUNT = 3
TASK_ASSIGNMENT = re.compile(r"(T\d+)=((?:[\w.-]+·)?R\d+(?:,(?:[\w.-]+·)?R\d+)*)?")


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
                PLAN_OPTION, arguments.plan_check,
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
    if arguments.dry_run:
        print("valid (dry run)")
        return 0
    print(f"enqueued as {job_name}")
    prepared_packages = packages_prepared_in_a_row(arguments.shuttle_home / "runs")
    if len(prepared_packages) >= PROVING_PACKAGE_COUNT:
        print(f"prepared in a row: {', '.join(prepared_packages)}")
    return 0
# </editor-fold>


# <editor-fold desc="run">
class Preparation:
    """The job on one work package, with what its last line reports."""

    def __init__(self, work_package: WorkPackage, arguments: argparse.Namespace, run_folder: Path, job_id: str):
        self.work_package = work_package
        self.arguments = arguments
        self.run_folder = run_folder
        self.job_id = job_id
        self.task_plugin = InstalledProgram(arguments.plan_check).plugin_root()
        setting = activity_setting(PREPARATION_ACTIVITY, arguments.user_file)
        self.agent = PreparationAgent(work_package, setting, [self.task_plugin])
        self.preflight_tokens = PreflightTokens(work_package.project_root / arguments.session_links)
        self.texts_before = architecture_texts(work_package)
        self.failure_text = ""
        write_run_record(run_folder, self.agent.session_id, work_package.package_name)
        print(f"conversation {self.agent.session_id}  {setting.model} {setting.effort}")

    def execute(self, first_message: str) -> None:
        """A fault of the conversation ends the work, and the files still say what is there."""
        try:
            self.send_message(first_message)
            if faults := self.correctable_faults():
                fault_lines = "\n".join(f"- {fault_text}" for fault_text in faults)
                print(f"back to the conversation:\n{fault_lines}")
                self.send_message(f"Il job ha controllato i file, e il lavoro non è completo:\n\n{fault_lines}\n\n"
                                  "Completa ciò che manca come stabilisce il contratto. È l'unico controllo che ricevi: "
                                  "se una parte non si può completare, scrivi il motivo.")
        except ConversationError as error:
            self.failure_text = str(error)
            print(f"the conversation failed: {error}")
            end_job_processes(self.job_id)  # nobody would answer the preflight that it guided

    def send_message(self, message_text: str) -> None:
        print(str(self.agent.send_message(message_text).get("result") or "").strip())

    def prepared_work(self) -> PreparedWork:
        return read_prepared_work(self.work_package, self.arguments.plan_check)

    def question_count(self) -> int:
        """The questions of an earlier chat count too, because the list of what waits for the human shows them."""
        package_runs = recorded_runs(self.run_folder.parent)[self.work_package.package_name]
        return len(questions_of_chats(self.work_package, {package_run.chat_id for package_run in package_runs}))

    def correctable_faults(self) -> list[str]:
        if self.question_count():
            return []
        prepared_work = self.prepared_work()
        faults = list(prepared_work.missing_parts)
        if prepared_work.unrecorded_ids and not self.is_roadmap_changing():
            faults.append(f"il record della roadmap non contiene {', '.join(prepared_work.unrecorded_ids)}")
        return faults

    def is_roadmap_changing(self) -> bool:
        roadmap_root = self.work_package.registered_roots[self.work_package.roadmap_project]
        return has_uncommitted_change(self.work_package.roadmap_path, roadmap_root)

    def write_tokens(self, prepared_work: PreparedWork) -> None:
        """Nothing when a preflight does not say its tokens: a part of the sum would look like the whole."""
        preflight_tokens = self.preflight_tokens.spent_on({task.task_id for task in prepared_work.tasks})
        if preflight_tokens is not None:
            # the result of a process that waited for a command in the background has the tokens of its last answer only
            agent_tokens = transcript_tokens(self.agent.session_id) or self.agent.spent_tokens
            write_spent_tokens(str(self.run_folder), agent_tokens + preflight_tokens)

    def final_line(self, prepared_work: PreparedWork) -> str:
        question_count = self.question_count()
        state = PreparationState(question_count > 0, bool(self.failure_text), prepared_work)
        line_parts = [
            f"{state.outcome}  {self.work_package.package_name}",
            f"epic: {prepared_work.epic.task_id if prepared_work.epic else '-'}",
            f"tasks: {', '.join(task.task_id for task in prepared_work.tasks) or '-'}",
            f"questions: {question_count}",
        ]
        if state.missing_parts:
            line_parts.append(f"missing: {'; '.join(state.missing_parts)}")
        if prepared_work.unrecorded_ids:
            reason = "it has uncommitted changes" if self.is_roadmap_changing() else "nobody has written them"
            line_parts.append(f"not in the roadmap, {reason}: {', '.join(prepared_work.unrecorded_ids)}")
        if unexpected_paths := changed_paths(self.texts_before, architecture_texts(self.work_package)):
            line_parts.append(f"changed in architecture, also by other sessions: {', '.join(unexpected_paths)}")
        return "  ".join(line_parts)


def record_command(arguments: argparse.Namespace) -> str:
    """The command of the agent, with the tasks to fill in."""
    fixed_part = shlex.join([str(Path(__file__).resolve()), RECORD_COMMAND, "--projects", str(arguments.projects)])
    return f"{fixed_part} --epic T<epica> {arguments.package_name} T<n>=R<n>,R<n> T<n>=<progetto>·R<n>"


def run_preparation(arguments: argparse.Namespace) -> int:
    run_folder, job_id = os.environ.get(RUN_FOLDER_VARIABLE), os.environ.get(JOB_ID_VARIABLE)
    if not run_folder or not job_id:
        raise WrongUsage("run is a job of the shuttle: write it with enqueue")
    inputs = PreparationInputs(arguments.vision, arguments.approval_commit, arguments.note_text)
    try:
        work_package = checked_package(arguments)
        architecture_part = approved_part(inputs, work_package.registered_roots)
    except InvalidWorkPackage as error:
        print(f"skipped  {arguments.package_name}: {error}")
        return 0
    exit_on_stop_signal()
    try:
        preparation = Preparation(work_package, arguments, Path(run_folder), job_id)
        preparation.execute(f"{contract_text(work_package).strip()}\n\n---\n\n" + work_text(
            work_package, architecture_part, inputs.note_text, preparation.task_plugin, record_command(arguments)))
    except BaseException:
        end_job_processes(job_id)
        raise
    prepared_work = preparation.prepared_work()
    preparation.write_tokens(prepared_work)
    print(preparation.final_line(prepared_work))
    return 1 if preparation.failure_text else 0
# </editor-fold>


# <editor-fold desc="record-tasks">
def assigned_requirements(assignments: list[str]) -> dict[str, list[str]]:
    requirements_of_task: dict[str, list[str]] = {}
    for assignment in assignments:
        assignment_match = TASK_ASSIGNMENT.fullmatch(assignment)
        if assignment_match is None:
            raise WrongUsage(f"not T<n>=R<n>,<project>·R<n>: {assignment}")
        task_id, requirement_names = assignment_match.groups()
        requirements_of_task.setdefault(task_id, []).extend(requirement_names.split(",") if requirement_names else [])
    return requirements_of_task


def record_tasks(arguments: argparse.Namespace) -> int:
    work_package = load_work_package(arguments.package_name, load_projects(arguments.projects))
    recorded_cells = TaskCells(work_package, assigned_requirements(arguments.assignments), arguments.epic).record()
    print(f"written: {', '.join(recorded_cells.changed_paths) or 'nothing, the cells already hold the ids'}")
    if recorded_cells.is_roadmap_left:
        print("the roadmap has uncommitted changes, and does not change")
    for push_failure in recorded_cells.push_failures:
        print(f"not pushed: {push_failure}")
    without_task = [name for name, task_ids in work_package.tasks_of_requirement().items() if not task_ids]
    if without_task:
        print(f"without a task: {', '.join(without_task)}")
    return 0
# </editor-fold>


def relative_path(path_text: str) -> str:
    if Path(path_text).is_absolute() or ".." in Path(path_text).parts:
        raise argparse.ArgumentTypeError(f"not a path from the root of a project: {path_text}")
    return path_text


def parse_arguments() -> argparse.Namespace:
    record_arguments = argparse.ArgumentParser(add_help=False)
    record_arguments.add_argument("--projects", type=absolute_path, required=True, metavar="REGISTRY")
    package_arguments = argparse.ArgumentParser(add_help=False, parents=[record_arguments])
    package_arguments.add_argument("--project-settings", type=relative_path, required=True, metavar="PATH")
    package_arguments.add_argument("--session-links", type=relative_path, required=True, metavar="PATH")
    package_arguments.add_argument(PLAN_OPTION, required=True, metavar="PROGRAM")
    package_arguments.add_argument("--user-file", type=absolute_path, metavar="FILE",
                                   help="the model and the effort that the user chose for the activities")
    add_input_options(package_arguments)
    for argument_parser in (record_arguments, package_arguments):
        argument_parser.add_argument("package_name", metavar="work-package",
                                     help="<project of the roadmap>/<number of the work package>")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    enqueue_parser = commands.add_parser("enqueue", parents=[package_arguments])
    enqueue_parser.add_argument("--shuttle-home", type=absolute_path, default=os.environ.get("LOOM_SHUTTLE_HOME"))
    enqueue_parser.add_argument("--note-file", type=absolute_path, metavar="FILE", help="what the agent must pay attention to")
    enqueue_parser.add_argument("--dry-run", action="store_true")
    run_parser = commands.add_parser("run", parents=[package_arguments])
    run_parser.add_argument(NOTE_OPTION, default="", metavar="TEXT")
    record_parser = commands.add_parser(RECORD_COMMAND, parents=[record_arguments])
    record_parser.add_argument("--epic", default="", metavar="T<n>")
    record_parser.add_argument("assignments", nargs="+", metavar="T<n>=<requirements>")
    return parser.parse_args()


def main() -> int:
    arguments = parse_arguments()
    sys.stdout.reconfigure(line_buffering=True)  # the human reads the log of a job that is still running
    try:
        subcommands = {"enqueue": enqueue_preparation, "run": run_preparation, RECORD_COMMAND: record_tasks}
        return subcommands[arguments.command](arguments)
    except WrongUsage as error:
        print(f"prepare {arguments.command}: {error}", file=sys.stderr)
        return 2
    except (InvalidWorkPackage, InvalidDelegation, InvalidRequest, RequestChanged, FormRefused, MissingProgram,
            OSError) as error:
        print(f"prepare {arguments.command}: {error}", file=sys.stderr)
        return 1 if arguments.command == "run" else 2


if __name__ == "__main__":
    sys.exit(main())
