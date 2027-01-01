#!/usr/bin/env -S python3 -IB
"""Prints in JSON the state of every open work package, in the roadmaps of the projects of the registry. It starts no model
and changes no file.

Usage: work-state.py [--projects <registry.json>]

--projects is the registry, a JSON file with the key `projects`, id -> root; without it the registry is found by its name
in the folder of Claude Code.

The output is `{"work_packages": [...], "unreadable": [...]}`, in the order of the registry and of each roadmap. A work
package has these fields:

  project      the project of the roadmap
  number       the number of the record, a text. `answer-work.py` names the record as <project>/<number>
  title        the bold text that opens the record
  state        open        a task is missing, or is not concluded
               assessing   every task is concluded, and no Assessment has judged them
               correcting  the last Assessment, or the human, has rejected the result
               decide      the human decides: two rejections in a row, or a job that stopped
               to-use      the human uses the result, and says whether it works
               closing     nothing is left to try, and the record leaves the roadmap without the human
  tasks        [{"task": "<project>·T<n>", "progress": "<the mark of its list>"}]; the progress is null for a task that
               is no longer in its list, which is concluded. An epic or a custom list stands for its members
  assessment   the fact of the cell Assessment, {"outcome", "instant", "tasks", "text"}; null when the cell is empty
  answers      what `answer-work.py` admits now: works and not-working, or retry, accept and stop, or nothing

`unreadable` lists what could not be read, `{"path", "reason"}`. A record whose state is not known is there, with the path
`<roadmap>#<project>/<number>`, and not among the work packages.

Exit: 0 list printed, also an incomplete one · 1 the registry cannot be read · 2 wrong usage
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I leaves out the folder of the script

from package_states import RecordReader  # noqa: E402
from project_files import FileReader, find_registry, load_projects  # noqa: E402


def run_command() -> None:
    argument_parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    argument_parser.add_argument("--projects", metavar="REGISTRY")
    file_reader = FileReader()
    record_reader = RecordReader(load_projects(find_registry(argument_parser.parse_args().projects)), file_reader)
    found_records = [found_record.as_json() for found_record in record_reader.every_record()]
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps({"work_packages": found_records, "unreadable": file_reader.unreadable_files()},
                     ensure_ascii=False, indent=1))


if __name__ == "__main__":
    run_command()
