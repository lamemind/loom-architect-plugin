"""The two conversations that judge a Request: the vision architect, who examines it, and the blind reader, who judges
also a part of an architecture.

The texts of `judgment/` describe their work and their outputs, and the names of the fields here are the ones of those
texts. The reader receives its contract, the proposed text and the paths of the projects, and it cannot find the rest by
itself: it has no shell, so it cannot run git, and it can read neither the files of the Requests nor the folders of git.
Nothing of the project or of the user reaches its context, because a memory file can name the answer.
"""

from collections.abc import Iterable, Sequence
from dataclasses import astuple, dataclass, replace
from pathlib import Path

from activity_models import ModelSetting
from conversation import (
    NO_GIT_STATUS, STRING_LIST, Conversation, ConversationError, object_schema, projects_description, read_rule,
    reading_options,
)
from vision_points import OpenPoint
from work_request import WORK_REQUESTS_PATH, WorkRequest

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
ARCHITECT_CONTRACT_PATH = PLUGIN_ROOT / "judgment" / "vision-architect-contract.md"
READER_CONTRACT_PATH = PLUGIN_ROOT / "judgment" / "blind-reader-contract.md"
FORMAT_PATHS = tuple(PLUGIN_ROOT / "formats" / f"{object_type}.md" for object_type in (
    "architecture-requirements-repository", "architecture-viewpoint", "architecture-vision"))
# The first lines of the messages after the examination; the contract of the architect states them.
CORRECTION_MESSAGE = "Correggi il testo proposto."
FORM_MESSAGE = "Correggi la forma dei testi."
REJECTED_DISCARD_LINE = "L'umano ha già respinto uno scarto di questa Request, che va quindi realizzata."
NO_POINTS_LINE = "Il progetto non ha punti aperti."
REQUIREMENT_OUTCOME = "requirement"
DISCARD_OUTCOME = "discard"
CHANGE_KINDS = ("requirement-status", "task-cell", "viewpoint-update", "other")
READER_TOOLS = "Read,Grep,Glob"
READER_ACTIVITY = "blind-reader"
READER_TITLE = "lettore cieco"  # it names no object: the reader must not know which one it reads
# A copy of the file of the Requests can be in any folder of a project.
HIDDEN_NAMES = (Path(WORK_REQUESTS_PATH).name, ".git", ".git/**")

FULL_TEXT = {"type": "string", "pattern": r"\S"}


# <editor-fold desc="The proposal of the architect">
@dataclass(frozen=True)
class ProposedRequirement:
    project: str
    feature: str
    requirement_text: str
    missing_behavior: str
    verification_text: str


@dataclass(frozen=True)
class ChangedObject:
    project: str
    path: str
    change_kind: str
    change_text: str


@dataclass(frozen=True)
class NewPoint:
    question: str
    changed_object: str
    is_answered: bool


@dataclass(frozen=True)
class RequestProposal:
    outcome: str
    summary: str
    discard_reason: str
    requirements: tuple[ProposedRequirement, ...]
    open_choices: tuple[str, ...]
    changed_objects: tuple[ChangedObject, ...]
    existing_points: tuple[int, ...]
    new_points: tuple[NewPoint, ...]

    @property
    def is_discard(self) -> bool:
        return self.outcome == DISCARD_OUTCOME

    @property
    def judged_part(self) -> tuple:
        """What a correction of the form cannot change: everything but the texts."""
        return (self.outcome, len(self.open_choices), self.existing_points,
                [(requirement.project, requirement.feature) for requirement in self.requirements],
                [astuple(replace(changed_object, change_text="")) for changed_object in self.changed_objects],
                [(new_point.changed_object, new_point.is_answered) for new_point in self.new_points])

    def faults(self) -> list[str]:
        """What the schema cannot check, in the words that the conversation receives."""
        if self.is_discard:
            return [fault_text for fault_text, holds in (
                ("uno scarto ha bisogno di `discard_reason`", not self.discard_reason.strip()),
                ("uno scarto non propone requirement", bool(self.requirements))) if holds]
        return [] if self.requirements else ["con l'esito `requirement` la lista `requirements` non può essere vuota"]


def proposal_schema(project_ids: Iterable[str], point_count: int, may_discard: bool) -> dict:
    known_projects = {"enum": list(project_ids)}
    # An empty `enum` is not a valid schema.
    point_numbers = {"items": {"enum": list(range(1, point_count + 1))}} if point_count else {"maxItems": 0}
    return object_schema(
        outcome={"enum": [REQUIREMENT_OUTCOME, *([DISCARD_OUTCOME] if may_discard else [])]},
        summary=FULL_TEXT,
        discard_reason={"type": "string"},
        requirements={"type": "array", "items": object_schema(
            project=known_projects, feature={"type": "string", "pattern": r"^[a-z0-9]+(-[a-z0-9]+)*$"},
            requirement_text=FULL_TEXT, missing_behavior=FULL_TEXT, verification_text=FULL_TEXT)},
        open_choices=STRING_LIST,
        changed_objects={"type": "array", "items": object_schema(
            project=known_projects, path={"type": "string", "pattern": r"^architecture/\S"},
            change_kind={"enum": list(CHANGE_KINDS)}, change_text=FULL_TEXT)},
        existing_points={"type": "array", **point_numbers},
        new_points={"type": "array", "items": object_schema(
            question=FULL_TEXT, changed_object=FULL_TEXT, is_answered={"type": "boolean"})},
    )


def single_line(field_text: str) -> str:
    return " ".join(field_text.split())


def read_proposal(output_fields: dict) -> RequestProposal:
    try:
        requirements = tuple(ProposedRequirement(**fields) for fields in output_fields["requirements"])
        return RequestProposal(**{
            **output_fields,
            # both become cells of one row
            "requirements": tuple(replace(requirement, requirement_text=single_line(requirement.requirement_text),
                                          missing_behavior=single_line(requirement.missing_behavior))
                                  for requirement in requirements),
            "open_choices": tuple(output_fields["open_choices"]),
            "changed_objects": tuple(ChangedObject(**fields) for fields in output_fields["changed_objects"]),
            "existing_points": tuple(sorted(set(output_fields["existing_points"]))),
            "new_points": tuple(NewPoint(**fields) for fields in output_fields["new_points"]),
        })
    except (KeyError, TypeError, AttributeError) as error:
        raise ConversationError(f"the output is not a proposal on a Request: {error!r}") from None


def proposed_text(proposal: RequestProposal) -> str:
    """What the reader judges: the requirement, its verification and the objects that the work changes."""
    requirement_texts = [
        f"# Requirement da realizzare in {requirement.project}\n\n"
        f"Il requirement appartiene alla feature `{requirement.feature}`, cioè al file "
        f"`architecture/requirements/{requirement.feature}.md`.\n\n{requirement.requirement_text}\n\n"
        f"**Stato**: non soddisfatto: {requirement.missing_behavior}\n\n"
        f"## La verifica\n\n{requirement.verification_text.strip()}"
        for requirement in proposal.requirements]
    object_lines = [f"- `{changed_object.path}` di {changed_object.project}: {single_line(changed_object.change_text)}"
                    for changed_object in proposal.changed_objects]
    return "\n\n".join([
        *requirement_texts, "## Gli oggetti di `architecture/` che il lavoro cambia",
        "\n".join(object_lines) or "Nessuno, oltre al requirement."])
# </editor-fold>


# <editor-fold desc="The reading">
@dataclass(frozen=True)
class BlockingPoint:
    id: str
    question: str
    two_paths: str
    silent_sentence: str
    redone_work: str


@dataclass(frozen=True)
class Reading:
    """The judgment of a reader. Its points decide, and not the field `ready`, which can contradict them."""
    session_id: str
    blocking_points: tuple[BlockingPoint, ...]
    delegated_points: tuple[str, ...]
    reason: str


READING_SCHEMA = object_schema(
    subject={"type": "string"},
    blocking={"type": "array", "items": object_schema(
        **{field_name: {"type": "string"} for field_name in BlockingPoint.__dataclass_fields__})},
    delegated=STRING_LIST,
    ready={"type": "boolean"},
    reason={"type": "string"},
)
# </editor-fold>


def readable_folders(projects: dict[str, str]) -> list[Path]:
    return [Path(project_root).resolve() for project_root in projects.values()]


def examination_message(work_request: WorkRequest, vision_path: str, open_points: Sequence[OpenPoint],
                        projects: dict[str, str], shared_folder: Path, may_discard: bool) -> str:
    row_text, section_text = work_request.own_text(work_request.original_text)
    vision_text = (work_request.project_root / vision_path).read_text(encoding="utf-8").strip()
    point_lines = "\n".join(
        f"{point_number}. {open_point.question} (`{open_point.vision_id}`, oggetto: {open_point.changed_object}; "
        f"serve a: {open_point.needed_by})" for point_number, open_point in enumerate(open_points, start=1))
    return (
        f"{ARCHITECT_CONTRACT_PATH.read_text(encoding='utf-8').strip()}\n\n---\n\n"
        f"# La Request {work_request.request_id}\n\n"
        f"La riga si trova in `{WORK_REQUESTS_PATH}`, nella cartella corrente, con le altre Request del progetto:\n\n"
        f"<request>\n{row_text}\n</request>\n\n"
        + (f"La sezione che la riguarda, scritta in precedenza:\n\n<sezione>\n{section_text}\n</sezione>\n\n"
           if section_text else "")
        + ("" if may_discard else f"{REJECTED_DISCARD_LINE}\n\n")
        + f"# La Vision\n\nIl file è `{vision_path}`:\n\n<vision>\n{vision_text}\n</vision>\n\n"
        f"# I punti aperti del progetto\n\n{point_lines or NO_POINTS_LINE}\n\n"
        f"# Dove leggere\n\n{projects_description(projects)}"
        f"- oggetti comuni a più progetti: `{shared_folder}`\n"
        f"- formati: {', '.join(f'`{format_path}`' for format_path in FORMAT_PATHS)}\n\n"
        "Esegui adesso l'esame, e scrivi in chat le evidenze.\n")


class ArchitectConversation(Conversation):
    """It examines a Request, and can only read."""

    def __init__(self, project_root: Path, shared_folder: Path, projects: dict[str, str], title: str,
                 setting: ModelSetting, point_count: int, may_discard: bool):
        super().__init__(project_root, title, setting,
                         reading_options(project_root, shared_folder, [*readable_folders(projects), PLUGIN_ROOT]))
        self.output_schema = proposal_schema(projects, point_count, may_discard)

    def propose(self, first_message: str) -> RequestProposal:
        """The examination has a turn of its own: its evidence stays in the chat, and its errors are found before the
        object exists."""
        self.send_message(first_message)
        return self.request_proposal("Restituisci adesso l'oggetto, con i field che il contratto elenca. Prima "
                                     "controllalo con le evidenze dell'esame, e correggi ogni errore.")

    def answer_reader(self, blocking_points: Sequence[BlockingPoint]) -> RequestProposal:
        question_texts = "\n\n".join(
            f"## Domanda {question_number}\n\n{blocking_point.question}\n\n"
            f"- le due strade: {blocking_point.two_paths}\n- la frase che non risponde: {blocking_point.silent_sentence}\n"
            f"- il lavoro da rifare: {blocking_point.redone_work}"
            for question_number, blocking_point in enumerate(blocking_points, start=1))
        return self.request_proposal(f"{CORRECTION_MESSAGE}\n\n{question_texts}\n")

    def correct_form(self, refused_proposal: RequestProposal, refusal_text: str) -> RequestProposal:
        """The same judgment with the texts written again."""
        corrected_proposal = self.request_proposal(
            f"{FORM_MESSAGE}\n\n```text\n{refusal_text}\n```\n\nRestituisci di nuovo l'intero oggetto.")
        if corrected_proposal.judged_part != refused_proposal.judged_part:
            raise ConversationError("the correction of the form changed the judgment")
        return corrected_proposal

    def request_proposal(self, message_text: str) -> RequestProposal:
        proposal = read_proposal(self.request_object(message_text, self.output_schema))
        if fault_texts := proposal.faults():
            fault_lines = "\n".join(f"- {fault_text}" for fault_text in fault_texts)
            print(f"the proposal goes back to the conversation:\n{fault_lines}")
            proposal = read_proposal(self.request_object(
                f"L'oggetto contiene questi errori:\n\n{fault_lines}\n\nRestituiscilo di nuovo, corretto.", self.output_schema))
            if fault_texts := proposal.faults():
                raise ConversationError(f"the proposal is not complete: {'; '.join(fault_texts)}")
        return proposal


class ReaderConversation(Conversation):
    """It judges one text, in one turn: a second one would pay again for the whole context. `hidden_names` are the files
    that it cannot read in any folder of a project, in addition to HIDDEN_NAMES."""

    turn_environment = NO_GIT_STATUS

    def __init__(self, project_root: Path, projects: dict[str, str], title: str, setting: ModelSetting,
                 hidden_names: Sequence[str] = ()):
        readable_roots = readable_folders(projects)
        super().__init__(project_root, title, setting, [
            "--safe-mode", "--strict-mcp-config", "--tools", READER_TOOLS,
            "--permission-mode", "dontAsk", "--permission-prompts", "none",
            "--allowedTools", *(read_rule(readable_root / "**") for readable_root in readable_roots),
            "--disallowedTools", *(read_rule(readable_root / "**" / hidden_name) for readable_root in readable_roots
                                   for hidden_name in (*HIDDEN_NAMES, *hidden_names)),
        ])
        self.projects = projects

    def read_text(self, judged_text: str, delegated_points: Sequence[str] = ()) -> Reading:
        """The delegated points are not a part of the text: the reader receives them to leave them closed."""
        point_lines = "".join(f"- {delegated_point}\n" for delegated_point in delegated_points)
        delegated_block = f"# I punti già delegati\n\n{point_lines}\n" if delegated_points else ""
        output_fields = self.request_object(
            f"{READER_CONTRACT_PATH.read_text(encoding='utf-8').strip()}\n\n---\n\n"
            f"<testo>\n{judged_text.strip()}\n</testo>\n\n{delegated_block}{projects_description(self.projects)}",
            READING_SCHEMA)
        try:
            return Reading(self.session_id, tuple(BlockingPoint(**fields) for fields in output_fields["blocking"]),
                           tuple(output_fields["delegated"]), output_fields["reason"])
        except (KeyError, TypeError) as error:
            raise ConversationError(f"the output is not a reading: {error!r}") from None
