#!/usr/bin/env -S python3 -IB
"""Assesses a work package whose tasks are all concluded: a conversation that has not done the work proves every requirement.

Usage:
  assess-work.py assess --projects <registry.json> [--user-file <file>] [--previous-run <id>] <work package>

<work package> is `<project of the roadmap>/<number of the work package>`. --projects is the registry, a JSON file with the
key `projects`, id -> root. --user-file holds the model and the effort that the user chose for the activity
`work-assessment`. --previous-run is an execution on the same work, whose report could not be written in the projects.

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

Exit codes: 0 the job worked, whatever the outcome · 1 a fault of the conversation, of git or of a file, which counts as a
failed Assessment · 2 wrong usage · 143 stopped by SIGTERM, which writes nothing.
"""

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I leaves out the folder of the script

from assessment_run import JOB_FAULTS, AssessmentRun  # noqa: E402
from delegation import InvalidDelegation, load_projects  # noqa: E402
from job_processes import JOB_ID_VARIABLE, end_job_processes, exit_on_stop_signal  # noqa: E402
from job_queue import WrongUsage, absolute_path  # noqa: E402

RUN_FOLDER_VARIABLE = "LOOM_SHUTTLE_RUN_DIR"
PREVIOUS_RUN_OPTION = "--previous-run"


def assess_work(arguments: argparse.Namespace) -> int:
    given_folder, job_id = os.environ.get(RUN_FOLDER_VARIABLE), os.environ.get(JOB_ID_VARIABLE)
    if not given_folder or not job_id:
        raise WrongUsage("assess is a job of the shuttle")
    run_folder = Path(given_folder).resolve()
    previous_run = run_folder.parent / arguments.previous_run if arguments.previous_run else None
    if previous_run and not previous_run.is_dir():
        raise WrongUsage(f"no execution {arguments.previous_run}")
    exit_on_stop_signal()
    assessment_run = AssessmentRun(arguments.package_name, load_projects(arguments.projects), arguments.user_file,
                                   run_folder, previous_run)
    try:
        print(assessment_run.execute())
    finally:
        end_job_processes(job_id)  # the commands that the conversation left in the background
    return 0


def execution_id(id_text: str) -> str:
    if Path(id_text).name != id_text:
        raise argparse.ArgumentTypeError(f"not the id of an execution: {id_text}")
    return id_text


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    assess_parser = commands.add_parser("assess")
    assess_parser.add_argument("--projects", type=absolute_path, required=True, metavar="REGISTRY")
    assess_parser.add_argument("--user-file", type=absolute_path, metavar="FILE",
                               help="the model and the effort that the user chose for the activity")
    assess_parser.add_argument(PREVIOUS_RUN_OPTION, type=execution_id, metavar="ID")
    assess_parser.add_argument("package_name", metavar="work-package",
                               help="<project of the roadmap>/<number of the work package>")
    return parser.parse_args()


COMMANDS = {"assess": assess_work}


def main() -> int:
    arguments = parse_arguments()
    sys.stdout.reconfigure(line_buffering=True)  # the human reads the log of a job that is still running
    try:
        return COMMANDS[arguments.command](arguments)
    except WrongUsage as error:
        print(f"assess-work {arguments.command}: {error}", file=sys.stderr)
        return 2
    except (*JOB_FAULTS, InvalidDelegation) as error:
        print(f"assess-work {arguments.command}: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
