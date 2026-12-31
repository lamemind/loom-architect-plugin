#!/usr/bin/env -S python3 -IB
"""Prints in JSON what waits for the human in every project of the registry. It starts no model
and changes no file.

Usage: awaiting-human.py [--projects <registry.json>] [--shuttle-home <folder>]

--projects is the registry, a JSON file with the key `projects`, id -> root; without it the registry is found by its name
in the folder of Claude Code. --shuttle-home is the folder of the shuttle: without it, $LOOM_SHUTTLE_HOME, else the
folder `shuttle` next to the registry, which is missing on a PC without the shuttle.

The output is `{"entries": [...], "unreadable": [...]}`. Every entry has these fields, null when the object has no value:

  kind             task-question, change-request, request, open-question, draft or kill-switch
  project          the id in the registry; null for the kill switch
  path             the file, from the root of the project; absolute for the kill switch
  object_id        T5, RQ2, OQ7, or the id of the object
  question_id      the id of the question inside its task, as D1: two chats of a task can have the same one. Null for the
                   outcome of a preparation
  question         what the human is asked: the question, the title of the object, the words of a Request, or the reason
                   in the kill switch. A draft waits for its approval. The outcome of a preparation is the command that
                   starts the work, or why the preparation stopped
  recommendation   the one of the question, the outcome and the summary of a proposal, or the default of an open question
  blocks           what stops until the human answers. For a draft and an open question, the open work
                   packages that name them
  stops_work       true for the question of a task, a blocking change request, a draft or an open question that an open
                   work package names, and the kill switch
  moment           the moment of a proposal, as the triage wrote it
  waiting_since    an instant with its offset: the question, the last proposal, the date of the object, or the kill switch
  chat             the id of the chat to resume

An entry is left out while its answer is in the queue or running, while its chat, or the one that manages the chat of a
question, is in a turn, and when a question waits for a blocking change request that is itself in the list
(awaiting_exclusions.py). A Vision in draft with the section `## I punti` is left out until the folder
architecture/views/<slug>/ holds its page, an .html file: before that the human has nothing to approve.

A work package that is still open, and whose preparation has ended, has an entry on its epic, or on its only task, when the
work can start or the preparation stopped (awaiting_preparations.py). It stops no work.

The order is: what stops a work, then the moment `now`, then `before-launch`, then the rest, and in each group the entry
that has waited longest comes first.

`unreadable` lists what could not be read, `{"path", "reason"}`: with an element there, `entries` can be incomplete.

Exit: 0 list printed, also an incomplete one · 1 the registry cannot be read · 2 wrong usage
"""

import argparse
import json
import os
import sys
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I leaves out the folder of the script

from awaiting_entries import AwaitingEntry, kill_switch_entries, project_entries  # noqa: E402
from awaiting_exclusions import AnsweringState  # noqa: E402
from awaiting_order import ordered_entries  # noqa: E402
from awaiting_preparations import AwaitingPreparations  # noqa: E402
from job_queue import absolute_path  # noqa: E402
from project_files import FileReader, Project, find_registry, load_projects  # noqa: E402

SHUTTLE_FOLDER_NAME = "shuttle"


def parse_arguments() -> argparse.Namespace:
    argument_parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    argument_parser.add_argument("--projects", metavar="REGISTRY")
    argument_parser.add_argument("--shuttle-home", type=absolute_path, default=os.environ.get("LOOM_SHUTTLE_HOME") or None)
    return argument_parser.parse_args()


def find_shuttle_home(given_home: Path | None, registry_path: Path, file_reader: FileReader) -> Path:
    if given_home and not given_home.is_dir():
        file_reader.report(given_home, "the folder of the shuttle does not exist")
    return given_home or registry_path.parent / SHUTTLE_FOLDER_NAME


def collect_entries(loom_projects: list[Project], shuttle_home: Path, file_reader: FileReader) -> list[AwaitingEntry]:
    answering_state = AnsweringState(loom_projects, shuttle_home, file_reader)
    found_entries = [entry for loom_project in loom_projects for entry in project_entries(loom_project, file_reader)]
    preparations = AwaitingPreparations(loom_projects, answering_state, found_entries, file_reader)
    waiting_entries = [*answering_state.still_waiting(found_entries), *preparations.entries(),
                       *kill_switch_entries(shuttle_home, file_reader)]
    return ordered_entries(waiting_entries, loom_projects, file_reader)


def run_command() -> None:
    command_arguments = parse_arguments()
    registry_path = find_registry(command_arguments.projects)
    loom_projects = load_projects(registry_path)
    file_reader = FileReader()
    shuttle_home = find_shuttle_home(command_arguments.shuttle_home, registry_path, file_reader)
    found_entries = collect_entries(loom_projects, shuttle_home, file_reader)
    awaiting_list = {"entries": [asdict(entry) for entry in found_entries], "unreadable": file_reader.unreadable_files()}
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(awaiting_list, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    run_command()
