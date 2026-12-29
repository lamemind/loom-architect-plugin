"""The section `## RQ<n>` of a judged Request: the block of the judgment, or the proposal to discard the Request.

The block opens the section, takes the place of the one of an earlier judgment, and leaves what follows it: the earlier
proposal of the triage stays for whoever designs the Vision. The format is the one of
formats/request-for-architecture-work.md. The words of the reader are quoted, because nobody can correct their form,
and the block is a single list, because a check of the prose reads a short labeled paragraph as a short sentence.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from change_request import open_fences, section_text
from judgment_conversations import BlockingPoint, ChangedObject, RequestProposal, single_line
from request_conditions import Condition
from work_request import DISCARD_OUTCOME, request_section, section_bounds, without_section

JUDGMENT_HEADING = "### Giudizio"
EARLIER_PROPOSAL_HEADING = "### Proposta precedente del triage"
DELEGATED_LABEL = "Punti delegati"
OBJECTS_LABEL = "Oggetti dichiarati"
DECLARED_OBJECT = re.compile(r"- `(?P<path>[^`]+)` di (?P<project>[\w.-]+), tipo `(?P<change_kind>[\w-]+)`: (?P<change_text>.*)")
QUOTATION_MARKS = str.maketrans("«»", "“”")


@dataclass(frozen=True)
class JudgmentBlock:
    """What the block reports. `requirement_link` is empty when the Request is not small."""
    requirement_link: str
    architect_session: str
    reader_sessions: tuple[str, ...]
    conditions: Sequence[Condition]
    blocking_points: Sequence[BlockingPoint]
    delegated_points: Sequence[str]
    changed_objects: Sequence[ChangedObject]

    def block_text(self) -> str:
        outcome_text = f"piccola, con il requirement {self.requirement_link}" if self.requirement_link else "non piccola"
        reader_names = ", ".join(f"`{session_id}`" for session_id in self.reader_sessions) or "non avviato"
        false_conditions = [condition for condition in self.conditions if condition.is_true is False]
        unverified_lines = [f"- {condition.statement}" for condition in self.conditions if condition.is_true is None]
        return "\n".join([
            JUDGMENT_HEADING, "",
            f"- **Data**: {date.today().isoformat()}",
            f"- **Esito del giudizio**: {outcome_text}",
            f"- **Conversazioni**: vision architect `{self.architect_session}`, lettore cieco {reader_names}",
            *labeled_list("Condizioni false", [line for condition in false_conditions for line in condition_lines(condition)]),
            *labeled_list("Condizioni non verificate", unverified_lines),
            *labeled_list("Punti `blocking`", [line for point in self.blocking_points for line in blocking_lines(point)]),
            *labeled_list(DELEGATED_LABEL, [f"- {quoted(point_text)}" for point_text in self.delegated_points]),
            *labeled_list(OBJECTS_LABEL, [
                f"- `{changed_object.path}` di {changed_object.project}, tipo `{changed_object.change_kind}`: "
                f"{single_line(changed_object.change_text)}" for changed_object in self.changed_objects]),
        ])


def labeled_list(label_text: str, list_lines: list[str]) -> list[str]:
    """An element with its own list; none when the list is empty."""
    return [f"- **{label_text}**:", *(f"  {list_line}" for list_line in list_lines)] if list_lines else []


def condition_lines(condition: Condition) -> list[str]:
    if len(condition.reasons) == 1:
        return [f"- {condition.statement}: {condition.reasons[0]}"]
    return [f"- {condition.statement}:", *(f"  - {reason}" for reason in condition.reasons)]


def blocking_lines(blocking_point: BlockingPoint) -> list[str]:
    return [f"- {quoted(blocking_point.question)}",
            f"  - le due strade: {quoted(blocking_point.two_paths)}",
            f"  - la frase che non risponde: {quoted(blocking_point.silent_sentence)}",
            f"  - il lavoro da rifare: {quoted(blocking_point.redone_work)}"]


def quoted(reader_words: str) -> str:
    return f"«{single_line(reader_words).translate(QUOTATION_MARKS)}»"


def with_judgment(file_text: str, request_id: str, judgment_block: JudgmentBlock) -> str:
    """The file whose section of the Request opens with the block."""
    kept_text = text_without_judgment(request_section(file_text, request_id))
    if kept_text and not kept_text.startswith("### "):
        kept_text = f"{EARLIER_PROPOSAL_HEADING}\n\n{kept_text}"
    return with_section(file_text, request_id, "\n\n".join(filter(None, (judgment_block.block_text(), kept_text))))


def text_without_judgment(own_section: str) -> str:
    """The body of the section, without its heading and without the block of an earlier judgment."""
    body_lines = own_section.split("\n")[1:]
    if found_bounds := block_bounds(body_lines, JUDGMENT_HEADING):
        del body_lines[slice(*found_bounds)]
    return "\n".join(body_lines).strip()


def block_bounds(body_lines: list[str], heading_text: str) -> tuple[int, int] | None:
    """The heading of a block of the section, and the line after its last one."""
    heading_indexes = [index for index, (line, fence) in enumerate(zip(body_lines, open_fences(body_lines)))
                       if line.startswith("### ") and not fence]
    block_start = next((index for index in heading_indexes if body_lines[index].strip() == heading_text), None)
    if block_start is None:
        return None
    return block_start, next((index for index in heading_indexes if index > block_start), len(body_lines))


def judgment_lists(own_section: str) -> tuple[list[ChangedObject], list[str]]:
    """The declared objects and the delegated points of the block that `block_text` has written."""
    body_lines = own_section.split("\n")
    found_bounds = block_bounds(body_lines, JUDGMENT_HEADING)
    block_lines = body_lines[slice(*found_bounds)] if found_bounds else []
    object_matches = map(DECLARED_OBJECT.match, list_of(block_lines, OBJECTS_LABEL))
    return ([ChangedObject(**object_match.groupdict()) for object_match in object_matches if object_match],
            [point_line.removeprefix("- ") for point_line in list_of(block_lines, DELEGATED_LABEL)])


def list_of(block_lines: list[str], label_text: str) -> list[str]:
    """The elements of a labeled list; none when the block has not got it."""
    if f"- **{label_text}**:" not in block_lines:
        return []
    following_lines = block_lines[block_lines.index(f"- **{label_text}**:") + 1:]
    list_end = next((index for index, line in enumerate(following_lines) if not line.startswith("  ")), len(following_lines))
    return [line.strip() for line in following_lines[:list_end]]


def with_section(file_text: str, request_id: str, body_text: str) -> str:
    """The file with the section of the Request in its place, or after the others."""
    section_lines = [f"## {request_id}", "", *body_text.strip().split("\n"), ""]
    file_lines = file_text.split("\n")
    found_bounds = section_bounds(file_text, request_id)
    if not found_bounds:
        return "\n".join([file_text.rstrip(), "", *section_lines])
    before_lines, after_lines = file_lines[:found_bounds[0]], file_lines[found_bounds[1]:]
    return "\n".join([*before_lines, *section_lines, *after_lines])


def with_discard_proposal(file_text: str, request_id: str, proposal: RequestProposal, session_id: str) -> str:
    """The file whose section of the Request is the proposal that waits for the human, alone."""
    return with_section(without_section(file_text, request_id), request_id, "\n\n".join([
        f"**Esito**: `{DISCARD_OUTCOME}`",
        f"**Conversazione**: `{session_id}`",
        f"**Sintesi**: {section_text(single_line(proposal.summary))}",
        f"**Soluzione**:\n\n{section_text(single_line(proposal.discard_reason))}",
    ]))
