"""The conversation that realizes a small Request: the work and its tests, then the commits, the push and the version.

The text of `delivery/` describes its work and its outputs, and the names of the fields here are the ones of that text.
Each phase is a message whose result is asked in a turn of its own, so that the files can be read between the two.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from activity_models import ModelSetting
from conversation import STRING_LIST, Conversation, ConversationError, object_schema, projects_description, read_rule

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
CONTRACT_PATH = PLUGIN_ROOT / "delivery" / "delivery-contract.md"
# The first lines of the messages that open the second phase; the contract states them.
DELIVERY_MESSAGE = "Consegna il lavoro."
RESUMED_DELIVERY_MESSAGE = "Riprendi la consegna."
# The first line of the message after a hook has refused the texts; the contract states it.
FORM_MESSAGE = "Correggi la forma dei testi."
WRITING_PERMISSION_MODE = "auto"
MAX_LISTED_FILES = 200

FULL_TEXT = {"type": "string", "pattern": r"\S"}
ANY_TEXT = {"type": "string"}
ABSOLUTE_PATH = {"type": "string", "pattern": "^/"}


# <editor-fold desc="The outputs">
@dataclass(frozen=True)
class ReportedFile:
    path: str
    is_from_command: bool


@dataclass(frozen=True)
class TestRun:
    command: str
    result_text: str
    is_green: bool


@dataclass(frozen=True)
class BlockingQuestion:
    question: str
    changed_object: str
    reason: str


@dataclass(frozen=True)
class WorkReport:
    summary: str
    changed_files: tuple[ReportedFile, ...]
    test_runs: tuple[TestRun, ...]
    delegated_choices: tuple[str, ...]
    blocking_points: tuple[BlockingQuestion, ...]
    reserved_delivery: str
    missing_work: str

    def failure_reason(self) -> str:
        """Why the work cannot be delivered, whatever the conversation thinks of it; empty when it can."""
        if self.missing_work.strip():
            return self.missing_work.strip()
        if not self.test_runs:
            return "the conversation ran no test"
        red_runs = [f"{test_run.command}: {test_run.result_text}" for test_run in self.test_runs if not test_run.is_green]
        return f"red tests: {'; '.join(red_runs)}" if red_runs else ""


@dataclass(frozen=True)
class DeliveredCommit:
    repository: str
    commit: str


@dataclass(frozen=True)
class DeliveryReport:
    commits: tuple[DeliveredCommit, ...]
    version: str
    tag: str
    tag_repository: str
    unpublished_reason: str
    failure_reason: str


WORK_SCHEMA = object_schema(
    summary=FULL_TEXT,
    changed_files={"type": "array", "items": object_schema(path=ABSOLUTE_PATH, is_from_command={"type": "boolean"})},
    test_runs={"type": "array", "items": object_schema(
        command=FULL_TEXT, result_text=FULL_TEXT, is_green={"type": "boolean"})},
    delegated_choices=STRING_LIST,
    blocking_points={"type": "array", "items": object_schema(
        question=FULL_TEXT, changed_object=FULL_TEXT, reason=FULL_TEXT)},
    reserved_delivery=ANY_TEXT,
    missing_work=ANY_TEXT,
)
DELIVERY_SCHEMA = object_schema(
    commits={"type": "array", "items": object_schema(
        repository=ABSOLUTE_PATH, commit={"type": "string", "pattern": "^[0-9a-f]{40,64}$"})},
    version=ANY_TEXT,
    tag=ANY_TEXT,
    tag_repository=ANY_TEXT,
    unpublished_reason=ANY_TEXT,
    failure_reason=ANY_TEXT,
)


def read_work_report(output_fields: dict) -> WorkReport:
    try:
        return WorkReport(**{
            **output_fields,
            "changed_files": tuple(ReportedFile(**fields) for fields in output_fields["changed_files"]),
            "test_runs": tuple(TestRun(**fields) for fields in output_fields["test_runs"]),
            "delegated_choices": tuple(output_fields["delegated_choices"]),
            "blocking_points": tuple(BlockingQuestion(**fields) for fields in output_fields["blocking_points"]),
        })
    except (KeyError, TypeError) as error:
        raise ConversationError(f"the output is not a report on the work: {error!r}") from None


def read_delivery_report(output_fields: dict) -> DeliveryReport:
    try:
        return DeliveryReport(**{
            **output_fields, "commits": tuple(DeliveredCommit(**fields) for fields in output_fields["commits"])})
    except (KeyError, TypeError) as error:
        raise ConversationError(f"the output is not a report on the delivery: {error!r}") from None
# </editor-fold>


# <editor-fold desc="The first message">
@dataclass(frozen=True)
class EarlierWork:
    """What a job that did not finish has left. A commit is `<hash> <title>`, in its repository."""
    failure_reason: str
    patch_paths: tuple[Path, ...]
    delivered_commits: tuple[str, ...]
    later_commits: tuple[str, ...]
    is_pushed: bool

    def description(self) -> str:
        parts = [
            f"Il job si è fermato con questo motivo:\n\n```text\n{self.failure_reason.replace('```', '')}\n```"
            if self.failure_reason else "",
            listed_part("Le patch con il lavoro non committato", [f"`{patch_path}`" for patch_path in self.patch_paths]),
            listed_part("I commit del lavoro" + (", già sul remote" if self.is_pushed else ""), self.delivered_commits),
            listed_part("I commit successivi all'inizio di quel job, di qualunque session", self.later_commits),
        ]
        return "\n\n".join(["# Il job precedente", *filter(None, parts)])


@dataclass(frozen=True)
class WorkAssignment:
    """What the conversation receives. The paths are absolute, because the code can be in a submodule."""
    request_name: str
    requirement_id: str
    requirement_path: Path
    requirement_text: str
    state_text: str
    verification_text: str
    delegated_points: tuple[str, ...]
    writable_objects: tuple[tuple[Path, str], ...]  # with what changes in each of them
    busy_files: tuple[Path, ...]
    projects: dict[str, str]

    def description(self) -> str:
        object_lines = [f"`{object_path}`: {change_text}" for object_path, change_text in self.writable_objects]
        busy_lines = [f"`{file_path}`" for file_path in self.busy_files[:MAX_LISTED_FILES]]
        if hidden_count := len(self.busy_files) - len(busy_lines):
            busy_lines.append(f"altri {hidden_count}, che `git status` elenca")
        parts = [
            f"# Il requirement {self.requirement_id}\n\nSi trova in `{self.requirement_path}`, e deriva dalla Request "
            f"{self.request_name}.\n\n<requirement>\n{self.requirement_text}\n</requirement>\n\n"
            f"Lo stato di oggi: {self.state_text}",
            f"# La verifica\n\n<verifica>\n{self.verification_text or 'Nessuna.'}\n</verifica>",
            listed_part("I punti delegati", self.delegated_points),
            listed_part("Gli oggetti di `architecture/` che puoi cambiare", object_lines, "Nessuno."),
            listed_part("I file già modificati da altre session", busy_lines, "Nessuno."),
            f"# Dove leggere\n\n{projects_description(self.projects)}".strip(),
        ]
        return "\n\n".join(filter(None, parts))


def listed_part(title_text: str, list_items: Sequence[str], empty_text: str = "") -> str:
    """A part with a list; none when the list is empty and nothing has to be said about it."""
    list_text = "\n".join(f"- {list_item}" for list_item in list_items) or empty_text
    return f"# {title_text}\n\n{list_text}" if list_text else ""
# </editor-fold>


class DeliveryConversation(Conversation):
    """It works in the project of the requirement, whose permission mode must let it write without the human: what would
    ask a permission is denied."""

    def __init__(self, project_root: Path, assignment: WorkAssignment, closing_files: Sequence[Path],
                 readable_folders: Sequence[Path], setting: ModelSetting):
        """`closing_files` are the ones that the command writes at the end, and the conversation never does."""
        super().__init__(project_root, f"lavoro · {assignment.request_name}", setting, [
            "--permission-mode", WRITING_PERMISSION_MODE, "--permission-prompts", "none",
            "--allowedTools", *(read_rule(folder_path / "**") for folder_path in (*readable_folders, PLUGIN_ROOT)),
            *(edit_rule(object_path) for object_path, _ in assignment.writable_objects),
            "--disallowedTools", "AskUserQuestion", "Agent", *map(edit_rule, closing_files),
        ])
        self.assignment = assignment

    def do_work(self, earlier_work: EarlierWork | None) -> None:
        self.send_message(f"{self.introduction(earlier_work)}\n\nEsegui adesso la prima fase.\n")

    def report_work(self) -> WorkReport:
        return read_work_report(self.request_object(
            "Restituisci adesso l'oggetto della prima fase, con i field che il contratto elenca. Non modificare file.",
            WORK_SCHEMA))

    def correct_form(self, refused_report: WorkReport, refusal_text: str) -> WorkReport:
        """The same report with the texts written again: a correction of the form cannot change what was found."""
        corrected_report = read_work_report(self.request_object(
            f"{FORM_MESSAGE}\n\n```text\n{refusal_text.replace('```', '')}\n```\n\nRestituisci di nuovo l'intero oggetto.",
            WORK_SCHEMA))
        if len(corrected_report.blocking_points) != len(refused_report.blocking_points):
            raise ConversationError("the correction of the form changed the report on the work")
        return replace(refused_report, delegated_choices=corrected_report.delegated_choices,
                       blocking_points=corrected_report.blocking_points,
                       reserved_delivery=corrected_report.reserved_delivery or refused_report.reserved_delivery)

    def deliver(self) -> None:
        self.send_message(f"{DELIVERY_MESSAGE}\n\nIl controllo della prima fase non ha trovato errori. Esegui adesso il "
                          "commit, il push e la pubblicazione, come stabiliscono il contratto e le regole del progetto.\n")

    def resume_delivery(self, earlier_work: EarlierWork) -> None:
        self.send_message(f"{RESUMED_DELIVERY_MESSAGE}\n\n{self.introduction(earlier_work)}\n\nIl codice è già "
                          "committato. Esegui adesso i soli passi della seconda fase che mancano.\n")

    def report_delivery(self) -> DeliveryReport:
        return read_delivery_report(self.request_object(
            "Restituisci adesso l'oggetto della seconda fase, con i field che il contratto elenca. Non modificare file.",
            DELIVERY_SCHEMA))

    def introduction(self, earlier_work: EarlierWork | None) -> str:
        return "\n\n".join(filter(None, (
            CONTRACT_PATH.read_text(encoding="utf-8").strip(), "---", self.assignment.description(),
            earlier_work.description() if earlier_work else "")))


def edit_rule(file_path: Path) -> str:
    return f"Edit(/{file_path})"
