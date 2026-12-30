"""The triage of a Request: a conversation without tools assigns it to a Vision of its project, or names a new one.

The conversation receives the words of the Request and the names and the purposes of the Visions, and nothing else: it
has no tool to read a file, and neither the instructions of the project nor its history reach its context. It chooses in
one turn, and nobody confirms: whoever designs the Vision can move the Request.

In a project that declares its areas the conversation also receives their text, and chooses an area, whose Vision is
found by the command. Of the Visions it receives only those that no area lists.
"""

import json
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from activity_models import ModelSetting
from conversation import NO_GIT_STATUS, Conversation, ConversationError
from job_queue import slug_text
from project_visions import (
    Vision, listed_requests, new_vision, new_vision_text, project_visions, with_request,
)
from repository_file import FileChange, InvalidRequest, RepositoryFile, RequestChanged
from request_areas import NEW_VISION_CHOICE, ROUTING_PATH, DeclaredAreas, RequestArea, RoutingFile
from work_request import WorkRequest

CONTRACTS_FOLDER = Path(__file__).resolve().parent.parent / "triage"
CONTRACT_PATH = CONTRACTS_FOLDER / "assignment-contract.md"
AREAS_CONTRACT_PATH = CONTRACTS_FOLDER / "declared-areas-contract.md"
NAME_FIELD = "new_name"
AREA_VISION_FIELDS = ("new_purpose", "new_slug")  # the Vision of an area takes its name from the area
MAX_CORRECTIONS = 2
MAX_REPEATED_CHOICES = 2
NO_VISIONS_LINE = "Il progetto non ha ancora nessuna Vision."
NO_UNLISTED_VISIONS_LINE = "Le aree elencano ogni Vision del progetto."
NO_PURPOSE = "senza uno scopo dichiarato"


class ProjectChanged(Exception):
    """Another session changed the Visions, the areas or the files to write, after the conversation had received them."""


@dataclass(frozen=True)
class VisionChoice:
    vision: str
    new_name: str
    new_purpose: str
    new_slug: str
    request_summary: str
    reason: str


@dataclass(frozen=True)
class AssignmentOptions:
    """The Visions and the areas of the project, as a conversation receives them."""
    visions: list[Vision]
    declared_areas: DeclaredAreas | None

    @property
    def offered_visions(self) -> list[Vision]:
        """The other ones are already represented by their area, whose row says what it holds."""
        return self.declared_areas.unlisted_visions(self.visions) if self.declared_areas else self.visions

    @property
    def choice_names(self) -> list[str]:
        area_names = [area.name for area in self.declared_areas.areas] if self.declared_areas else []
        return [*area_names, *(vision.vision_id for vision in self.offered_visions), NEW_VISION_CHOICE]

    def chosen_area(self, choice: VisionChoice) -> RequestArea | None:
        return self.declared_areas.area_named(choice.vision) if self.declared_areas else None

    def chosen_vision(self, choice: VisionChoice) -> Vision | None:
        """None when the choice creates its Vision."""
        area = self.chosen_area(choice)
        vision_id = area.vision_id if area else choice.vision
        return next((vision for vision in self.visions if vision.vision_id == vision_id), None)

    def text_fields(self, choice: VisionChoice) -> tuple[str, ...]:
        """The fields whose text reaches a file."""
        name_fields = () if self.chosen_area(choice) else (NAME_FIELD,)
        new_vision_fields = () if self.chosen_vision(choice) else (*name_fields, *AREA_VISION_FIELDS)
        return (*new_vision_fields, "request_summary")


def project_options(project_root: Path) -> AssignmentOptions:
    visions = project_visions(project_root)
    return AssignmentOptions(visions, RoutingFile(project_root).declared_areas(visions))


def choice_schema(choice_names: list[str]) -> dict:
    field_names = list(VisionChoice.__dataclass_fields__)
    return {
        "type": "object", "additionalProperties": False, "required": field_names,
        "properties": {**{field_name: {"type": "string"} for field_name in field_names},
                       "vision": {"enum": choice_names}},
    }


def read_choice(output_fields: dict, options: AssignmentOptions) -> VisionChoice:
    try:
        choice = VisionChoice(**output_fields)
        choice = replace(choice, new_slug=slug_text(choice.new_slug))
    except (TypeError, AttributeError) as error:
        raise ConversationError(f"the output is not a choice: {error!r}") from None
    if choice.vision not in options.choice_names:
        expected_choice = "an area or a Vision without one" if options.declared_areas else "a Vision of the project"
        raise ConversationError(f"«{choice.vision}» is not {expected_choice}")
    empty_fields = [field_name for field_name in options.text_fields(choice) if not getattr(choice, field_name).strip()]
    if empty_fields:
        raise ConversationError(f"the choice {choice.vision} has no {', '.join(empty_fields)}")
    return choice


def vision_lines(visions: list[Vision]) -> str:
    return "\n".join(f"- `{vision.vision_id}` — {vision.name}: {vision.purpose or NO_PURPOSE}" for vision in visions)


def first_message(request_words: str, options: AssignmentOptions) -> str:
    contract_text = CONTRACT_PATH.read_text(encoding="utf-8").strip()
    request_part = f"# La Request\n\n<request>\n{request_words}\n</request>\n"
    if not options.declared_areas:
        return (f"{contract_text}\n\n---\n\n"
                f"# Le Vision del progetto\n\n{vision_lines(options.visions) or NO_VISIONS_LINE}\n\n{request_part}")
    return (f"{contract_text}\n\n---\n\n{AREAS_CONTRACT_PATH.read_text(encoding='utf-8').strip()}\n\n---\n\n"
            f"<request-routing>\n{options.declared_areas.routing_text}\n</request-routing>\n\n"
            "# Le Vision che nessuna area elenca\n\n"
            f"{vision_lines(options.offered_visions) or NO_UNLISTED_VISIONS_LINE}\n\n{request_part}")


class AssignmentConversation(Conversation):
    turn_environment = NO_GIT_STATUS

    def __init__(self, project_root: Path, title: str, setting: ModelSetting, options: AssignmentOptions):
        super().__init__(project_root, title, setting, [
            "--safe-mode", "--strict-mcp-config", "--tools", "", "--permission-mode", "dontAsk", "--permission-prompts", "none"])
        self.options = options

    def choose(self, request_words: str) -> VisionChoice:
        output_fields = self.request_object(
            first_message(request_words, self.options), choice_schema(self.options.choice_names))
        return read_choice(output_fields, self.options)

    def correct_texts(self, refused_choice: VisionChoice, refusal_text: str) -> VisionChoice:
        """The same choice with the texts written again."""
        output_fields = self.request_object(
            "Il repo ha rifiutato il commit con i tuoi testi. Il messaggio del controllo è questo:\n\n"
            f"```text\n{refusal_text}\n```\n\nCorreggi la forma dei testi che il controllo respinge e restituisci di nuovo "
            "l'intero oggetto. La Vision scelta non cambia.", choice_schema(self.options.choice_names))
        corrected_choice = read_choice({**output_fields, "vision": refused_choice.vision}, self.options)
        return replace(refused_choice, **{field_name: getattr(corrected_choice, field_name)
                                          for field_name in self.options.text_fields(refused_choice)})


class RequestAssignment:
    """Writes in the row of a Request the link to its Vision, and the Request in the Vision, with one commit, which also
    holds the link in the table of the areas when it creates the Vision of an area."""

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
                print(f"the Visions or the areas changed meanwhile, {remaining_choices} choices left")
        raise ConversationError("the Visions changed during every choice, or the areas of the project did")

    def assign_once(self) -> bool:
        project_root = self.work_request.project_root
        options = project_options(project_root)
        if unused_reason := RoutingFile(project_root).unused_reason:
            print(f"{ROUTING_PATH} is not used: {unused_reason}")
        conversation = AssignmentConversation(
            project_root, f"triage · {self.work_request.request_slug}", self.setting, options)
        self.conversations.append(conversation)
        print(f"conversation {conversation.session_id}  {self.setting.model} {self.setting.effort}")
        choice = conversation.choose(self.work_request.request_words)
        for remaining_corrections in range(MAX_CORRECTIONS, -1, -1):
            print(json.dumps(asdict(choice), indent=1, ensure_ascii=False))
            refusal_text = self.write_choice(choice, options, conversation.session_id)
            if not refusal_text:
                return True
            print(f"commit refused, {remaining_corrections} corrections left:\n{refusal_text}")
            if remaining_corrections:
                choice = conversation.correct_texts(choice, refusal_text)
        chosen_vision = options.chosen_vision(choice)
        if not chosen_vision:
            return False
        # The row is the source of the assignment, and holds no text of the conversation.
        print(f"{chosen_vision.vision_id} does not list the Request: its text was refused")
        return not self.commit_row(chosen_vision)

    def write_choice(self, choice: VisionChoice, options: AssignmentOptions, session_id: str) -> str:
        """Returns what a hook said when it refused the commit, else ''."""
        project_root, request_id = self.work_request.project_root, self.work_request.request_id
        chosen_area, chosen_vision = options.chosen_area(choice), options.chosen_vision(choice)
        vision_changes = self.vision_changes(chosen_vision, choice) if chosen_vision else []
        routing_file = self.committed_routing_file() if chosen_area and not chosen_vision else None
        self.work_request.refresh()
        if project_options(project_root) != options:
            raise ProjectChanged
        if chosen_vision:
            if chosen_area:
                print(f"area «{chosen_area.name}»: {chosen_vision.vision_id}")
            return self.commit_row(chosen_vision, *vision_changes)
        vision_name = chosen_area.name if chosen_area else choice.new_name
        vision = new_vision(project_root, vision_name, choice.new_purpose, choice.new_slug)
        vision_text = new_vision_text(vision, request_id, choice.request_summary, session_id)
        file_changes = [FileChange(RepositoryFile(project_root, vision.relative_path), vision_text)]
        if routing_file:
            print(f"area «{chosen_area.name}»: {vision.vision_id}, new")
            file_changes.append(FileChange(routing_file, options.declared_areas.with_vision(chosen_area, vision)))
        return self.commit_row(vision, *file_changes)

    def committed_routing_file(self) -> RoutingFile:
        """The file of the areas, whose commit must not hold a change of another session."""
        routing_file = RoutingFile(self.work_request.project_root)
        if not routing_file.wait_for_commit():
            raise InvalidRequest(f"{ROUTING_PATH} has a change of another session that is not committed")
        return routing_file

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
