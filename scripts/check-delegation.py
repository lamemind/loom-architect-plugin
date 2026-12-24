#!/usr/bin/env -S python3 -IB
"""Tells whether the delegation lets the triage apply a solution without the human.

Usage:
  check-delegation.py validate <delegation-file> --projects <registry.json>
  check-delegation.py decide <delegation-file> --projects <registry.json> --project <id> --outcome <outcome>
                      [--blocking] [--reserved-action <id>]...

The delegation is a markdown file with two tables, recognized by their header:

  | Case type | Condition |    the closed list of the case types
  | Territory | Outcomes |     what the triage applies without the human

Territory is `all` or `project:<id>`, with an id of the registry, a JSON file with the key `projects`, and has one row
at most. Outcomes is a list separated by commas, of `archive`, `correction` and `architecture-object`. The row of a
project prevails over `all`, so a row of a project without outcomes excludes that project from the delegation.

`decide` compares values and interprets nothing. The solution is delegated when it has no action reserved to the human,
the change request is not blocking, and the row that prevails names the outcome. The case type and the confidence stay
in the change request, and decide nothing.

Output: one line, `delegated: <row>`, `not delegated: <reason>` or `valid: <summary>`; the errors are on stderr.
Exit: 0 delegated, or valid · 1 not delegated · 2 wrong usage, or a delegation file that is not valid. A file with one
wrong row delegates nothing: the human sees the error, and the solutions wait for them.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I leaves out the folder of the script

from delegation import (  # noqa: E402
    KNOWN_OUTCOMES, InvalidDelegation, load_delegation, load_projects, refusal_reason,
)


def parse_arguments() -> argparse.Namespace:
    shared_arguments = argparse.ArgumentParser(add_help=False)
    shared_arguments.add_argument("delegation_file", type=Path)
    shared_arguments.add_argument("--projects", type=Path, required=True, metavar="REGISTRY")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("validate", parents=[shared_arguments])
    decide_parser = commands.add_parser("decide", parents=[shared_arguments])
    decide_parser.add_argument("--project", required=True, dest="project_id")
    decide_parser.add_argument("--outcome", required=True, choices=KNOWN_OUTCOMES)
    decide_parser.add_argument("--blocking", action="store_true", dest="is_blocking")
    decide_parser.add_argument("--reserved-action", action="append", default=[], dest="reserved_actions")
    return parser.parse_args()


def run_command(arguments: argparse.Namespace) -> int:
    project_ids = set(load_projects(arguments.projects))
    delegation = load_delegation(arguments.delegation_file, project_ids)
    if arguments.command == "validate":
        delegating_count = sum(bool(row.outcomes) for row in delegation.delegation_rows)
        print(f"valid: {len(delegation.case_types)} case types, {delegating_count} rows with outcomes, "
              f"{len(delegation.delegation_rows) - delegating_count} without")
        return 0
    if arguments.project_id not in project_ids:
        raise InvalidDelegation(f"the project «{arguments.project_id}» is not in the registry")
    row = delegation.prevailing_row(arguments.project_id)
    reason = refusal_reason(row, arguments.outcome, arguments.reserved_actions, arguments.is_blocking)
    print(f"not delegated: {reason}" if reason else f"delegated: {row}")
    return 1 if reason else 0


if __name__ == "__main__":
    try:
        sys.exit(run_command(parse_arguments()))
    except InvalidDelegation as error:
        print(f"check-delegation: {error}", file=sys.stderr)
        sys.exit(2)
