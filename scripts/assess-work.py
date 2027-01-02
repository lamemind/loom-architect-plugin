#!/usr/bin/env -S python3 -IB
"""Assesses a work package whose tasks are all concluded, and corrects one that was rejected, without the human.

Usage:
  assess-work.py enqueue --projects <registry.json> --project-settings <path> --orchestrator-states <path>
                         [--user-file <file>] [--conclude-program <plugin>@<marketplace>:<path>] [--shuttle-home <folder>]
                         [--dry-run] (<work package> | --every-project)
  assess-work.py assess  --projects <registry.json> [--user-file <file>] [--previous-run <id>] <work package>
  assess-work.py correct --projects <registry.json> --project-settings <path> --orchestrator-states <path>
                         [--user-file <file>] [--previous-run <id>] <work package>

<work package> is `<project of the roadmap>/<number of the work package>`. --projects is the registry, a JSON file with the
key `projects`, id -> root. --user-file holds the model and the effort that the user chose for the activities
`work-assessment` and `work-correction`. --previous-run is an execution of the same command on the same work, which the job
resumes. The other two paths start from the root of a project:
--project-settings     the JSON file with the key `permissionMode`. The correction needs `auto`, because in the other modes
                       the commands that write ask a permission, and nobody is there to give it
--orchestrator-states  the folder with the states of the orchestrators (orchestrator_states.py)

`enqueue` starts the next step of a work, and no model (work_queue.py). It writes jobs in the lane `default` of the queue of
the shuttle: --shuttle-home, or $LOOM_SHUTTLE_HOME. --every-project is the recurring command, on every open work package of
the roadmaps of the registry:

- `assessing`   the job `assess`. After a failed one the second starts one hour later. A report that could not be written is
                written by another job, ten minutes later
- `correcting`  the job `correct`, when no orchestrator has open work in its project. After a failed one the second starts
                one hour later, and resumes the same task
- `closing`     the command closes the work as the answer `works` of answer-work.py does. --conclude-program is the same
                option of that command
                A closing that is still refused one hour after the Assessment passed leaves one blocking change request in
                the project of the roadmap (refused_closing.py), and the command goes on trying

A job that the kill switch or a restart has interrupted starts again, and a work whose job is in the queue or running
receives none. The fact of a job that ended before it could write it is written by the command. At most one work for each
activation is closed, or receives such a fact, and a roadmap with uncommitted changes waits for the next one. The output
says why a work receives no job. A named work starts at once also when its job would wait for its hour. --dry-run checks the
same things and writes nothing.

`assess` is the job, and works only as a job of the shuttle, in the project with the most requirements of the record:

1. a work whose state is not `assessing` (work-state.py) ends the job: `skipped`
2. a conversation (assessment/assessment-contract.md) receives the record, the requirements without their state, the Vision,
   the Definition Document, the principles and the standards. It has no tool that writes a file. For every requirement it
   returns its checks, each with what it ran or read, what it saw and a result
3. the command checks the report (assessment_report.py), which the conversation can complete once, and derives the outcome of
   every requirement: a missing behavior rejects it, and a proof that needs the human leaves it to try
4. the command writes the states, one change request for every violated rule, and at last the cell Assessment of the record,
   with a commit and a push in each project (assessment_record.py). A rejected requirement rejects the work

With a report of --previous-run that still concerns the same tasks and the same requirements, no conversation starts. What
each job reaches, with every check, is in the file `assessment.json` of its execution (assessment_outcome.py).

The last line of the output is one of these, and ends with the files of the projects that changed meanwhile, which another
session can have changed:

  passed              no requirement is rejected
  rejected 1|2        at least one is: 2 when the Assessment before it rejected the work too, without an answer of the human
  failed 1            the conversation gave no report that can be used. Another job can try again
  stopped assessment  the same, for the second time: the human decides
  unwritten           nothing is in the roadmap, because a file could not be committed. The execution holds the report, when
                      there is one
  changed             the tasks or the requirements changed during the Assessment, and nothing is written
  skipped             the work has not to be assessed, with the reason: no conversation started

`correct` is the job that corrects, and works only as a job of the shuttle, in the project of the tasks of the work:

1. a work whose state is not `correcting` ends the job, and so does an orchestrator with open work in the project
2. a conversation (correction/correction-contract.md) receives the rejection. It creates one task, with a deliverable for
   every rejected requirement or for the words of the human, executes it, publishes it and concludes it. The task belongs to
   the epic of the work, or to its custom list; without them the command writes its id in the record (correction_task.py)
3. the command checks the task, the commits, the push and the tag in the files and in git. The conversation receives the
   list of what is missing once

Whatever ends the work before the conclusion, the changes that the conversation has not committed are saved as a patch in
the execution and undone. What each job reaches is in the file `correction.json` of its execution (correction_progress.py),
and the next job resumes the same task. The last line of the output is one of these:

  corrected           the task is concluded and published, and the work goes back to be assessed
  failed              the task is not concluded, with the reason. Another job can try again
  stopped correction  the second job after the same rejection has failed too, or the correction needs the human
  unwritten           the same, and the roadmap could not be committed: `correction.json` holds the text of the fact
  waiting             an orchestrator has open work in the project: nothing changed
  skipped             the work has not to be corrected, with the reason: no conversation started

Exit codes of the two jobs: 0 the job worked, whatever the outcome · 1 a fault of the conversation, of git or of a file,
which counts as a failed job · 2 wrong usage · 143 stopped by SIGTERM, which writes nothing in the projects. Exit codes of
`enqueue`: 0 jobs written or listed, also none · 1 the closing of a named work was interrupted, and the same command resumes
it · 2 nothing written.
"""

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I leaves out the folder of the script

from assessment_run import JOB_FAULTS, AssessmentRun  # noqa: E402
from correction_run import CorrectionRun  # noqa: E402
from delegation import InvalidDelegation, load_projects  # noqa: E402
from delivery_job import PREVIOUS_RUN_OPTION, DeliveryOptions  # noqa: E402
from installed_program import InstalledProgram  # noqa: E402
from job_processes import JOB_ID_VARIABLE, end_job_processes, exit_on_stop_signal  # noqa: E402
from job_queue import WrongUsage, absolute_path, check_shuttle_home, project_path  # noqa: E402
from work_answer import AnswerInterrupted  # noqa: E402
from work_executions import ASSESS_COMMAND, CORRECT_COMMAND  # noqa: E402
from work_queue import WorkQueue  # noqa: E402

RUN_FOLDER_VARIABLE = "LOOM_SHUTTLE_RUN_DIR"
ENQUEUE_COMMAND = "enqueue"


def job_options(arguments: argparse.Namespace) -> DeliveryOptions:
    return DeliveryOptions(arguments.projects, arguments.project_settings, arguments.orchestrator_states, arguments.user_file)


def enqueue_works(arguments: argparse.Namespace) -> int:
    check_shuttle_home(arguments.shuttle_home)
    if arguments.every_project == bool(arguments.package_name):
        raise WrongUsage("name a work package, or use --every-project")
    exit_on_stop_signal()  # as an exception, the signal still lets a file without its commit come back
    work_queue = WorkQueue(load_projects(arguments.projects), arguments.shuttle_home, job_options(arguments),
                           arguments.conclude_program, arguments.dry_run)
    job_count = (work_queue.advance_every_work() if arguments.every_project
                 else work_queue.advance_named(arguments.package_name))
    print(f"assess-work enqueue: {job_count} jobs{' (dry run)' if arguments.dry_run else ''}")
    return 0


def assess_work(arguments: argparse.Namespace, run_folder: Path, previous_run: Path | None) -> str:
    return AssessmentRun(arguments.package_name, load_projects(arguments.projects), arguments.user_file, run_folder,
                         previous_run).execute()


def correct_work(arguments: argparse.Namespace, run_folder: Path, previous_run: Path | None) -> str:
    return CorrectionRun(arguments.package_name, load_projects(arguments.projects), job_options(arguments), run_folder,
                         previous_run).execute()


def run_job(arguments: argparse.Namespace) -> int:
    given_folder, job_id = os.environ.get(RUN_FOLDER_VARIABLE), os.environ.get(JOB_ID_VARIABLE)
    if not given_folder or not job_id:
        raise WrongUsage(f"{arguments.command} is a job of the shuttle")
    run_folder = Path(given_folder).resolve()
    previous_run = run_folder.parent / arguments.previous_run if arguments.previous_run else None
    if previous_run and not previous_run.is_dir():
        raise WrongUsage(f"no execution {arguments.previous_run}")
    exit_on_stop_signal()
    try:
        print(JOBS[arguments.command](arguments, run_folder, previous_run))
    finally:
        end_job_processes(job_id)  # the commands that the conversation left in the background
    return 0


def execution_id(id_text: str) -> str:
    if Path(id_text).name != id_text:
        raise argparse.ArgumentTypeError(f"not the id of an execution: {id_text}")
    return id_text


def parse_arguments() -> argparse.Namespace:
    shared_arguments = argparse.ArgumentParser(add_help=False)
    shared_arguments.add_argument("--projects", type=absolute_path, required=True, metavar="REGISTRY")
    shared_arguments.add_argument("--user-file", type=absolute_path, metavar="FILE",
                                  help="the model and the effort that the user chose for the activities")
    correction_arguments = argparse.ArgumentParser(add_help=False)
    correction_arguments.add_argument("--project-settings", type=project_path, required=True, metavar="PATH")
    correction_arguments.add_argument("--orchestrator-states", type=project_path, required=True, metavar="PATH")
    job_arguments = argparse.ArgumentParser(add_help=False)
    job_arguments.add_argument(PREVIOUS_RUN_OPTION, type=execution_id, metavar="ID")
    job_arguments.add_argument("package_name", metavar="work-package",
                               help="<project of the roadmap>/<number of the work package>")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    enqueue_parser = commands.add_parser(ENQUEUE_COMMAND, parents=[shared_arguments, correction_arguments])
    enqueue_parser.add_argument("--conclude-program", type=InstalledProgram, metavar="PROGRAM")
    enqueue_parser.add_argument("--shuttle-home", type=absolute_path, default=os.environ.get("LOOM_SHUTTLE_HOME"))
    enqueue_parser.add_argument("--every-project", action="store_true", help="every open work package of the registry")
    enqueue_parser.add_argument("--dry-run", action="store_true")
    enqueue_parser.add_argument("package_name", nargs="?", default="", metavar="work-package")
    commands.add_parser(ASSESS_COMMAND, parents=[shared_arguments, job_arguments])
    commands.add_parser(CORRECT_COMMAND, parents=[shared_arguments, correction_arguments, job_arguments])
    return parser.parse_args()


JOBS = {ASSESS_COMMAND: assess_work, CORRECT_COMMAND: correct_work}


def main() -> int:
    arguments = parse_arguments()
    sys.stdout.reconfigure(line_buffering=True)  # the human reads the log of a job that is still running
    try:
        return enqueue_works(arguments) if arguments.command == ENQUEUE_COMMAND else run_job(arguments)
    except WrongUsage as error:
        print(f"assess-work {arguments.command}: {error}", file=sys.stderr)
        return 2
    except (*JOB_FAULTS, AnswerInterrupted, InvalidDelegation) as error:
        print(f"assess-work {arguments.command}: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
