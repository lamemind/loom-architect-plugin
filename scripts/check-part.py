#!/usr/bin/env -S python3 -IB
"""Runs the tests of a part of an architecture, i.e. of what the human approves with one answer.

Usage: check-part.py --project <id> --vision AV<n> [--read [--user-file <file>]] [--json] [--projects <registry.json>]

The part is described by `part.json` in `architecture/views/<slug>/` of the project of the Vision, where the slug is the
one of the file of the Vision, without `AV<n>-`. The first three tests are computed again at every run, without a model,
and without --read the command changes no file:

  coverage      every open point that the part needs is excluded by a limit, and every requirement has a source and a
                verification
  truth-tables  every combination of the facts of `rules.json`, next to `part.json`, has one outcome
  comparison    the page, the requirements and the Definition Document name the same things
  blind-reader  the last reading has no blocking point, and the text of the part is still the one that it judged

--read starts the blind reader (judgment/blind-reader-contract.md) when the last reading is missing or has judged another
text, and adds its reading to `reader-results.json`, next to `part.json`. The command ends with the reading, which takes
some minutes. A green reader does not start again. The command refuses to start it while another test is red, and when
the last reading has blocking points and neither the text of the part nor its list `delegated` changed after it.
--user-file holds the model and the effort that the user chose for the activity `blind-reader`.

--projects is the registry, a JSON file with the key `projects`, id -> root; without it the registry is found by its name
in the folder of Claude Code.

For every test the command prints the outcome, the counts and every problem. With --json it prints an object:

  project, vision   the ones of the command
  folder            the folder of the part, from the root of the project
  isGreen           whether every test is green
  tests             for every test `id`, `label`, `outcome` (`green`, `red`, `not-planned`, which counts as green,
                    and for the reader also `missing` and `stale`), `outcomeLabel`, `counts` and `problems`. The reader
                    has also `blocking` and `delegated`, the points of the last reading, `isStuck`, i.e. whether the last
                    two readings have blocking points that did not decrease, `digest`, the one of the text, and after a
                    new reading `spentTokens`
  part              the content of `part.json`

Exit: 0 every test is green · 1 a test is not, or --read was refused or failed, with the reason on the standard error · 2 wrong usage, or a file that the tests need is missing or malformed:
the reason is on the standard error, and nothing else is printed. A page, a Definition Document or a requirement that is
missing is a red test, because whoever designs the part must add it.
"""

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I leaves out the folder of the script

from activity_models import activity_setting  # noqa: E402
from conversation import ConversationError  # noqa: E402
from delegation import InvalidDelegation  # noqa: E402
from judgment_conversations import READER_ACTIVITY  # noqa: E402
from part_comparison import comparison_test  # noqa: E402
from part_coverage import coverage_test  # noqa: E402
from part_files import ArchitecturePart, InvalidPart, load_part, registry_projects  # noqa: E402
from part_reading import (  # noqa: E402
    judged_text, past_readings, reader_test, reading_refusal, record_reading, run_reading, text_digest,
)
from part_report import PartTest  # noqa: E402
from part_requirements import part_requirements  # noqa: E402
from repository_file import InvalidRequest  # noqa: E402
from truth_tables import read_rules, truth_tables_test  # noqa: E402
from work_package import InvalidWorkPackage  # noqa: E402

UNUSABLE_FILES = (InvalidPart, InvalidRequest, InvalidDelegation, InvalidWorkPackage, OSError, UnicodeDecodeError)


def vision_argument(given_id: str) -> str:
    if not re.fullmatch(r"AV[1-9]\d*", given_id):
        raise argparse.ArgumentTypeError(f"not the id of a Vision: {given_id}")
    return given_id


def build_parser() -> argparse.ArgumentParser:
    argument_parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    argument_parser.add_argument("--project", required=True, dest="project_id", metavar="ID")
    argument_parser.add_argument("--vision", required=True, dest="vision_id", type=vision_argument, metavar="AV<n>")
    argument_parser.add_argument("--read", action="store_true", dest="starts_reader")
    argument_parser.add_argument("--user-file", type=Path, metavar="FILE")
    argument_parser.add_argument("--json", action="store_true", dest="prints_json")
    argument_parser.add_argument("--projects", metavar="REGISTRY")
    return argument_parser


@dataclass(frozen=True)
class PartEvaluation:
    """A part as its files are at one moment, with the outcome of its tests."""
    architecture_part: ArchitecturePart
    read_text: str
    past_readings: list[dict]
    mechanical_tests: list[PartTest]
    reader_state: PartTest

    @property
    def part_tests(self) -> list[PartTest]:
        return [*self.mechanical_tests, self.reader_state]

    @property
    def is_green(self) -> bool:
        return all(part_test.is_passed for part_test in self.part_tests)


def evaluate_part(arguments: argparse.Namespace, spent_tokens: int | None = None) -> PartEvaluation:
    architecture_part = load_part(registry_projects(arguments.projects), arguments.project_id, arguments.vision_id)
    requirements = part_requirements(architecture_part)
    rules_data = read_rules(architecture_part)
    mechanical_tests = [coverage_test(architecture_part, requirements), truth_tables_test(rules_data),
                        comparison_test(architecture_part, requirements, rules_data)]
    read_text = judged_text(architecture_part, requirements, rules_data)
    readings = past_readings(architecture_part)
    reader_state = reader_test(readings, text_digest(read_text), spent_tokens)
    return PartEvaluation(architecture_part, read_text, readings, mechanical_tests, reader_state)


def evaluation_after_reading(evaluation: PartEvaluation, arguments: argparse.Namespace) -> PartEvaluation:
    """The part after a new reading, or as it is when the last reading is green; ConversationError without a reading."""
    architecture_part = evaluation.architecture_part
    if refusal := reading_refusal(architecture_part, evaluation.mechanical_tests, evaluation.reader_state,
                                  evaluation.past_readings):
        raise ConversationError(refusal)
    if evaluation.reader_state.is_passed:
        return evaluation
    reading, spent_tokens = run_reading(architecture_part, evaluation.read_text,
                                        activity_setting(READER_ACTIVITY, arguments.user_file))
    record_reading(architecture_part, reading, evaluation.read_text)
    # the files can have changed during the reading
    return evaluate_part(arguments, spent_tokens)


def print_report(evaluation: PartEvaluation, prints_json: bool) -> None:
    architecture_part = evaluation.architecture_part
    if not prints_json:
        print(f"{architecture_part.part_address} · {architecture_part.part_data['title']}",
              *(part_test.output_text() for part_test in evaluation.part_tests), sep="\n")
        return
    vision_project = architecture_part.vision_project
    print(json.dumps({
        "project": vision_project.project_name,
        "vision": architecture_part.vision_id,
        "folder": architecture_part.folder_path.relative_to(vision_project.root_path).as_posix(),
        "isGreen": evaluation.is_green,
        "tests": [part_test.output_fields() for part_test in evaluation.part_tests],
        "part": architecture_part.part_data,
    }, ensure_ascii=False, indent=1))


def main() -> int:
    arguments = build_parser().parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    failure_text = ""
    try:
        evaluation = evaluate_part(arguments)
        if arguments.starts_reader:
            try:
                evaluation = evaluation_after_reading(evaluation, arguments)
            except ConversationError as error:
                failure_text = str(error)
    except UNUSABLE_FILES as error:
        print(f"check-part: {error}", file=sys.stderr)
        return 2
    print_report(evaluation, arguments.prints_json)
    if failure_text:
        print(f"check-part --read: {failure_text}", file=sys.stderr)
    return 0 if evaluation.is_green and not failure_text else 1


if __name__ == "__main__":
    sys.exit(main())
