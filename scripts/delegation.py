"""The delegation of the triage: the case types, the rows with a threshold and the decision on a solution.

The format of the file and the rule of the decision are in the header of check-delegation.py, the command that a human
runs on it.
"""

import json
import re
from collections.abc import Sequence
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


def load_projects(registry_path: Path) -> dict[str, str]:
    """The root of every project of the registry, by id."""
    try:
        return dict(json.loads(registry_path.read_text(encoding="utf-8"))["projects"])
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise InvalidDelegation(f"the registry of the projects is not readable: {error!r}") from None


def read_delegation_lines(delegation_path: Path) -> list[str]:
    try:
        return delegation_path.read_text(encoding="utf-8").splitlines()
    except (OSError, ValueError) as error:
        raise InvalidDelegation(f"the delegation is not readable: {error}") from None


def load_case_types(delegation_path: Path) -> tuple[tuple[str, ...], str]:
    """The case types and the section that describes them, which is all that a triage may know of the delegation."""
    file_lines = read_delegation_lines(delegation_path)
    case_types = parse_case_types(read_table(file_lines, CASE_TYPES_HEADER))
    heading_indexes = [index for index, line in enumerate(file_lines) if line.startswith("## ")]
    table_index = next(index for index, line in enumerate(file_lines) if split_cells(line) == CASE_TYPES_HEADER)
    section_start = max((index for index in heading_indexes if index < table_index), default=0)
    section_end = min((index for index in heading_indexes if index > table_index), default=len(file_lines))
    section_lines = file_lines[section_start:section_end]
    # Without a heading between the two tables the section would show the thresholds to the triage.
    if any(split_cells(line) == DELEGATION_HEADER for line in section_lines):
        raise InvalidDelegation("the case types and the thresholds are in the same section")
    return case_types, "\n".join(section_lines).strip()


def load_delegation(delegation_path: Path, project_ids: set[str]) -> Delegation:
    file_lines = read_delegation_lines(delegation_path)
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


def refusal_reason(
    row: DelegationRow | None, outcome: str, confidence: Decimal, reserved_actions: Sequence[str]
) -> str:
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
