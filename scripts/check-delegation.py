#!/usr/bin/env -S python3 -I
"""Tells whether the delegation lets the triage apply a solution without the human.

Usage:
  check-delegation.py validate <delegation-file> --projects <registry.json>
  check-delegation.py decide <delegation-file> --projects <registry.json> --project <id> --case-type <type>
                      --outcome <outcome> --confidence <number> [--reserved-action <id>]...

The delegation is a markdown file with two tables, recognized by their header:

  | Case type | Condition |                          the closed list of the case types
  | Case type | Territory | Outcomes | Threshold |   what the triage applies without the human

Territory is `all` or `project:<id>`, with an id of the registry, a JSON file with the key `projects`. Outcomes is a
list separated by commas. Threshold is a number from 0 to 1, and a row without a threshold delegates nothing. Between
two rows of the same case type the one of the project prevails over `all`, so a row of a project without a threshold
excludes that project from the delegation.

`decide` compares values and interprets nothing. The solution is delegated when it has no action reserved to the human,
the row that prevails has a threshold and names the outcome, and the confidence is greater than the threshold.

Output: one line, `delegated: <row>`, `not delegated: <reason>` or `valid: <summary>`; the errors are on stderr.
Exit: 0 delegated, or valid · 1 not delegated · 2 wrong usage, or a delegation file that is not valid. A file with one
wrong row delegates nothing: the human sees the error, and the solutions wait for them.
"""

import argparse
import json
import re
import sys
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

CASE_TYPES_HEADER = ["Case type", "Condition"]
DELEGATION_HEADER = ["Case type", "Territory", "Outcomes", "Threshold"]
KNOWN_OUTCOMES = ["archive", "architecture-object", "task", "correction"]
# The triage has no write permission without the human, and closing the request is the only outcome that needs none.
EXECUTABLE_OUTCOMES = ["archive"]
EVERY_PROJECT = "all"
PROJECT_PREFIX = "project:"
UNIT_NUMBER = re.compile(r"0(\.[0-9]+)?|1(\.0+)?")
CASE_TYPE_NAME = re.compile(r"[a-z]+(-[a-z]+)*")
UNESCAPED_PIPE = re.compile(r"(?<!\\)\|")


class InvalidDelegation(Exception):
    """The delegation file or the registry cannot be applied."""


@dataclass(frozen=True)
class DelegationRow:
    case_type: str
    territory: str
    outcomes: tuple[str, ...]
    threshold: Decimal | None

    def __str__(self) -> str:
        return f"| {self.case_type} | {self.territory} | {', '.join(self.outcomes)} | {self.threshold} |"


@dataclass(frozen=True)
class Delegation:
    case_types: tuple[str, ...]
    delegation_rows: tuple[DelegationRow, ...]

    def prevailing_row(self, case_type: str, project_id: str) -> DelegationRow | None:
        rows_by_territory = {row.territory: row for row in self.delegation_rows if row.case_type == case_type}
        return rows_by_territory.get(PROJECT_PREFIX + project_id) or rows_by_territory.get(EVERY_PROJECT)


def split_cells(table_line: str) -> list[str]:
    inner_text = table_line.strip().removeprefix("|").removesuffix("|")
    return [cell.strip().replace("`", "") for cell in UNESCAPED_PIPE.split(inner_text)]


def read_table(file_lines: list[str], table_header: list[str]) -> list[list[str]]:
    """The rows of the only table with that header."""
    header_text = f"| {' | '.join(table_header)} |"
    header_indexes = [
        index for index, line in enumerate(file_lines)
        if line.lstrip().startswith("|") and split_cells(line) == table_header
    ]
    if len(header_indexes) != 1:
        raise InvalidDelegation(f"expected one table {header_text}, found {len(header_indexes)}")
    table_rows = []
    for line in file_lines[header_indexes[0] + 2:]:
        if not line.lstrip().startswith("|"):
            break
        row_cells = split_cells(line)
        if len(row_cells) != len(table_header):
            raise InvalidDelegation(f"expected {len(table_header)} cells: {line.strip()}")
        table_rows.append(row_cells)
    return table_rows


def parse_unit_number(number_text: str) -> Decimal:
    if not UNIT_NUMBER.fullmatch(number_text):
        raise ValueError(f"«{number_text}» is not a number from 0 to 1 with a decimal point")
    return Decimal(number_text)


def parse_case_types(table_rows: list[list[str]]) -> tuple[str, ...]:
    case_types = [case_type for case_type, _ in table_rows]
    for case_type in case_types:
        if not CASE_TYPE_NAME.fullmatch(case_type):
            raise InvalidDelegation(f"«{case_type}» is not the name of a case type")
        if case_types.count(case_type) > 1:
            raise InvalidDelegation(f"the case type «{case_type}» is defined more than once")
    if not case_types:
        raise InvalidDelegation("the list of the case types is empty")
    return tuple(case_types)


def check_territory(territory: str, project_ids: set[str]) -> None:
    if territory == EVERY_PROJECT:
        return
    if not territory.startswith(PROJECT_PREFIX):
        raise InvalidDelegation(f"the territory «{territory}» is neither `all` nor `project:<id>`")
    # A mistyped id would silently cancel the exclusion of a project, and the row `all` would apply to it.
    if territory.removeprefix(PROJECT_PREFIX) not in project_ids:
        raise InvalidDelegation(f"the project of the territory «{territory}» is not in the registry")


def parse_outcomes(outcomes_text: str) -> tuple[str, ...]:
    outcomes = tuple(outcome.strip() for outcome in outcomes_text.split(",")) if outcomes_text else ()
    for outcome in outcomes:
        if outcome not in KNOWN_OUTCOMES:
            raise InvalidDelegation(f"«{outcome}» is not an outcome: {', '.join(KNOWN_OUTCOMES)}")
        if outcome not in EXECUTABLE_OUTCOMES:
            raise InvalidDelegation(f"the triage does not execute the outcome «{outcome}» without the human")
    return outcomes


def parse_delegation_row(row_cells: list[str], case_types: tuple[str, ...], project_ids: set[str]) -> DelegationRow:
    case_type, territory, outcomes_text, threshold_text = row_cells
    if case_type not in case_types:
        raise InvalidDelegation(f"the case type «{case_type}» is not in the list of the case types")
    check_territory(territory, project_ids)
    outcomes = parse_outcomes(outcomes_text)
    try:
        threshold = parse_unit_number(threshold_text) if threshold_text else None
    except ValueError as error:
        raise InvalidDelegation(f"threshold of «{case_type}», {territory}: {error}") from None
    if threshold is not None and not outcomes:
        raise InvalidDelegation(f"«{case_type}», {territory}: a threshold without an outcome")
    return DelegationRow(case_type, territory, outcomes, threshold)


def load_project_ids(registry_path: Path) -> set[str]:
    try:
        return set(json.loads(registry_path.read_text(encoding="utf-8"))["projects"])
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise InvalidDelegation(f"the registry of the projects is not readable: {error!r}") from None


def load_delegation(delegation_path: Path, project_ids: set[str]) -> Delegation:
    try:
        file_lines = delegation_path.read_text(encoding="utf-8").splitlines()
    except (OSError, ValueError) as error:
        raise InvalidDelegation(f"the delegation is not readable: {error}") from None
    case_types = parse_case_types(read_table(file_lines, CASE_TYPES_HEADER))
    delegation_rows = tuple(
        parse_delegation_row(row_cells, case_types, project_ids)
        for row_cells in read_table(file_lines, DELEGATION_HEADER)
    )
    row_keys = [(row.case_type, row.territory) for row in delegation_rows]
    for case_type, territory in row_keys:
        if row_keys.count((case_type, territory)) > 1:
            raise InvalidDelegation(f"more than one row for «{case_type}», {territory}")
    return Delegation(case_types, delegation_rows)


def refusal_reason(row: DelegationRow | None, outcome: str, confidence: Decimal, reserved_actions: list[str]) -> str:
    """Why the solution waits for the human; empty when the delegation covers it."""
    if reserved_actions:
        return f"the solution has actions reserved to the human: {', '.join(reserved_actions)}"
    if row is None:
        return "no row for this case type and this project"
    if row.threshold is None:
        return f"the row of «{row.case_type}», {row.territory} has no threshold"
    if outcome not in row.outcomes:
        return f"the row of «{row.case_type}», {row.territory} does not name the outcome {outcome}"
    if confidence <= row.threshold:
        return f"the confidence {confidence} is not greater than the threshold {row.threshold}"
    return ""


def confidence_argument(number_text: str) -> Decimal:
    try:
        return parse_unit_number(number_text)
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from None


def parse_arguments() -> argparse.Namespace:
    shared_arguments = argparse.ArgumentParser(add_help=False)
    shared_arguments.add_argument("delegation_file", type=Path)
    shared_arguments.add_argument("--projects", type=Path, required=True, metavar="REGISTRY")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("validate", parents=[shared_arguments])
    decide_parser = commands.add_parser("decide", parents=[shared_arguments])
    decide_parser.add_argument("--project", required=True, dest="project_id")
    decide_parser.add_argument("--case-type", required=True)
    decide_parser.add_argument("--outcome", required=True, choices=KNOWN_OUTCOMES)
    decide_parser.add_argument("--confidence", required=True, type=confidence_argument)
    decide_parser.add_argument("--reserved-action", action="append", default=[], dest="reserved_actions")
    return parser.parse_args()


def run_command(arguments: argparse.Namespace) -> int:
    project_ids = load_project_ids(arguments.projects)
    delegation = load_delegation(arguments.delegation_file, project_ids)
    if arguments.command == "validate":
        delegated_count = sum(row.threshold is not None for row in delegation.delegation_rows)
        print(f"valid: {len(delegation.case_types)} case types, {delegated_count} rows with a threshold")
        return 0
    if arguments.project_id not in project_ids:
        raise InvalidDelegation(f"the project «{arguments.project_id}» is not in the registry")
    if arguments.case_type not in delegation.case_types:
        raise InvalidDelegation(f"the case type «{arguments.case_type}» is not in the list of the case types")
    row = delegation.prevailing_row(arguments.case_type, arguments.project_id)
    reason = refusal_reason(row, arguments.outcome, arguments.confidence, arguments.reserved_actions)
    print(f"not delegated: {reason}" if reason else f"delegated: {row}")
    return 1 if reason else 0


if __name__ == "__main__":
    try:
        sys.exit(run_command(parse_arguments()))
    except InvalidDelegation as error:
        print(f"check-delegation: {error}", file=sys.stderr)
        sys.exit(2)
