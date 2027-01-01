#!/usr/bin/env -S python3 -IB
"""Executes the answer of the human on an open work package of a roadmap. It starts no model.

Usage: answer-work.py <project>/<number> <answer> [--words-file <file>|-] [--projects <registry.json>]
                      [--conclude-program <plugin>@<marketplace>:<path>]

`work-state.py` prints the answers that each work package admits. In the state `to-use`:

  works        the result works. The requirements that wait for the proof of the human become satisfied, the epic is
               concluded, the Requests that the record closes are closed, and the record leaves the roadmap
  not-working  the result does not work, and --words-file says why: a correction follows

and in the state `decide`:

  retry        the phase that stopped begins again. --words-file can hold words for its conversation
  accept       the work goes on as it is, with a change request for every rejected requirement
  stop         the record leaves the roadmap, and the epic is concluded. Requests and requirements stay as they are

accept and stop also conclude the tasks that are still open.

--words-file holds the words of the human in UTF-8, `-` is the standard input. --projects is the registry of the projects,
as in work-state.py. --conclude-program is the program of the installed plugin of the tasks that concludes a task
(task_conclusion.py): an answer that concludes one needs it.

Every project receives one commit, with its push, and the one of the roadmap is the last. The output is an object:

  work_package, answer
  commits               [{"project", "commit"}], in their order
  push_failures         [{"project", "reason"}]
  conclusions           [{"task", "lines"}]: what the program has printed, with what stays open in the task
  change_requests       ["<project>/<path>"], those of accept
  definition_documents  the links of the record to its Definition Documents. Their format asks to remove them at the end of
                        the work, after their target has moved to the other objects: nobody does it here

Exit: 0 executed · 1 a fault after the first change: the same command, repeated, resumes from the missing step · 2 refused,
or wrong usage: no file has changed · 3 executed, and a push failed: the commit leaves with the next push of that project.
With 1 and 2 the reason is on stderr, in Italian. With 2 there is no output.
"""

import argparse
import json
import signal
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I leaves out the folder of the script

from answer_texts import ANSWER_LABELS, STATE_LABELS  # noqa: E402
from installed_program import InstalledProgram  # noqa: E402
from package_states import NOT_WORKING_ANSWER, RETRY_ANSWER, OpenRecord, RecordReader  # noqa: E402
from project_files import FileReader, Project, find_registry, load_projects  # noqa: E402
from work_answer import AnswerInterrupted, AnswerRefused, AnswerReport, WorkAnswer  # noqa: E402
from work_package import PACKAGE_NAME, InvalidWorkPackage  # noqa: E402

STANDARD_INPUT = "-"


def parse_arguments() -> argparse.Namespace:
    argument_parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    argument_parser.add_argument("package_name", metavar="work-package")
    argument_parser.add_argument("answer", choices=list(ANSWER_LABELS))
    argument_parser.add_argument("--words-file", metavar="FILE")
    argument_parser.add_argument("--projects", metavar="REGISTRY")
    argument_parser.add_argument("--conclude-program", type=InstalledProgram, metavar="PROGRAM")
    return argument_parser.parse_args()


def read_words(arguments: argparse.Namespace) -> str:
    """The words of the human; empty when the answer has none."""
    if arguments.words_file is None:
        human_words = ""
    else:
        try:
            words_bytes = (sys.stdin.buffer.read() if arguments.words_file == STANDARD_INPUT
                           else Path(arguments.words_file).read_bytes())
            human_words = words_bytes.decode("utf-8").strip()
        except (OSError, UnicodeDecodeError) as error:
            raise AnswerRefused(f"le parole dell'umano non si leggono: {error}") from None
    answer_label = ANSWER_LABELS[arguments.answer]
    if arguments.answer == NOT_WORKING_ANSWER and not human_words:
        raise AnswerRefused(f"la risposta «{answer_label}» richiede le parole dell'umano, con --words-file")
    if human_words and arguments.answer not in (NOT_WORKING_ANSWER, RETRY_ANSWER):
        raise AnswerRefused(f"la risposta «{answer_label}» non ammette parole")
    return human_words


def registered_projects(registry_path: str | None) -> list[Project]:
    try:
        return load_projects(find_registry(registry_path))
    except SystemExit as error:  # its exit code would say that a file has changed
        raise AnswerRefused(f"il registro dei progetti non si legge: {error}") from None


def answered_record(arguments: argparse.Namespace, loom_projects: list[Project]) -> OpenRecord:
    """The record, when its state admits the answer."""
    name_parts = PACKAGE_NAME.fullmatch(arguments.package_name)
    if name_parts is None:
        raise AnswerRefused("il nome di un work package è <progetto della roadmap>/<numero>")
    if name_parts[1] not in {loom_project.project_name for loom_project in loom_projects}:
        raise AnswerRefused(f"il progetto {name_parts[1]} non è nel registro")
    try:
        found_record = RecordReader(loom_projects, FileReader()).named_record(*name_parts.groups())
    except InvalidWorkPackage as error:
        raise AnswerRefused(f"lo stato di {arguments.package_name} non si ricava: {error}") from None
    if arguments.answer not in found_record.answers:
        admitted_labels = ", ".join(f"«{ANSWER_LABELS[answer]}»" for answer in found_record.answers) or "nessuna"
        raise AnswerRefused(f"{arguments.package_name} è «{STATE_LABELS[found_record.state]}», e non ammette "
                            f"«{ANSWER_LABELS[arguments.answer]}». Risposte ammesse: {admitted_labels}")
    return found_record


def print_report(report: AnswerReport) -> None:
    print(json.dumps(report.as_json(), ensure_ascii=False, indent=1))


def run_command() -> int:
    arguments = parse_arguments()
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    # as an exception, the signal still lets a file without its commit come back
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    work_answer = None
    try:
        human_words = read_words(arguments)
        loom_projects = registered_projects(arguments.projects)
        work_answer = WorkAnswer(answered_record(arguments, loom_projects), arguments.answer, human_words, loom_projects,
                                 arguments.conclude_program)
        report = work_answer.execute()
    except AnswerRefused as error:
        print(error, file=sys.stderr)
        return 2
    except AnswerInterrupted as error:
        print_report(work_answer.report)
        print(f"la risposta si è interrotta, e riprende quando viene ripetuta: {error}", file=sys.stderr)
        return 1
    print_report(report)
    return 3 if report.push_failures else 0


if __name__ == "__main__":
    sys.exit(run_command())
