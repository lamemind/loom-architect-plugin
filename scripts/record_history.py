"""The earlier facts of the cell Assessment of a work package, which only the commits of the roadmap keep.

The cell holds the last fact alone. How many Assessments in a row have rejected the work, and the words with which the human
has asked to repeat a stopped Assessment, are in the facts before it.
"""

from collections.abc import Iterator

from answer_texts import COMMITTED_WORDS, is_retry
from assessment_cell import (
    FAILED_ONCE, REJECTED_ONCE, REJECTED_TWICE, STOPPED_ASSESSMENT, STOPPED_CORRECTION, AssessmentFact, parse_fact,
)
from repository_file import GitFolder
from work_package import ASSESSMENT_COLUMN, ROADMAP_PATH, InvalidWorkPackage, open_package

# The facts of a job that stopped judge nothing, and do not interrupt a series of rejections.
FAULT_OUTCOMES = (FAILED_ONCE, STOPPED_ASSESSMENT, STOPPED_CORRECTION)


def committed_facts(roadmap_folder: GitFolder, package_number: str) -> Iterator[tuple[str, AssessmentFact | None]]:
    """Every commit of the roadmap with the fact of the record in it, from the last one, back to the commit in which the
    table has no column for it or the record does not exist."""
    for commit_id in roadmap_folder.run_checked_git("log", "--format=%H", "--", str(ROADMAP_PATH)).split():
        shown = roadmap_folder.run_git("show", f"{commit_id}:./{ROADMAP_PATH}")
        try:
            package_row = open_package(shown.stdout.decode("utf-8", "replace"), package_number)
            if ASSESSMENT_COLUMN not in package_row.column_names:
                return
            yield commit_id, parse_fact(package_row.assessment_text)
        except InvalidWorkPackage:
            return


def next_rejection(roadmap_folder: GitFolder, package_number: str) -> str:
    """The outcome of a rejection decided now: the second one follows another Assessment that rejected the work, without an
    answer of the human in between."""
    last_judgment = next((fact for _, fact in committed_facts(roadmap_folder, package_number)
                          if fact is None or fact.outcome not in FAULT_OUTCOMES), None)
    is_repeated = (last_judgment is not None and last_judgment.outcome in (REJECTED_ONCE, REJECTED_TWICE)
                   and not is_retry(last_judgment))
    return REJECTED_TWICE if is_repeated else REJECTED_ONCE


def repetition_words(roadmap_folder: GitFolder, package_number: str) -> str:
    """The words of the human who asked to repeat the stopped Assessment; empty without them, or when a judgment followed.
    The commit that empties the cell holds them."""
    emptying_commit = ""
    for commit_id, fact in committed_facts(roadmap_folder, package_number):
        if fact is None:
            emptying_commit = commit_id
        elif emptying_commit and fact.outcome == STOPPED_ASSESSMENT:
            message_text = roadmap_folder.run_checked_git("log", "-1", "--format=%B", emptying_commit)
            return message_text.partition(COMMITTED_WORDS)[2].strip()
        elif emptying_commit or fact.outcome != FAILED_ONCE:
            break
    return ""
