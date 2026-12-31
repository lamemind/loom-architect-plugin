#!/usr/bin/env -S python3 -IB
"""The preparation of a work package that the human confirmed: its tasks and their preflights, without the human.

Usage:
  prepare.py enqueue --projects <registry.json> --project-settings <path> --session-links <path>
                     --preflight-launcher <command> [--tasks-folder <path>] [--user-file <file>]
                     [--vision <project>·AV<n> --approval-commit <sha>] [--note-file <file>]
                     [--shuttle-home <folder>] [--dry-run] <work package>
  prepare.py run     <the same options, without the last two and with the text of the note> <work package>

<work package> is `<project of the roadmap>/<number of the work package>`: the roadmap is `architecture/roadmap.md` of
that project. --projects is the registry, a JSON file with the key `projects`, id -> root. The job works in the project
that holds the most requirements of the record and, when some hold as many, in the one of the first requirement that the
record names. The other paths start from the root of that project:
--project-settings  the JSON file with the key `permissionMode`. The preparation needs `auto`, because in the other modes
                    the commands that write a task ask a permission, and nobody is there to give it
--session-links     the file that says which conversation manages another one (preflights.py)
--tasks-folder      the folder of the task files, with the list `0-tasks.md`: `tasks` by default
--preflight-launcher is the command that launches a preflight, whose interface preflights.py describes.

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
An open orchestrator does not hold the preparation back. --dry-run checks the same things and writes nothing.

`run` is the job:

1. a row that can no longer be prepared ends the job: `skipped`
2. a conversation writes the tasks, or takes up those of an earlier preparation, and lists the choices that no object of
   `architecture/` holds. The command checks that the tasks cover the requirements, and sends the faults back once
3. another conversation, which only reads, judges the missing choices. A blocking one goes to the point 5, and no
   preflight starts
4. every task that has not begun gets its preflight, one at a time, and the judge receives its questions. A preflight that
   fails does not stop the others. A preflight with questions stays open, and waits for the human
5. the first conversation delivers the blocking questions as change requests

The last line names the outcome, the tasks, and how many questions are of architecture, blocking and doubtful:
- `prepared`    every requirement has a task, and every preflight has ended with its questions or without
- `blocked`     at least one question blocks the work package, and the line names its change requests
- `incomplete`  a requirement has no task, or a preflight failed or ended with a text that has no question
The line also names the files of `architecture/` that changed meanwhile and that the preparation must not touch: another
session can have changed them.

Exit codes of `run`: 0 the job worked, whatever the outcome · 1 a fault: a conversation, a preflight, or a file that cannot
be read · 2 wrong usage · 143 stopped by SIGTERM, which also ends the preflight in progress. Exit codes of `enqueue`:
0 job written or valid · 2 nothing written.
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
from job_queue import (  # noqa: E402
    WrongUsage, absolute_path, check_shuttle_home, project_permission_mode, slug_text, utc_stamp, write_job,
)
from preflights import (  # noqa: E402
    PreflightEnd, PreflightError, PreflightRunner, SessionLinks, StopSignal, transcript_tokens,
)
from preparation_conversations import (  # noqa: E402
    JudgmentConversation, Verdict, WritingConversation, WrittenTasks, distinct_verdicts,
)
from preparation_inputs import (  # noqa: E402
    NOTE_OPTION, PreparationInputs, add_input_options, approved_part, read_note,
)
from preparation_jobs import JOB_KIND, check_no_preparation, inherited_inputs  # noqa: E402
from work_package import (  # noqa: E402
    InvalidWorkPackage, WorkPackage, architecture_texts, changed_paths, load_work_package, table_rows,
)

PREPARATION_LANE = "default"
WRITING_ACTIVITY = "preparation"
JUDGMENT_ACTIVITY = "preparation-judgment"
WRITING_PERMISSION_MODE = "auto"
JOB_TIMEOUT_SECONDS = 6 * 3600
PREFLIGHT_TIMEOUT_SECONDS = 3600
TASK_LIST_NAME = "0-tasks.md"
TASK_ID_COLUMN = "ID"
PROGRESS_COLUMN = "Prog"
NOT_BEGUN = "🔵"


# <editor-fold desc="enqueue">
def checked_package(arguments: argparse.Namespace) -> WorkPackage:
    """The work package, in a project where the preparation can write."""
    work_package = load_work_package(arguments.package_name, load_projects(arguments.projects))
    project_root = work_package.project_root
    permission_mode = project_permission_mode(project_root, arguments.project_settings)
    if permission_mode != WRITING_PERMISSION_MODE:
        raise InvalidWorkPackage(f"the permission mode of {work_package.project_id} is {permission_mode}, "
                                 f"and the preparation needs {WRITING_PERMISSION_MODE}")
    if not (project_root / arguments.tasks_folder / TASK_LIST_NAME).is_file():
        raise InvalidWorkPackage(f"{work_package.project_id} has no {arguments.tasks_folder / TASK_LIST_NAME}")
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
                "--preflight-launcher", arguments.preflight_launcher, "--tasks-folder", str(arguments.tasks_folder),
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
class Preparation:
    """The job on one work package, with what its last line reports."""

    def __init__(self, work_package: WorkPackage, arguments: argparse.Namespace, stop_signal: StopSignal):
        self.work_package = work_package
        self.arguments = arguments
        self.projects = load_projects(arguments.projects)
        self.judgment_setting = activity_setting(JUDGMENT_ACTIVITY, arguments.user_file)
        writing_setting = activity_setting(WRITING_ACTIVITY, arguments.user_file)
        self.writer = WritingConversation(
            work_package, self.projects, arguments.tasks_folder, WRITING_PERMISSION_MODE, writing_setting)
        self.preflight_runner = PreflightRunner(
            arguments.preflight_launcher, work_package.project_root,
            SessionLinks(work_package.project_root / arguments.session_links, self.writer.session_id,
                         work_package.package_name),
            stop_signal, PREFLIGHT_TIMEOUT_SECONDS)
        self.written_tasks = WrittenTasks({}, (), ())
        self.verdicts: list[Verdict] = []
        self.failed_tasks: list[str] = []
        self.unclear_tasks: list[str] = []
        self.request_paths: list[str] = []
        self.judgment_tokens = 0
        self.preflight_tokens: list[int | None] = []
        print(f"conversation {self.writer.session_id}  {writing_setting.model} {writing_setting.effort}")

    def execute(self) -> None:
        self.written_tasks = self.writer.write_tasks()
        for task_id, requirement_ids in self.written_tasks.requirements_of_task.items():
            print(f"task {task_id}: {', '.join(requirement_ids)}")
        self.judge_choices()
        if not self.blocking_verdicts():
            for task_id in self.written_tasks.requirements_of_task:
                self.prepare_task(task_id)
        if self.blocking_verdicts():
            self.request_paths = self.writer.deliver_questions(self.blocking_verdicts())

    def blocking_verdicts(self) -> list[Verdict]:
        return [verdict for verdict in distinct_verdicts(self.verdicts) if verdict.is_blocking]

    def judge_choices(self) -> None:
        missing_choices = self.written_tasks.missing_choices
        if not missing_choices:
            return
        question_texts = {
            choice.choice_id: f"{choice.question_text}\n\nRequirement: {', '.join(choice.requirement_ids)}"
            for choice in missing_choices}
        source_text = "\n\n".join(f"## {choice_id}\n\n{text}" for choice_id, text in question_texts.items())
        self.judge_questions(question_texts, source_text)

    def prepare_task(self, task_id: str) -> None:
        progress = self.task_progress(task_id)
        if progress != NOT_BEGUN:
            print(f"preflight {task_id}: not needed, its progress is {progress or 'unknown'}")
            return
        try:
            preflight_end = self.preflight_runner.run_preflight(task_id)
            self.preflight_tokens.append(transcript_tokens(preflight_end.session_id))
            self.read_preflight(task_id, preflight_end)
        except (PreflightError, ConversationError, OSError) as error:
            print(f"preflight {task_id}: failed: {error}")
            self.failed_tasks.append(task_id)

    def task_progress(self, task_id: str) -> str:
        list_path = self.work_package.project_root / self.arguments.tasks_folder / TASK_LIST_NAME
        rows = table_rows(list_path.read_text(encoding="utf-8"))
        return next((row.cells.get(PROGRESS_COLUMN, "") for row in rows if row.cells.get(TASK_ID_COLUMN) == task_id), "")

    def read_preflight(self, task_id: str, preflight_end: PreflightEnd) -> None:
        questions = preflight_end.questions
        if preflight_end.is_completed:
            print(f"preflight {task_id}: completed without questions")
            return
        if not preflight_end.is_marked:
            print(f"preflight {task_id}: its text does not begin with the line of a question, so its chat does not "
                  "show among those that wait for the human")
        if not questions:
            print(f"preflight {task_id}: it stopped without a question\n{preflight_end.final_text.strip()}")
            self.unclear_tasks.append(task_id)
            return
        print(f"preflight {task_id}: it waits for the human on {', '.join(questions)}")
        self.judge_questions(questions, preflight_end.final_text, task_id)

    def judge_questions(self, question_texts: dict[str, str], source_text: str, task_id: str = "") -> None:
        judge = JudgmentConversation(self.work_package, self.projects, self.arguments.tasks_folder,
                                     self.judgment_setting, task_id or "scelte mancanti")
        print(f"judgment {task_id or 'of the missing choices'}: conversation {judge.session_id}")
        judged_choices = self.written_tasks.missing_choices if task_id else ()
        try:
            new_verdicts = judge.judge(question_texts, source_text, task_id, judged_choices)
        finally:
            self.judgment_tokens += judge.spent_tokens
        for verdict in new_verdicts:
            print(f"  {verdict.summary_line()}")
        self.verdicts += new_verdicts

    def spent_tokens(self) -> int | None:
        """None when a preflight does not say its tokens: a part of the sum would look like the whole."""
        if self.failed_tasks or None in self.preflight_tokens:
            return None
        return self.writer.spent_tokens + self.judgment_tokens + sum(self.preflight_tokens)

    def outcome(self) -> str:
        if self.request_paths:
            return "blocked"
        is_incomplete = self.failed_tasks or self.unclear_tasks or self.written_tasks.uncovered_requirements
        return "incomplete" if is_incomplete else "prepared"

    def final_line(self, unexpected_paths: list[str]) -> str:
        verdicts = distinct_verdicts(self.verdicts)
        line_parts = [
            f"{self.outcome()}  {self.work_package.package_name}",
            f"tasks: {', '.join(self.written_tasks.requirements_of_task) or '-'}",
            f"architecture questions: {sum(verdict.is_architecture for verdict in verdicts)}",
            f"blocking: {sum(verdict.is_blocking for verdict in verdicts)}",
            f"doubtful: {sum(verdict.is_doubtful for verdict in verdicts)}",
        ]
        for part_name, part_values in (
            ("change requests", self.request_paths), ("without a task", self.written_tasks.uncovered_requirements),
            ("failed preflights", self.failed_tasks), ("unclear preflights", self.unclear_tasks),
            ("changed in architecture", unexpected_paths),
        ):
            if part_values:
                line_parts.append(f"{part_name}: {', '.join(part_values)}")
        return "  ".join(line_parts)


def run_preparation(arguments: argparse.Namespace, stop_signal: StopSignal) -> int:
    run_folder = os.environ.get("LOOM_SHUTTLE_RUN_DIR")
    if not run_folder:
        raise WrongUsage("run is a job of the shuttle: write it with enqueue")
    try:
        work_package = checked_package(arguments)
    except InvalidWorkPackage as error:
        print(f"skipped  {arguments.package_name}: {error}")
        return 0
    texts_before = architecture_texts(work_package)
    preparation = Preparation(work_package, arguments, stop_signal)
    preparation.execute()
    spent_tokens = preparation.spent_tokens()
    if spent_tokens is not None:
        Path(run_folder, "tokens.txt").write_text(f"{spent_tokens}\n", encoding="utf-8")
    print(preparation.final_line(changed_paths(texts_before, architecture_texts(work_package))))
    return 1 if preparation.failed_tasks else 0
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
    package_arguments.add_argument("--preflight-launcher", required=True, metavar="COMMAND")
    package_arguments.add_argument("--tasks-folder", type=lambda text: Path(relative_path(text)), default=Path("tasks"),
                                   metavar="PATH")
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
    stop_signal = StopSignal()
    try:
        if arguments.command == "enqueue":
            return enqueue_preparation(arguments)
        return run_preparation(arguments, stop_signal)
    except WrongUsage as error:
        print(f"prepare {arguments.command}: {error}", file=sys.stderr)
        return 2
    except (ConversationError, InvalidWorkPackage, InvalidDelegation, OSError) as error:
        print(f"prepare {arguments.command}: {error}", file=sys.stderr)
        return 2 if arguments.command == "enqueue" else 1


if __name__ == "__main__":
    sys.exit(main())
