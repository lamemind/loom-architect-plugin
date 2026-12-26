"""The file of a change request: its front matter, the proposal of the triage and the closure under the delegation.

The format belongs to the plugin that describes the change requests. The bold labels stay in Italian in every project.
"""

import os
import re
import subprocess
import time
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from theme_and_moment import DecisionTiming

REQUESTS_FOLDER = "architecture/change-requests"
OUTCOME_HEADING = "## Outcome"
PROPOSAL_HEADING = "## Proposal"
OUTCOME_LABEL = re.compile(r"^\*\*Esito\*\*:[ \t]*`?([a-z-]+)`?", re.MULTILINE)
SUMMARY_LABEL = re.compile(r"^\*\*Sintesi\*\*:[ \t]*(.*?)(?=\n\n\*\*Soluzione\*\*:)", re.MULTILINE | re.DOTALL)
EMPTY_VALUE = "nessuna"
ARCHIVE_OUTCOME = "archive"
LOCK_ATTEMPTS = 30
LOCK_ERROR = re.compile(r"index\.lock|\.lock': File exists|cannot lock ref")
GIT_ERROR = re.compile(r"^(fatal|error): ", re.MULTILINE)
PUSH_TIMEOUT_SECONDS = 120
PUSH_REFUSAL = re.compile(r"\[(remote )?rejected\]|^(fatal|error): ")
CODE_FENCE = re.compile(r"^\s*(`{3,}(?=[^`]*$)|~{3,})(.*)$")
HEADING_LINE = re.compile(r"^#{1,6} +(.+?)\s*#*$")


class InvalidRequest(Exception):
    """The file is not a change request, or git cannot record it."""


class RequestChanged(Exception):
    """Somebody else closed or changed the change request after the triage had read it."""


@dataclass(frozen=True)
class SolutionProposal:
    """What the human reads and confirms, on a change request and on a Request."""
    outcome: str
    confidence: Decimal
    summary: str
    solution: str
    new_texts: str
    timing: DecisionTiming


@dataclass(frozen=True)
class Proposal(SolutionProposal):
    """The proposal on a change request, with what the delegation needs."""
    case_type: str
    reserved_actions: tuple[str, ...]
    has_other_facts: bool

    @property
    def needs_conversation(self) -> bool:
        """Whether its execution is a work of the conversation: an archiving is not, unless other facts would be lost."""
        return self.outcome != ARCHIVE_OUTCOME or self.has_other_facts


# <editor-fold desc="The text">
def split_front_matter(request_text: str) -> tuple[list[str], str]:
    """The lines of the front matter, without the two marks, and the rest of the file."""
    opening_mark, *other_lines = request_text.split("\n")
    if opening_mark != "---" or "---" not in other_lines:
        raise InvalidRequest("no front matter")
    closing_index = other_lines.index("---")
    return other_lines[:closing_index], "\n".join(other_lines[closing_index + 1:])


def read_fields(request_text: str) -> dict[str, str]:
    field_lines, _ = split_front_matter(request_text)
    return {name.strip(): value.strip() for name, _, value in (line.partition(":") for line in field_lines)}


def write_fields(request_text: str, new_fields: dict[str, str]) -> str:
    """Replaces the fields that the front matter has, and adds the others at its end."""
    field_lines, body_text = split_front_matter(request_text)
    missing_fields = dict(new_fields)
    written_lines = []
    for line in field_lines:
        field_name = line.partition(":")[0].strip()
        written_lines.append(f"{field_name}: {missing_fields.pop(field_name)}" if field_name in missing_fields else line)
    written_lines += [f"{field_name}: {value}" for field_name, value in missing_fields.items()]
    return "\n".join(["---", *written_lines, "---", body_text])


def open_fences(text_lines: list[str]) -> list[str]:
    """The fence of the code block that is open after each line; empty outside a block."""
    found_fences = []
    open_fence = ""
    for line in text_lines:
        fence_match = CODE_FENCE.match(line)
        if fence_match and not open_fence:
            open_fence = fence_match[1]
        elif fence_match and fence_match[1].startswith(open_fence) and not fence_match[2].strip():
            open_fence = ""  # a block in a longer fence can hold a text with its own blocks
        found_fences.append(open_fence)
    return found_fences


def section_text(field_text: str) -> str:
    """A text that cannot end its section: a heading becomes bold, and a code block left open is closed."""
    text_lines = field_text.strip().split("\n")
    line_fences = open_fences(text_lines)
    written_lines = [line if fence else HEADING_LINE.sub(r"**\1**", line) for line, fence in zip(text_lines, line_fences)]
    return "\n".join(written_lines + list(filter(None, line_fences[-1:]))) or EMPTY_VALUE


def proposal_section(proposal: Proposal, failure_reason: str = "") -> str:
    """What the human needs to decide and to execute: the message of the examination holds the evidence."""
    reserved_actions = ", ".join(f"`{action_id}`" for action_id in proposal.reserved_actions) or EMPTY_VALUE
    paragraphs = [
        PROPOSAL_HEADING,
        f"**Esito**: `{proposal.outcome}`",
        f"**Sintesi**: {section_text(proposal.summary)}",
        f"**Soluzione**:\n\n{section_text(proposal.solution)}",
    ]
    if proposal.new_texts.strip():
        paragraphs.append(f"**Testi da scrivere**:\n\n{section_text(proposal.new_texts)}")
    paragraphs += [
        f"**Azioni riservate all'umano**: {reserved_actions}",
        "**Evidenze, alternative e dubbi**: nel messaggio «Esame della change request» della conversazione "
        "`triage-session`",
    ]
    if failure_reason:
        paragraphs.append(f"**Applicazione non riuscita**: la delega ammetteva la soluzione, ma il commit è stato "
                          f"rifiutato.\n\n```text\n{failure_reason.replace('```', '')}\n```")
    return "\n\n".join(paragraphs)


def add_proposal(request_text: str, section: str) -> str:
    before_text, outcome_heading, after_text = request_text.partition(f"\n{OUTCOME_HEADING}\n")
    return f"{before_text.rstrip()}\n\n{section}\n{outcome_heading}{after_text}"


def triage_fields(proposal: Proposal, session_id: str) -> dict[str, str]:
    return {
        "triage-case-type": proposal.case_type,
        "triage-confidence": format(proposal.confidence, "f"),
        **proposal.timing.front_matter_fields(),
        "triage-session": session_id,
    }


def proposed_text(request_text: str, proposal: Proposal, session_id: str, failure_reason: str = "") -> str:
    """The change request with the solution that waits for the human."""
    with_fields = write_fields(request_text, {"status": "proposed", **triage_fields(proposal, session_id)})
    return add_proposal(with_fields, proposal_section(proposal, failure_reason))


def closed_text(request_text: str, closing_fields: dict[str, str], outcome_text: str) -> str:
    """The change request closed, with the outcome after every other section."""
    with_fields = write_fields(request_text, {"status": "closed", **closing_fields})
    return f"{with_fields.rstrip()}\n\n{OUTCOME_HEADING}\n\n{outcome_text}\n"


def applied_text(request_text: str, proposal: Proposal, session_id: str, delegation_row: str, delegation_name: str) -> str:
    """The change request closed by the triage, which a row of the delegation allows."""
    with_proposal = add_proposal(write_fields(request_text, triage_fields(proposal, session_id)), proposal_section(proposal))
    return closed_text(with_proposal, {"decided-by": "delegate"}, (
        f"Il triage ha chiuso la change request entro la delega dell'umano, senza altre modifiche. La soluzione è "
        f"quella della sezione `## Proposal`.\n\nRiga della delega, in `{delegation_name}`: `{delegation_row}`"))


def human_closed_text(request_text: str, review: str, outcome_text: str) -> str:
    """The change request that the human closed without the conversation of its triage."""
    return closed_text(request_text, {"decided-by": "human", "triage-review": review}, outcome_text)


def proposal_body(request_text: str) -> str:
    """The text of the section of the proposal; empty when the request has none."""
    _, _, proposal_text = request_text.partition(f"\n{PROPOSAL_HEADING}\n")
    return proposal_text.partition(f"\n{OUTCOME_HEADING}\n")[0]


def proposal_outcome(request_text: str) -> str:
    """The label **Esito** of the proposal; empty when the request has no proposal."""
    outcome_match = OUTCOME_LABEL.search(proposal_body(request_text))
    return outcome_match[1] if outcome_match else ""


def proposal_summary(request_text: str) -> str:
    """The label **Sintesi** of the proposal; empty when the proposal has none."""
    summary_match = SUMMARY_LABEL.search(proposal_body(request_text))
    summary_text = summary_match[1].strip() if summary_match else ""
    return "" if summary_text == EMPTY_VALUE else summary_text
# </editor-fold>


# <editor-fold desc="The file in its repository">
class RequestFile:
    """A change request in the working tree of its project, as the triage has read it."""

    changing_part = "file"  # what must change before the triage examines the request again

    def __init__(self, project_root: Path, relative_path: str):
        self.project_root = project_root
        self.relative_path = relative_path
        self.file_path = project_root / relative_path
        self.request_slug = re.sub(r"^\d{4}-\d{2}-\d{2}-", "", self.file_path.stem)
        self.request_address = relative_path  # how the commands and the jobs name the request
        self.commit_subject = f"change request: {self.request_slug}"
        self.original_text = self.read_text()

    def read_text(self) -> str:
        """The text with its own line ends, or the empty string when the file does not exist."""
        try:
            return self.file_path.read_bytes().decode("utf-8")
        except FileNotFoundError:
            return ""
        except (OSError, ValueError) as error:
            raise InvalidRequest(f"{self.relative_path} is not readable: {error}") from None

    def committed_text(self) -> str:
        completed = self.run_git("show", f"HEAD:./{self.relative_path}")
        return completed.stdout.decode("utf-8") if completed.returncode == 0 else ""

    def commit_time(self) -> int:
        """When the last commit of the file was made, in seconds; 0 when no commit holds it."""
        completed = self.run_git("log", "-1", "--format=%ct", "--", self.relative_path)
        return int(completed.stdout) if completed.returncode == 0 and completed.stdout.strip() else 0

    def changed_since(self, start_time: float) -> bool:
        """Whether what the triage examines changed after that moment, in seconds."""
        return self.commit_time() >= int(start_time)

    @property
    def fields(self) -> dict[str, str]:
        return read_fields(self.original_text)

    @property
    def status(self) -> str | None:
        return self.fields.get("status")

    @property
    def is_concluded(self) -> bool:
        return bool(self.original_text) and self.status == "closed"

    @property
    def is_blocking(self) -> bool:
        return self.fields.get("blocking", "no") not in ("no", "")

    @property
    def triage_session(self) -> str:
        """The id of the conversation that wrote the proposal; empty when nothing names it."""
        return self.fields.get("triage-session", "")

    def unavailable_reason(self, expected_status: str = "open") -> str:
        """Why the file cannot be worked on in its expected status, `open` for a triage; empty when it can."""
        if not self.original_text:
            return "the file does not exist"
        if self.status != expected_status:
            return f"status {self.status}"
        if self.original_text != self.committed_text():
            return "its text is not committed yet"
        return ""

    def refresh(self) -> None:
        """Before a proposal is written: any change of the file concerns this request, and commit_text finds it."""

    def proposed_text(self, proposal: Proposal, session_id: str, failure_reason: str = "") -> str:
        return proposed_text(self.original_text, proposal, session_id, failure_reason)

    def commit_text(self, new_text: str, commit_message: str) -> str:
        """Replaces the file and commits it alone. Returns what a hook said when it refused the commit, else ''.

        The original text comes back whenever HEAD does not record the new one, also after a signal.
        """
        if self.read_text() != self.original_text:
            raise RequestChanged(f"{self.relative_path} changed meanwhile")
        try:
            self.file_path.write_bytes(new_text.encode("utf-8"))
            return self.run_commit(commit_message)
        finally:
            if self.committed_text() != new_text and self.read_text() == new_text:
                self.file_path.write_bytes(self.original_text.encode("utf-8"))

    def run_commit(self, commit_message: str) -> str:
        error_text = ""
        for _ in range(LOCK_ATTEMPTS):
            completed = self.run_git("commit", "--only", "--quiet", "-m", commit_message, "--", self.relative_path)
            if completed.returncode == 0:
                return ""
            error_text = (completed.stderr + completed.stdout).decode("utf-8", "replace").strip()
            if not LOCK_ERROR.search(error_text):
                break
            time.sleep(1)  # another session is committing in the same working tree
        if not error_text or LOCK_ERROR.search(error_text) or GIT_ERROR.search(error_text):
            raise InvalidRequest(f"git did not commit {self.relative_path}: {error_text}")
        return error_text

    def push_commit(self) -> str:
        """Pushes the current branch where git is configured to, never by force. Returns why git did not, else ''."""
        try:
            completed = self.run_git("push", "--quiet", timeout=PUSH_TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            return f"no answer in {PUSH_TIMEOUT_SECONDS} seconds"
        if completed.returncode == 0:
            return ""
        error_lines = completed.stderr.decode("utf-8", "replace").strip().splitlines() or ["git gave no reason"]
        return next((line for line in error_lines if PUSH_REFUSAL.search(line.strip())), error_lines[-1]).strip()

    def run_git(self, *git_arguments: str, timeout: int | None = None) -> subprocess.CompletedProcess:
        # English for GIT_ERROR, and no prompt: nobody is there to write a password.
        git_environment = {**os.environ, "LANGUAGE": "en", "GIT_TERMINAL_PROMPT": "0"}
        return subprocess.run(["git", *git_arguments], cwd=self.project_root, env=git_environment, capture_output=True,
                              timeout=timeout)
# </editor-fold>
