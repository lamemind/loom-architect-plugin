"""The triage of a Request: a conversation without tools assigns it to a Vision of its project, or names a new one.

The conversation receives the words of the Request and the names and the purposes of the Visions, and nothing else: it
has no tool to read a file, and neither the instructions of the project nor its history reach its context. It chooses in
one turn, and nobody confirms: whoever designs the Vision can move the Request.
"""

import json
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from activity_models import ModelSetting
from conversation import Conversation, ConversationError
from job_queue import slug_text
from project_visions import (
    Vision, listed_requests, new_vision, new_vision_text, project_visions, with_request,
)
from repository_file import FileChange, InvalidRequest, RepositoryFile, RequestChanged
from work_request import WorkRequest

CONTRACT_PATH = Path(__file__).resolve().parent.parent / "triage" / "assignment-contract.md"
NEW_VISION_CHOICE = "new"
NEW_VISION_FIELDS = ("new_name", "new_purpose", "new_slug")
MAX_CORRECTIONS = 2
MAX_REPEATED_CHOICES = 2
NO_VISIONS_LINE = "Il progetto non ha ancora nessuna Vision."
NO_PURPOSE = "senza uno scopo dichiarato"


class ProjectChanged(Exception):
    """Another session changed the Visions, or the files to write, after the conversation had received the list."""


@dataclass(frozen=True)
class VisionChoice:
    vision: str
    new_name: str
    new_purpose: str
    new_slug: str
    request_summary: str
    reason: str

    @property
    def is_new(self) -> bool:
        return self.vision == NEW_VISION_CHOICE

    @property
    def text_fields(self) -> tuple[str, ...]:
        """The fields whose text reaches a file."""
        return (*(NEW_VISION_FIELDS if self.is_new else ()), "request_summary")


def choice_schema(visions: list[Vision]) -> dict:
    field_names = list(VisionChoice.__dataclass_fields__)
    return {
        "type": "object", "additionalProperties": False, "required": field_names,
        "properties": {**{field_name: {"type": "string"} for field_name in field_names},
                       "vision": {"enum": [*(vision.vision_id for vision in visions), NEW_VISION_CHOICE]}},
    }


def read_choice(output_fields: dict, visions: list[Vision]) -> VisionChoice:
    try:
        choice = VisionChoice(**output_fields)
        choice = replace(choice, new_slug=slug_text(choice.new_slug))
    except (TypeError, AttributeError) as error:
        raise ConversationError(f"the output is not a choice: {error!r}") from None
    if choice.vision not in (NEW_VISION_CHOICE, *(vision.vision_id for vision in visions)):
        raise ConversationError(f"«{choice.vision}» is not a Vision of the project")
    empty_fields = [field_name for field_name in choice.text_fields if not getattr(choice, field_name).strip()]
    if empty_fields:
        raise ConversationError(f"the choice {choice.vision} has no {', '.join(empty_fields)}")
    return choice


def first_message(request_words: str, visions: list[Vision]) -> str:
    vision_lines = "\n".join(
        f"- `{vision.vision_id}` — {vision.name}: {vision.purpose or NO_PURPOSE}" for vision in visions)
    return (f"{CONTRACT_PATH.read_text(encoding='utf-8').strip()}\n\n---\n\n"
            f"# Le Vision del progetto\n\n{vision_lines or NO_VISIONS_LINE}\n\n"
            f"# La Request\n\n<request>\n{request_words}\n</request>\n")


class AssignmentConversation(Conversation):
    # The titles of the last commits name other Requests and other Visions.
    turn_environment = {"CLAUDE_CODE_DISABLE_GIT_INSTRUCTIONS": "1"}

    def __init__(self, project_root: Path, title: str, setting: ModelSetting, visions: list[Vision]):
        super().__init__(project_root, title, setting, [
            "--safe-mode", "--strict-mcp-config", "--tools", "", "--permission-mode", "dontAsk", "--permission-prompts", "none"])
        self.visions = visions

    def choose(self, request_words: str) -> VisionChoice:
        output_fields = self.request_object(first_message(request_words, self.visions), choice_schema(self.visions))
        return read_choice(output_fields, self.visions)

    def correct_texts(self, refused_choice: VisionChoice, refusal_text: str) -> VisionChoice:
        """The same choice with the texts written again."""
        output_fields = self.request_object(
            "Il repo ha rifiutato il commit con i tuoi testi. Il messaggio del controllo è questo:\n\n"
            f"```text\n{refusal_text}\n```\n\nCorreggi la forma dei testi che il controllo respinge e restituisci di nuovo "
            "l'intero oggetto. La Vision scelta non cambia.", choice_schema(self.visions))
        corrected_choice = read_choice({**output_fields, "vision": refused_choice.vision}, self.visions)
        return replace(refused_choice, **{field_name: getattr(corrected_choice, field_name)
                                          for field_name in refused_choice.text_fields})


class RequestAssignment:
    """Writes in the row of a Request the link to its Vision, and the Request in the Vision, with one commit."""

    def __init__(self, work_request: WorkRequest, setting: ModelSetting):
        self.work_request = work_request
        self.setting = setting
        self.conversations: list[AssignmentConversation] = []

    @property
    def spent_tokens(self) -> int:
        return sum(conversation.spent_tokens for conversation in self.conversations)

    def assign(self) -> bool:
        """Whether the Request has a Vision now; False when a hook refused the commit, and the files are the original
        ones."""
        for remaining_choices in range(MAX_REPEATED_CHOICES, -1, -1):
            try:
                return self.assign_once()
            except ProjectChanged:
                print(f"the Visions changed meanwhile, {remaining_choices} choices left")
        raise ConversationError("the Visions changed during every choice")

    def assign_once(self) -> bool:
        project_root = self.work_request.project_root
        visions = project_visions(project_root)
        conversation = AssignmentConversation(
            project_root, f"triage · {self.work_request.request_slug}", self.setting, visions)
        self.conversations.append(conversation)
        print(f"conversation {conversation.session_id}  {self.setting.model} {self.setting.effort}")
        choice = conversation.choose(self.work_request.request_words)
        for remaining_corrections in range(MAX_CORRECTIONS, -1, -1):
            print(json.dumps(asdict(choice), indent=1, ensure_ascii=False))
            refusal_text = self.write_choice(choice, visions, conversation.session_id)
            if not refusal_text:
                return True
            print(f"commit refused, {remaining_corrections} corrections left:\n{refusal_text}")
            if remaining_corrections:
                choice = conversation.correct_texts(choice, refusal_text)
        if choice.is_new:
            return False
        # The row is the source of the assignment, and holds no text of the conversation.
        print(f"{choice.vision} does not list the Request: its text was refused")
        return not self.commit_row(self.chosen_vision(choice, visions))

    @staticmethod
    def chosen_vision(choice: VisionChoice, visions: list[Vision]) -> Vision:
        return next(vision for vision in visions if vision.vision_id == choice.vision)

    def write_choice(self, choice: VisionChoice, visions: list[Vision], session_id: str) -> str:
        """Returns what a hook said when it refused the commit, else ''."""
        project_root, request_id = self.work_request.project_root, self.work_request.request_id
        vision_changes = [] if choice.is_new else self.vision_changes(self.chosen_vision(choice, visions), choice)
        self.work_request.refresh()
        if project_visions(project_root) != visions:
            raise ProjectChanged
        if not choice.is_new:
            return self.commit_row(self.chosen_vision(choice, visions), *vision_changes)
        vision = new_vision(project_root, choice.new_name, choice.new_purpose, choice.new_slug)
        vision_text = new_vision_text(vision, request_id, choice.request_summary, session_id)
        return self.commit_row(vision, FileChange(RepositoryFile(project_root, vision.relative_path), vision_text))

    def vision_changes(self, vision: Vision, choice: VisionChoice) -> list[FileChange]:
        """The change of a Vision that receives the Request; none, with the reason printed, when it cannot be written."""
        vision_file = RepositoryFile(self.work_request.project_root, vision.relative_path)
        try:
            if self.work_request.request_id in listed_requests(vision_file.original_text):
                return []
            if not vision_file.wait_for_commit():
                raise InvalidRequest("it has a change of another session that is not committed")
            new_text = with_request(vision_file.original_text, self.work_request.request_id, choice.request_summary)
        except InvalidRequest as error:
            print(f"{vision.relative_path} does not list the Request: {error}")
            return []
        return [FileChange(vision_file, new_text)]

    def commit_row(self, vision: Vision, *vision_changes: FileChange) -> str:
        try:
            return self.work_request.commit_text(
                self.work_request.assigned_text(vision.link),
                f"{self.work_request.commit_subject}, assigned to {vision.vision_id}", *vision_changes)
        except RequestChanged:
            self.work_request.refresh()  # its own row changed: the choice is dropped, instead of being made again
            raise ProjectChanged from None
