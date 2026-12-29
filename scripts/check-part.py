#!/usr/bin/env -S python3 -IB
"""Runs the tests of a part of an architecture, i.e. of what the human approves with one answer.

Usage: check-part.py --project <id> --vision AV<n> [--json] [--projects <registry.json>]

The part is described by `part.json` in `architecture/views/<slug>/` of the project of the Vision, where the slug is the
one of the file of the Vision, without `AV<n>-`. The tests are computed again at every run, without a model, and the
command changes no file:

  coverage      every open point that the part needs is excluded by a limit, and every requirement has a source and a
                verification
  truth-tables  every combination of the facts of `rules.json`, next to `part.json`, has one outcome
  comparison    the page, the requirements and the Definition Document name the same things

--projects is the registry, a JSON file with the key `projects`, id -> root; without it the registry is found by its name
in the folder of Claude Code.

For every test the command prints the outcome, the counts and every problem. With --json it prints an object:

  project, vision   the ones of the command
  folder            the folder of the part, from the root of the project
  isGreen           whether every test is green
  tests             for every test `id`, `label`, `outcome` (`green`, `red`, `not-planned`, which counts as green),
                    `outcomeLabel`, `counts` and `problems`
  part              the content of `part.json`

Exit: 0 every test is green · 1 a test is not · 2 wrong usage, or a file that the tests need is missing or malformed:
the reason is on the standard error, and nothing else is printed. A page, a Definition Document or a requirement that is
missing is a red test, because whoever designs the part must add it.
"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I leaves out the folder of the script

from delegation import InvalidDelegation  # noqa: E402
from part_comparison import comparison_test  # noqa: E402
from part_coverage import coverage_test  # noqa: E402
from part_files import ArchitecturePart, InvalidPart, load_part, registry_projects  # noqa: E402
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
    argument_parser.add_argument("--json", action="store_true", dest="prints_json")
    argument_parser.add_argument("--projects", metavar="REGISTRY")
    return argument_parser


def run_tests(architecture_part: ArchitecturePart) -> list[PartTest]:
    requirements = part_requirements(architecture_part)
    rules_data = read_rules(architecture_part)
    return [coverage_test(architecture_part, requirements), truth_tables_test(rules_data),
            comparison_test(architecture_part, requirements, rules_data)]


def print_report(architecture_part: ArchitecturePart, part_tests: list[PartTest], prints_json: bool) -> None:
    if not prints_json:
        print(f"{architecture_part.part_address} · {architecture_part.part_data['title']}",
              *(part_test.output_text() for part_test in part_tests), sep="\n")
        return
    vision_project = architecture_part.vision_project
    print(json.dumps({
        "project": vision_project.project_name,
        "vision": architecture_part.vision_id,
        "folder": architecture_part.folder_path.relative_to(vision_project.root_path).as_posix(),
        "isGreen": all(part_test.is_passed for part_test in part_tests),
        "tests": [part_test.output_fields() for part_test in part_tests],
        "part": architecture_part.part_data,
    }, ensure_ascii=False, indent=1))


def main() -> int:
    arguments = build_parser().parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        architecture_part = load_part(registry_projects(arguments.projects), arguments.project_id, arguments.vision_id)
        part_tests = run_tests(architecture_part)
    except UNUSABLE_FILES as error:
        print(f"check-part: {error}", file=sys.stderr)
        return 2
    print_report(architecture_part, part_tests, arguments.prints_json)
    return 0 if all(part_test.is_passed for part_test in part_tests) else 1


if __name__ == "__main__":
    sys.exit(main())
