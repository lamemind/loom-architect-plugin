"""The open work packages that wait for the human: the results to use, and the works that only the human can move on.

The state comes from package_states.py, which admits an answer exactly in these two states. Their place for the answer is the
record of the roadmap, so the entry has no chat.
"""

from awaiting_entries import WORK_PACKAGE, AwaitingEntry, instant_text
from package_states import DECIDE, OpenRecord, RecordReader
from project_files import FileReader, Project
from work_package import ROADMAP_PATH


def work_package_entries(loom_projects: list[Project], file_reader: FileReader) -> list[AwaitingEntry]:
    return [package_entry(open_record) for open_record in RecordReader(loom_projects, file_reader).every_record()
            if open_record.answers]


def package_entry(open_record: OpenRecord) -> AwaitingEntry:
    record_fields = open_record.as_json()
    # a fact about other tasks is not what the human waits on: nobody knows when the last of the tasks was concluded
    waiting_since = instant_text(open_record.fact.instant) if open_record.is_fact_current else None
    return AwaitingEntry(
        kind=WORK_PACKAGE, project=open_record.roadmap_project, path=ROADMAP_PATH.as_posix(),
        object_id=open_record.package_number, question=open_record.title,
        blocks=open_record.package_name if open_record.state == DECIDE else None, waiting_since=waiting_since,
        state=open_record.state, assessment=record_fields["assessment"], answers=record_fields["answers"])
