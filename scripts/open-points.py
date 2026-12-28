#!/usr/bin/env -S python3 -IB
"""Prints in JSON the open points of the Visions of a project, or those that a Request needs. It only reads files.

Usage: open-points.py --project <id> [--request RQ<n>] [--projects <registry.json>]

A point is a row of the section `## I punti` of a Vision, and is open while its cell «Coperto da» is empty. A Vision
without the section has no points.

--project alone prints the open points of the Visions of that project. With --request, a Request of that project, the
command prints the points that name it in «Serve a», as `RQ<n>` in a Vision of the same project and as `<id>·RQ<n>` in
a Vision of any project of the registry, because the answer to a point can bind several projects.
--projects is the registry, a JSON file with the key `projects`, id -> root; without it the registry is found by its name
in the folder of Claude Code.

The output is `{"points": [...], "unreadable": [...]}`. Every point has these fields:

  project          the project of the Vision, as its id in the registry
  path             the file of the Vision, from the root of the project
  vision_id        AV<n>
  question         the cell «Punto»
  changed_object   the cell «Oggetto»
  needed_by        the cell «Serve a»

`unreadable` lists what could not be read, `{"path", "reason"}`, a table in another form included: with an element
there, `points` can be incomplete, and an empty list does not mean that no point is open.

Exit: 0 list printed, also an incomplete one · 1 the registry cannot be read · 2 wrong usage, or a project or a Request
that does not exist
"""

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I leaves out the folder of the script

from project_files import FileReader, Project, find_registry, load_projects  # noqa: E402
from vision_points import OpenPoint, open_points  # noqa: E402
from work_request import WORK_REQUESTS_PATH, named_request_id, request_ids  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    argument_parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    argument_parser.add_argument("--project", required=True, dest="project_id", metavar="ID")
    argument_parser.add_argument("--request", metavar="RQ<n>")
    argument_parser.add_argument("--projects", metavar="REGISTRY")
    return argument_parser


def existing_request_id(loom_project: Project, given_request: str, file_reader: FileReader) -> str:
    """The id of a Request of the project; empty when it has none: a wrong id must not look like one without points."""
    request_id = named_request_id(given_request)
    file_text = file_reader.read(loom_project.root_path / WORK_REQUESTS_PATH) or ""
    return request_id if request_id in request_ids(file_text) else ""


def points_of_request(loom_projects: list[Project], request_project: str, request_id: str,
                      file_reader: FileReader) -> list[OpenPoint]:
    return [open_point for loom_project in loom_projects for open_point in open_points(loom_project, file_reader)
            if open_point.is_needed_by(request_project, request_id)]


def run_command() -> None:
    argument_parser = build_parser()
    arguments = argument_parser.parse_args()
    loom_projects = load_projects(find_registry(arguments.projects))
    chosen_project = next((project for project in loom_projects if project.project_name == arguments.project_id), None)
    if not chosen_project:
        argument_parser.error(f"project missing from the registry: {arguments.project_id}")
    file_reader = FileReader()
    if arguments.request is None:
        found_points = open_points(chosen_project, file_reader)
    else:
        request_id = existing_request_id(chosen_project, arguments.request, file_reader)
        if not request_id:
            argument_parser.error(f"{arguments.project_id} has no Request {arguments.request}")
        found_points = points_of_request(loom_projects, arguments.project_id, request_id, file_reader)
    printed_list = {"points": [asdict(point) for point in found_points], "unreadable": file_reader.unreadable_files()}
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(printed_list, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    run_command()
