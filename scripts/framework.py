#!/usr/bin/env -S python3 -IB
"""Prints the enabled types of object of architecture/, from togaf-framework.json of this plugin.

Usage:
  framework.py types          the enabled types, with their path, when to use each and when not
  framework.py format <type>  one enabled type: its definition, its transitions and its format
  framework.py index          the index that the SessionStart hook injects: hooks/index.md, with one row for every
                              enabled type and the line of the project with the common objects, when there is one

A transition is printed only when both ends are enabled. A part of an enabled object, like the gap analysis in its
document, counts as enabled, and its transitions are printed with the object that contains it.

Exit: 0 printed · 1 the type is unknown or not enabled, and stderr says what to use instead · 2 wrong usage.
"""

import argparse
import json
import sys
from pathlib import Path

PLUGIN_FOLDER = Path(__file__).resolve().parent.parent
FRAMEWORK_FILE = PLUGIN_FOLDER / "togaf-framework.json"
INDEX_FILE = PLUGIN_FOLDER / "hooks" / "index.md"

sys.path.insert(0, str(PLUGIN_FOLDER / "scripts"))  # with -I the folder of the script is not in the path
from shared_project import SharedProject, find_shared_project  # noqa: E402


class Framework:
    def __init__(self, framework_data: dict):
        self.object_types = {object_type["typeId"]: object_type for object_type in framework_data["objects"]}
        self.party_labels = {party["partyId"]: party["shortLabel"] for party in framework_data["outsideParties"]}
        self.all_transitions = framework_data["transitions"]

    def enabled_types(self) -> list[dict]:
        return [object_type for object_type in self.object_types.values() if object_type["isEnabled"]]

    def container_of(self, end_id: str) -> str:
        return self.object_types.get(end_id, {}).get("partOf", end_id)

    def is_visible(self, end_id: str) -> bool:
        return end_id in self.party_labels or self.object_types[self.container_of(end_id)]["isEnabled"]

    def visible_transitions(self) -> list[dict]:
        return [
            transition
            for transition in self.all_transitions
            if self.is_visible(transition["fromId"]) and self.is_visible(transition["toId"])
        ]

    def label_of(self, end_id: str) -> str:
        return self.party_labels.get(end_id) or self.object_types[end_id]["shortLabel"]


def load_framework() -> Framework:
    return Framework(json.loads(FRAMEWORK_FILE.read_text(encoding="utf-8")))


def print_types(framework: Framework) -> None:
    for object_type in framework.enabled_types():
        print(f"- `{object_type['typeId']}` · `architecture/{object_type['objectPath']}` · {object_type['indexSummary']}")
        print(f"  - si usa quando {object_type['useWhen']}")
        print(f"  - non si usa quando {object_type['avoidWhen']}")


def transition_lines(framework: Framework, type_id: str, own_end: str, other_end: str) -> list[str]:
    printed_lines = []
    for transition in framework.visible_transitions():
        own_id, other_id = transition[own_end], transition[other_end]
        is_internal = own_id != other_id and framework.container_of(other_id) == type_id
        if framework.container_of(own_id) == type_id and not is_internal:
            part_note = f" (dalla parte «{framework.label_of(own_id)}»)" if own_id != type_id else ""
            printed_lines.append(f"- {framework.label_of(other_id)}{part_note}: {transition['whatHappens']}")
    return printed_lines


def print_format(framework: Framework, object_type: dict) -> None:
    type_id = object_type["typeId"]
    print(f"# {object_type['togafName']} — `{type_id}`\n")
    print(f"In TOGAF: {object_type['typeDefinition']} ({object_type['togafSource'] or 'nessuna fonte'}).\n")
    print(f"- **si usa quando** {object_type['useWhen']}")
    print(f"- **non si usa quando** {object_type['avoidWhen']}")
    print(f"- **fine**: {object_type['endsWhen']}")
    for section_title, own_end, other_end in (("Deriva da", "toId", "fromId"), ("Genera o aggiorna", "fromId", "toId")):
        printed_lines = transition_lines(framework, type_id, own_end, other_end)
        if printed_lines:
            print(f"\n## {section_title}\n")
            print("\n".join(printed_lines))
    print("\n## Il formato\n")
    if "formatPath" in object_type:
        print((PLUGIN_FOLDER / object_type["formatPath"]).read_text(encoding="utf-8"), end="")
    else:
        print(f"Il formato si trova nella skill `{object_type['formatSkill']}`, che scrive il file.")


def shared_project_line(shared_project: SharedProject | None) -> str:
    if not shared_project:
        return ""
    return (
        f"Gli oggetti che riguardano più progetti si trovano nel progetto `{shared_project.project_name}`, "
        f"in `{shared_project.architecture_folder.as_posix()}/`."
    )


def print_index(framework: Framework, shared_project: SharedProject | None) -> None:
    type_rows = [f"| `{row['objectPath']}` | {row['indexSummary']} |" for row in framework.enabled_types()]
    index_text = INDEX_FILE.read_text(encoding="utf-8")
    index_text = index_text.replace("{{OBJECT_TYPES}}", "\n".join(type_rows))
    print(index_text.replace("{{SHARED_PROJECT}}", shared_project_line(shared_project)).rstrip())


def refuse_type(framework: Framework, type_id: str) -> int:
    if type_id in framework.object_types:
        print(f"{type_id} is not enabled, use instead: {framework.object_types[type_id]['insteadUse']}", file=sys.stderr)
    else:
        enabled_ids = ", ".join(object_type["typeId"] for object_type in framework.enabled_types())
        print(f"unknown type {type_id}. Enabled types: {enabled_ids}", file=sys.stderr)
    return 1


def parse_arguments() -> argparse.Namespace:
    argument_parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = argument_parser.add_subparsers(dest="command_name", required=True)
    commands.add_parser("types")
    commands.add_parser("format").add_argument("type_id", metavar="type")
    commands.add_parser("index")
    return argument_parser.parse_args()


def main() -> int:
    for output_stream in (sys.stdout, sys.stderr):
        output_stream.reconfigure(encoding="utf-8")  # on Windows a pipe has the encoding of the console
    arguments, framework = parse_arguments(), load_framework()
    if arguments.command_name == "types":
        print_types(framework)
        return 0
    if arguments.command_name == "index":
        print_index(framework, find_shared_project())
        return 0
    object_type = framework.object_types.get(arguments.type_id)
    if not object_type or not object_type["isEnabled"]:
        return refuse_type(framework, arguments.type_id)
    print_format(framework, object_type)
    return 0


if __name__ == "__main__":
    sys.exit(main())
