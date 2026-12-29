"""A Request, i.e. a row of architecture/architecture-work-requests.md: its Vision, and the answer to a proposal.

The file holds every Request of the project, and other sessions add rows to it at any time. A command therefore reads
and changes one row and its section `## RQ<n>`, and leaves the rest of the file as it finds it. The format is the one of
formats/request-for-architecture-work.md.
"""

import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from change_request import RequestFile, open_fences
from repository_file import InvalidRequest, RequestChanged

WORK_REQUESTS_PATH = "architecture/architecture-work-requests.md"
REQUEST_ADDRESS = re.compile(rf"^(?:(?:architecture/)?{re.escape(Path(WORK_REQUESTS_PATH).name)}#)?(RQ[1-9]\d*)$")
ROW_START = re.compile(r"^\|\s*(RQ[1-9]\d*)\s*\|")
CELL_BORDER = re.compile(r"(?<!\\)\|")
COLUMN_COUNT = 5  # Id, Data, Request, Stato, Esito
OUTCOME_LABEL = re.compile(r"^\*\*Esito\*\*: `([a-z-]+)`", re.MULTILINE)
DISCARD_OUTCOME = "discard"
ENTRY_SEPARATOR = " · "
CONCLUDED_STATUSES = ("taken", "closed", "discarded")
ARCHITECTURE_FOLDER = Path(WORK_REQUESTS_PATH).parent
OBJECT_ID = re.compile(r"[A-Z]+\d+(?=-)")
SOLUTION_LABEL = re.compile(r"^\*\*Soluzione\*\*:(.*?)(?=^\*\*Testi da scrivere\*\*:|\Z)", re.MULTILINE | re.DOTALL)
VISION_LINK = re.compile(r"\]\((architecture-visions/[^)#\s]+)")
APPROVE_ACTION = "approve"
APPROVED_ACTIONS = (APPROVE_ACTION, "delivered")
REJECTED_DISCARD_ACTION = "discard rejected"
ACTION_ENTRY = re.compile(r"(?:^| · )([a-z][a-z ]*) \d{4}-\d{2}-\d{2}(?=,| · |$)")
SESSION_LABEL = re.compile(r"^\*\*Conversazione\*\*: `([^`]+)`", re.MULTILINE)


@dataclass(frozen=True)
class RequestRow:
    """A row with the spaces of its cells, so that a changed cell leaves the others identical."""
    raw_cells: tuple[str, ...]

    @property
    def request_words(self) -> str:
        return self.raw_cells[2].strip()

    @property
    def status(self) -> str:
        return self.raw_cells[3].strip()

    @property
    def outcome_text(self) -> str:
        return self.raw_cells[4].strip()

    def changed_line(self, status: str, outcome_text: str) -> str:
        outcome_cell = f" {outcome_text} " if outcome_text else " "
        return f"|{'|'.join([*self.raw_cells[:3], f' {status} ', outcome_cell])}|"


# <editor-fold desc="The text">
def table_lines(file_text: str) -> list[str]:
    """The lines before the first section: the texts of a proposal can hold other tables."""
    file_lines = [line.removesuffix("\r") for line in file_text.split("\n")]
    return file_lines[:next((index for index, line in enumerate(file_lines) if line.startswith("## ")), None)]


def request_ids(file_text: str) -> list[str]:
    return list(dict.fromkeys(row_match[1] for line in table_lines(file_text) if (row_match := ROW_START.match(line))))


def row_line(file_text: str, request_id: str) -> str:
    """The line of the Request; empty when the table has none."""
    found_lines = [line for line in table_lines(file_text)
                   if (row_match := ROW_START.match(line)) and row_match[1] == request_id]
    if len(found_lines) > 1:
        raise InvalidRequest(f"{len(found_lines)} rows have the id {request_id}")
    return found_lines[0] if found_lines else ""


def parse_row(line: str) -> RequestRow:
    before_text, *raw_cells, after_text = CELL_BORDER.split(line.strip())
    if before_text or after_text or len(raw_cells) != COLUMN_COUNT:
        raise InvalidRequest(f"the row has not {COLUMN_COUNT} cells: {line.strip()[:80]}")
    return RequestRow(tuple(raw_cells))


def section_bounds(file_text: str, section_title: str) -> tuple[int, int] | None:
    """The first line of a section, and the one after its last. The section of a Request has its id as title."""
    file_lines = file_text.split("\n")
    heading_indexes = [index for index, (line, fence) in enumerate(zip(file_lines, open_fences(file_lines)))
                       if line.startswith("## ") and not fence]
    for index, next_index in zip(heading_indexes, [*heading_indexes[1:], len(file_lines)]):
        if file_lines[index].strip() == f"## {section_title}":
            return index, next_index
    return None


def request_section(file_text: str, request_id: str) -> str:
    """The section with the proposal; empty when the Request has none."""
    found_bounds = section_bounds(file_text, request_id)
    return "\n".join(file_text.split("\n")[slice(*found_bounds)]).strip() if found_bounds else ""


def without_section(file_text: str, request_id: str) -> str:
    found_bounds = section_bounds(file_text, request_id)
    if not found_bounds:
        return file_text
    file_lines = file_text.split("\n")
    kept_text = "\n".join(file_lines[:found_bounds[0]] + file_lines[found_bounds[1]:])
    return f"{kept_text.rstrip()}\n"


def with_status(file_text: str, request_id: str, status: str, outcome_text: str = "") -> str:
    """The file with the status and the outcome of one row changed."""
    old_line = row_line(file_text, request_id)
    # the table comes before every section, so the first line with this text is the row
    return re.sub(rf"^{re.escape(old_line)}(?=\r?$)", lambda _: parse_row(old_line).changed_line(status, outcome_text),
                  file_text, count=1, flags=re.MULTILINE)


def reason_cell(reason_text: str) -> str:
    """A reason that stays in one cell of one row."""
    return CELL_BORDER.sub(r"\\|", " ".join(reason_text.split()))


def with_entry(outcome_text: str, added_entry: str) -> str:
    """The cell Esito with one more entry, a link or an action, after those that it holds."""
    return ENTRY_SEPARATOR.join(filter(None, (outcome_text, added_entry)))


def action_entry(action_name: str, authorizing_rule: str = "") -> str:
    """An action of the cell Esito, with the date of today and the rule that allows it."""
    return ", ".join(filter(None, (f"{action_name} {date.today().isoformat()}", reason_cell(authorizing_rule))))


def action_names(outcome_text: str) -> list[str]:
    """The actions that a cell Esito records, from the first one."""
    return ACTION_ENTRY.findall(outcome_text)


def is_approved(outcome_text: str) -> bool:
    """Whether a small Request can be realized, or is delivered: an action that withdraws the approval follows it."""
    return action_names(outcome_text)[-1:] in ([action_name] for action_name in APPROVED_ACTIONS)


def object_link(project_root: Path, link_path: str) -> str:
    """The link to an object, `<path from architecture/>[#<id inside the file>]`; InvalidRequest when it does not exist.

    An idea becomes an object of the architecture and never a task: a file outside a folder `architecture/` is refused.
    """
    file_name, _, inner_id = link_path.partition("#")
    object_path = (project_root / ARCHITECTURE_FOLDER / file_name).resolve()
    if not object_path.is_file():
        raise InvalidRequest(f"no object at {link_path}, as a path from {ARCHITECTURE_FOLDER}/")
    if ARCHITECTURE_FOLDER.name not in object_path.parent.parts:
        raise InvalidRequest(f"{link_path} is not an object of {ARCHITECTURE_FOLDER}/")
    if inner_id and not re.search(rf"\b{re.escape(inner_id)}\b", object_path.read_text(encoding="utf-8")):
        raise InvalidRequest(f"{file_name} does not contain {inner_id}")
    id_match = OBJECT_ID.match(object_path.name)
    return f"[{inner_id or (id_match[0] if id_match else object_path.stem)}]({link_path})"
# </editor-fold>


class WorkRequest(RequestFile):
    """A Request in the working tree of its project, as the triage has read it."""

    changing_part = "row"
    expected_result = "a Vision"

    def __init__(self, project_root: Path, request_id: str):
        super().__init__(project_root, WORK_REQUESTS_PATH)
        self.request_id = request_id
        self.request_slug = request_id
        self.request_address = f"{WORK_REQUESTS_PATH}#{request_id}"
        self.commit_subject = f"request: {request_id}"

    @property
    def request_row(self) -> str:
        return row_line(self.original_text, self.request_id)

    @property
    def request_words(self) -> str:
        return parse_row(self.request_row).request_words

    @property
    def status(self) -> str:
        return parse_row(self.request_row).status if self.request_row else ""

    @property
    def outcome_text(self) -> str:
        return parse_row(self.request_row).outcome_text

    @property
    def has_vision(self) -> bool:
        return bool(VISION_LINK.search(self.outcome_text))

    @property
    def vision_path(self) -> str:
        """The file of its Vision, from the root of the project; empty when it has none."""
        link_match = VISION_LINK.search(self.outcome_text)
        return f"{ARCHITECTURE_FOLDER.as_posix()}/{link_match[1]}" if link_match else ""

    @property
    def is_concluded(self) -> bool:
        return self.status in CONCLUDED_STATUSES

    @property
    def is_blocking(self) -> bool:
        return False

    @property
    def triage_session(self) -> str:
        return self.proposal_label(SESSION_LABEL)

    @property
    def proposed_outcome(self) -> str:
        return self.proposal_label(OUTCOME_LABEL)

    @property
    def is_discard_proposal(self) -> bool:
        return self.proposed_outcome == DISCARD_OUTCOME

    @property
    def discard_reason(self) -> str:
        """The reason of a proposal to discard, for the cell Esito; InvalidRequest when the proposal has none."""
        reason_text = reason_cell(self.proposal_label(SOLUTION_LABEL))
        if not reason_text:
            raise InvalidRequest(f"the proposal on {self.request_id} has no reason")
        return reason_text

    def proposal_label(self, label_pattern: re.Pattern) -> str:
        label_match = label_pattern.search(request_section(self.original_text, self.request_id))
        return label_match[1] if label_match else ""

    def changed_since(self, start_time: float) -> bool:
        """Compares the words of the human alone: the status, or another row, brings nothing new to examine."""
        # git counts whole seconds, and a commit of the same second may have come after the start
        completed = self.run_git("rev-list", "-1", f"--before=@{int(start_time) - 1}", "HEAD", "--", self.relative_path)
        commit_id = completed.stdout.decode("utf-8").strip()
        if not commit_id:
            return True
        earlier_text = self.run_git("show", f"{commit_id}:./{self.relative_path}").stdout.decode("utf-8")
        try:
            earlier_words = parse_row(row_line(earlier_text, self.request_id)).request_words
            return earlier_words != parse_row(self.request_row).request_words
        except InvalidRequest:
            return True

    def own_text(self, file_text: str) -> tuple[str, str]:
        """What belongs to this Request alone."""
        return row_line(file_text, self.request_id), request_section(file_text, self.request_id)

    def unavailable_reason(self, expected_status: str = "open") -> str:
        if not self.original_text:
            return "the file does not exist"
        if not self.request_row:
            return f"the file has no row {self.request_id}"
        if self.status != expected_status:
            return f"status {self.status}"
        if self.own_text(self.original_text) != self.own_text(self.committed_text()):
            return "its row is not committed yet"
        return ""

    @property
    def is_earlier_proposal(self) -> bool:
        """Whether its proposal comes from before the Visions: only a proposal to discard still waits for the human."""
        return self.status == "proposed" and not self.is_discard_proposal

    def unassignable_reason(self, with_earlier_proposal: bool) -> str:
        """Why the Request cannot receive a Vision; empty when it can."""
        if not with_earlier_proposal or self.status != "proposed":
            return self.unavailable_reason()
        return self.unavailable_reason("proposed") if self.is_earlier_proposal else "a proposal to discard it waits for the human"

    def refresh(self) -> None:
        """Takes in the other rows that changed since the Request was read.

        A commit holds the whole file, so it waits for a session that has written its own row and not committed it yet.
        """
        if not self.wait_for_commit():
            raise InvalidRequest(f"{self.relative_path} has a change of another session that is not committed")

    def reload_committed(self) -> bool:
        current_text = self.read_text()
        if self.own_text(current_text) != self.own_text(self.original_text):
            raise RequestChanged(f"{self.request_address} changed meanwhile")
        self.original_text = current_text
        return current_text == self.committed_text()

    def assigned_text(self, vision_link: str) -> str:
        """The file with the Request in its Vision, whose link comes before what the cell Esito already holds. The section
        of an earlier proposal stays, for whoever designs the Vision."""
        return with_status(self.original_text, self.request_id, "taken", with_entry(vision_link, self.outcome_text))

    def answered_text(self, status: str, outcome_entry: str) -> str:
        """The file with the answer of the human in the row, and without the proposal."""
        return with_status(without_section(self.original_text, self.request_id), self.request_id, status,
                           with_entry(self.outcome_text, outcome_entry))


def request_addresses(project_root: Path) -> list[str]:
    """The Requests of a project, which may have none; InvalidRequest when their file cannot be read."""
    file_text = RequestFile(project_root, WORK_REQUESTS_PATH).original_text
    return [f"{WORK_REQUESTS_PATH}#{request_id}" for request_id in request_ids(file_text)]


def named_request_id(request_path: str) -> str:
    """The id in the address of a Request, or in its id alone; empty for any other path."""
    address_match = REQUEST_ADDRESS.match(request_path)
    return address_match[1] if address_match else ""
