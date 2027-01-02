#!/usr/bin/env -S python3 -IB
"""Assesses a work package whose tasks are all concluded, and corrects one that was rejected, without the human.

Usage:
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

Exit codes: 0 the job worked, whatever the outcome · 1 a fault of the conversation, of git or of a file, which counts as a
failed job · 2 wrong usage · 143 stopped by SIGTERM, which writes nothing in the projects.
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
from job_processes import JOB_ID_VARIABLE, end_job_processes, exit_on_stop_signal  # noqa: E402
from job_queue import WrongUsage, absolute_path, project_path  # noqa: E402
from work_executions import ASSESS_COMMAND, CORRECT_COMMAND  # noqa: E402

RUN_FOLDER_VARIABLE = "LOOM_SHUTTLE_RUN_DIR"


def assess_work(arguments: argparse.Namespace, run_folder: Path, previous_run: Path | None) -> str:
    return AssessmentRun(arguments.package_name, load_projects(arguments.projects), arguments.user_file, run_folder,
                         previous_run).execute()


def correct_work(arguments: argparse.Namespace, run_folder: Path, previous_run: Path | None) -> str:
    options = DeliveryOptions(arguments.projects, arguments.project_settings, arguments.orchestrator_states, arguments.user_file)
    return CorrectionRun(arguments.package_name, load_projects(arguments.projects), options, run_folder, previous_run).execute()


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
    commands.add_parser(ASSESS_COMMAND, parents=[shared_arguments, job_arguments])
    commands.add_parser(CORRECT_COMMAND, parents=[shared_arguments, correction_arguments, job_arguments])
    return parser.parse_args()


JOBS = {ASSESS_COMMAND: assess_work, CORRECT_COMMAND: correct_work}


def main() -> int:
    arguments = parse_arguments()
    sys.stdout.reconfigure(line_buffering=True)  # the human reads the log of a job that is still running
    try:
        return run_job(arguments)
    except WrongUsage as error:
        print(f"assess-work {arguments.command}: {error}", file=sys.stderr)
        return 2
    except (*JOB_FAULTS, InvalidDelegation) as error:
        print(f"assess-work {arguments.command}: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
