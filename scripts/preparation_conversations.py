"""The two conversations of the preparation: the one that writes the tasks, and the one that judges the questions.

The texts of `preparation/` describe their work and their outputs, and the names of the fields here are the ones of
those texts. The judge does not know the consequences of its verdict, and never receives the work of the author of the
tasks: it can read neither the task files nor the ids of the tasks of a missing choice.
"""

import json
import os
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from activity_models import ModelSetting
from change_request import RequestFile
from conversation import Conversation, ConversationError, read_rule, reading_options
from repository_file import InvalidRequest
from work_package import CHANGE_REQUESTS_FOLDER, OPEN_PACKAGES_ANCHOR, TASK_ID_PATTERN, WorkPackage

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
CONTRACT_PATH = PLUGIN_ROOT / "preparation" / "preparation-contract.md"
JUDGMENT_PATH = PLUGIN_ROOT / "preparation" / "preparation-judgment.md"
# The first line of the message that opens the second phase; the contract of the preparation states it.
DELIVERY_MESSAGE = "Consegna le domande bloccanti."
BLOCK_SIGNAL = re.compile(rf"^\s*⛔ Change request bloccante: `?({CHANGE_REQUESTS_FOLDER}/[^\s`]+\.md)", re.M)
QUESTION_START = re.compile(r"^\s*(?:[-*]\s+)?\**([DP]\d+)\b(?!\.\w)")
BLOCK_END = re.compile(r"^(?:#{1,6}\s|---\s*$)")
VERDICT_VALUES = ("yes", "no", "doubtful")

STRING_LIST = {"type": "array", "items": {"type": "string"}}


def object_schema(**properties: dict) -> dict:
    return {"type": "object", "additionalProperties": False, "required": list(properties), "properties": properties}


TASKS_SCHEMA = object_schema(
    tasks={"type": "array", "items": object_schema(
        task_id={"type": "string", "pattern": r"^T\d+$"}, requirement_ids=STRING_LIST)},
    missing_choices={"type": "array", "items": object_schema(
        choice_id={"type": "string", "pattern": r"^S\d+$"}, question_text={"type": "string"},
        requirement_ids=STRING_LIST, task_ids=STRING_LIST)},
    uncovered_requirements=STRING_LIST,
)
VERDICTS_SCHEMA = object_schema(verdicts={"type": "array", "items": object_schema(
    question_id={"type": "string"}, changes_object={"enum": list(VERDICT_VALUES)},
    binds_beyond_task={"enum": list(VERDICT_VALUES)}, missing_object={"type": "string"},
    repeated_choice={"type": "string"}, reason={"type": "string"},
)})


@dataclass(frozen=True)
class MissingChoice:
    choice_id: str
    question_text: str
    requirement_ids: tuple[str, ...]


@dataclass(frozen=True)
class WrittenTasks:
    requirements_of_task: dict[str, tuple[str, ...]]
    missing_choices: tuple[MissingChoice, ...]
    uncovered_requirements: tuple[str, ...]


@dataclass(frozen=True)
class Verdict:
    """The judgment of a question, whose text comes from a preflight or from the missing choices."""
    question_id: str
    question_text: str
    task_id: str
    changes_object: str
    binds_beyond_task: str
    missing_object: str
    repeated_choice: str
    reason: str

    @property
    def is_architecture(self) -> bool:
        return self.changes_object == "yes"

    @property
    def is_blocking(self) -> bool:
        return self.is_architecture and self.binds_beyond_task == "yes"

    @property
    def is_doubtful(self) -> bool:
        return self.changes_object == "doubtful" or (self.is_architecture and self.binds_beyond_task == "doubtful")

    @property
    def question_key(self) -> tuple[str, str]:
        """The same for a missing choice and for the question of a preflight that repeats it."""
        return ("", self.repeated_choice) if self.repeated_choice else (self.task_id, self.question_id)

    def summary_line(self) -> str:
        labels = [label for label, holds in (("architecture", self.is_architecture), ("blocking", self.is_blocking),
                                             ("doubtful", self.is_doubtful)) if holds]
        return (f"{self.task_id or 'work package'} {self.question_id}: {', '.join(labels) or 'no architecture'}"
                f"{f' (repeats {self.repeated_choice})' if self.repeated_choice else ''} — {self.reason}")


def distinct_verdicts(verdicts: Sequence[Verdict]) -> list[Verdict]:
    """One verdict for each question, the most severe one: a missing choice can come back in a preflight."""
    distinct: dict[tuple[str, str], Verdict] = {}
    for verdict in sorted(verdicts, key=lambda found: (found.is_blocking, found.is_architecture, found.is_doubtful)):
        distinct[verdict.question_key] = verdict
    return list(distinct.values())


def question_blocks(final_text: str) -> dict[str, str]:
    """The text of every question and proposal of a preflight, by id: its first occurrence, which is the whole one."""
    blocks: dict[str, list[str]] = {}
    current_lines: list[str] = []
    for line_text in final_text.splitlines():
        question_start = QUESTION_START.match(line_text)
        if question_start:
            current_lines = []
            blocks.setdefault(question_start[1], current_lines)
        elif BLOCK_END.match(line_text):
            current_lines = []
        current_lines.append(line_text)
    return {question_id: "\n".join(block_lines).strip() for question_id, block_lines in blocks.items()}


def package_description(work_package: WorkPackage) -> str:
    return (
        f"# Il work package\n\n"
        f"- progetto della roadmap: `{work_package.package_name.split('/')[0]}`, nel file `{work_package.roadmap_path}`\n"
        f"- numero d'ordine: {work_package.package_name.split('/')[1]}\n"
        f"- progetto dei requirement: `{work_package.requirement_project}`, nella cartella corrente\n"
        f"- requirement: {', '.join(work_package.requirement_ids)}, in "
        f"{', '.join(f'`{path.relative_to(work_package.project_root)}`' for path in work_package.requirement_files)}\n\n"
        f"La riga della roadmap:\n\n{work_package.row_text}\n"
    )


def projects_description(projects: dict[str, str]) -> str:
    project_lines = "".join(f"  - `{project_id}`: `{project_root}`\n" for project_id, project_root in projects.items())
    return f"- progetti del registro, di cui puoi leggere i file:\n{project_lines}"


class WritingConversation(Conversation):
    """It divides the package into tasks. It works with the permission mode of the project, and what would ask a
    permission is denied, because nobody is there to give it."""

    def __init__(self, work_package: WorkPackage, projects: dict[str, str], tasks_folder: Path, permission_mode: str,
                 setting: ModelSetting):
        readable_roots = [*(Path(project_root).resolve() for project_root in projects.values()), PLUGIN_ROOT]
        super().__init__(work_package.project_root, f"preparazione · {work_package.package_name}", setting, [
            "--permission-mode", permission_mode, "--permission-prompts", "none",
            "--allowedTools", *(read_rule(readable_root / "**") for readable_root in readable_roots),
            "--disallowedTools", "AskUserQuestion", "Agent", f"Edit(/{work_package.roadmap_path})",
        ])
        self.work_package = work_package
        self.projects = projects
        self.tasks_folder = tasks_folder

    def write_tasks(self) -> WrittenTasks:
        roadmap_link = os.path.relpath(self.work_package.roadmap_path, self.work_package.project_root)
        self.send_message(
            f"{CONTRACT_PATH.read_text(encoding='utf-8').strip()}\n\n---\n\n{package_description(self.work_package)}\n"
            f"- puntatore al work package, per ogni task: `{roadmap_link}#{OPEN_PACKAGES_ANCHOR}`\n"
            f"{projects_description(self.projects)}\nEsegui adesso la prima fase.\n")
        request_text = ("Restituisci adesso l'oggetto della prima fase, con i field che il contratto elenca. Riporta "
                        "soltanto le task che hai scritto e committato, e quelle che esistevano già.")
        written_tasks = self.request_tasks(request_text)
        faults = self.task_faults(written_tasks)
        if faults:
            fault_lines = "\n".join(f"- {fault_text}" for fault_text in faults)
            print(f"the tasks go back to the conversation:\n{fault_lines}")
            self.send_message("Il controllo della prima fase ha trovato questi errori:\n\n"
                              f"{fault_lines}\n\nCorreggili come stabilisce il contratto, e committa.")
            written_tasks = self.request_tasks(request_text)
            faults = self.task_faults(written_tasks)
        if faults:
            raise ConversationError(f"the tasks are not complete: {'; '.join(faults)}")
        return written_tasks

    def request_tasks(self, request_text: str) -> WrittenTasks:
        output_fields = self.request_object(request_text, TASKS_SCHEMA)
        try:
            return WrittenTasks(
                {task["task_id"]: tuple(task["requirement_ids"]) for task in output_fields["tasks"]},
                tuple(MissingChoice(choice["choice_id"], choice["question_text"], tuple(choice["requirement_ids"]))
                      for choice in output_fields["missing_choices"]),
                tuple(output_fields["uncovered_requirements"]))
        except (KeyError, TypeError) as error:
            raise ConversationError(f"the output of the first phase has another form: {error!r}") from None

    def task_faults(self, written_tasks: WrittenTasks) -> list[str]:
        """What the output says and the files do not, in the words that the conversation receives."""
        faults = []
        covered_ids = {requirement_id for ids in written_tasks.requirements_of_task.values() for requirement_id in ids}
        questioned_ids = {requirement_id for choice in written_tasks.missing_choices
                          for requirement_id in choice.requirement_ids}
        expected_ids = set(self.work_package.requirement_ids)
        for requirement_id in sorted(expected_ids - covered_ids - set(written_tasks.uncovered_requirements)):
            faults.append(f"{requirement_id} non compare in nessuna task, e non è fra i requirement senza una task")
        for requirement_id in sorted(set(written_tasks.uncovered_requirements) - questioned_ids):
            faults.append(f"{requirement_id} è senza una task, e nessuna scelta mancante lo riporta")
        for requirement_id in sorted((covered_ids | set(written_tasks.uncovered_requirements)) - expected_ids):
            faults.append(f"{requirement_id} non è un requirement del work package")
        task_cells = self.work_package.task_cells()
        for task_id, requirement_ids in written_tasks.requirements_of_task.items():
            if not list((self.work_package.project_root / self.tasks_folder).glob(f"{task_id}-*.md")):
                faults.append(f"{task_id} non ha un file in {self.tasks_folder}/")
            for requirement_id in requirement_ids:
                if requirement_id in expected_ids and task_id not in TASK_ID_PATTERN.findall(task_cells[requirement_id]):
                    faults.append(f"la cella Task di {requirement_id} non contiene {task_id}")
        faults += [f"{file_path} contiene modifiche non committate"
                   for file_path in self.work_package.uncommitted_files()]
        return faults

    def deliver_questions(self, blocking_verdicts: Sequence[Verdict]) -> list[str]:
        """The second phase: the paths of the change requests that hold the questions."""
        question_texts = "\n\n".join(
            f"## {verdict.question_id}{f' del preflight di {verdict.task_id}' if verdict.task_id else ''}\n\n"
            f"<domanda>\n{verdict.question_text}\n</domanda>\n\n"
            f"- la risposta cambia un oggetto: `{verdict.changes_object}`\n"
            f"- la risposta vincola più task o più progetti: `{verdict.binds_beyond_task}`\n"
            f"- oggetto che manca o che cambia: {verdict.missing_object}\n- motivo: {verdict.reason}"
            for verdict in blocking_verdicts)
        result = self.send_message(f"{DELIVERY_MESSAGE}\n\n{question_texts}\n")
        final_message = str(result.get("result") or "")
        print(final_message.strip())
        request_paths = list(dict.fromkeys(BLOCK_SIGNAL.findall(final_message)))
        if not request_paths:
            raise ConversationError("the conversation delivered no blocking change request")
        for request_path in request_paths:
            self.check_delivery(request_path)
        return request_paths

    def check_delivery(self, request_path: str) -> None:
        # Its status is not checked: a triage can examine the request, or close it, as soon as it exists.
        try:
            blocked_work = RequestFile(self.project_root, request_path).fields.get("blocking", "no")
        except InvalidRequest as error:
            raise ConversationError(f"the change request {request_path} cannot be read: {error}") from None
        if blocked_work in ("no", ""):
            raise ConversationError(f"the change request is not blocking: {request_path}")


class JudgmentConversation(Conversation):
    """It judges the questions of one text, and can only read."""

    def __init__(self, work_package: WorkPackage, projects: dict[str, str], tasks_folder: Path, setting: ModelSetting,
                 judged_text: str):
        readable_roots = [*(Path(project_root).resolve() for project_root in projects.values()), PLUGIN_ROOT]
        super().__init__(work_package.project_root, f"giudizio · {work_package.package_name} {judged_text}", setting, [
            *reading_options(work_package.project_root, work_package.roadmap_path.parent, readable_roots),
            "--disallowedTools", *(read_rule(readable_root / tasks_folder / "**") for readable_root in readable_roots),
        ])
        self.work_package = work_package
        self.projects = projects

    def judge(self, question_texts: dict[str, str], source_text: str, task_id: str = "",
              judged_choices: Sequence[MissingChoice] = ()) -> list[Verdict]:
        """The verdict of every question of the text."""
        choice_lines = "\n\n".join(f"### {choice.choice_id}\n\n{choice.question_text}" for choice in judged_choices)
        self.send_message(
            f"{JUDGMENT_PATH.read_text(encoding='utf-8').strip()}\n\n---\n\n{package_description(self.work_package)}"
            f"{projects_description(self.projects)}\n"
            f"- task da cui provengono le domande: {task_id or 'nessuna'}\n"
            f"- voci da giudicare: {', '.join(question_texts)}\n\n"
            + (f"## Scelte già giudicate\n\n{choice_lines}\n\n" if judged_choices else "")
            + f"<testo-da-giudicare>\n{source_text.strip()}\n</testo-da-giudicare>\n")
        output_verdicts = self.request_verdicts("Restituisci adesso l'oggetto con la lista `verdicts`.")
        wrong_ids = {verdict.get("question_id") for verdict in output_verdicts} ^ question_texts.keys()
        if wrong_ids or len(output_verdicts) != len(question_texts):
            output_verdicts = self.request_verdicts(
                "La lista deve contenere un solo verdetto per ognuna di queste voci, e nessun altro: "
                f"{', '.join(question_texts)}. Restituisci di nuovo l'intero oggetto.")
        if sorted(str(verdict.get("question_id")) for verdict in output_verdicts) != sorted(question_texts):
            raise ConversationError(f"the verdicts are not those of {', '.join(question_texts)}")
        choice_ids = {choice.choice_id for choice in judged_choices}
        return [read_verdict(output_fields, question_texts, task_id, choice_ids) for output_fields in output_verdicts]

    def request_verdicts(self, request_text: str) -> list[dict]:
        output_verdicts = self.request_object(request_text, VERDICTS_SCHEMA).get("verdicts")
        if not isinstance(output_verdicts, list) or not all(isinstance(verdict, dict) for verdict in output_verdicts):
            raise ConversationError(f"the output is not a list of verdicts: {json.dumps(output_verdicts)[:500]}")
        return output_verdicts


def read_verdict(output_fields: dict, question_texts: dict[str, str], task_id: str, choice_ids: set[str]) -> Verdict:
    question_id = output_fields["question_id"]
    try:
        verdict_values = (output_fields["changes_object"], output_fields["binds_beyond_task"])
        if not set(verdict_values) <= set(VERDICT_VALUES):
            raise ConversationError(f"the verdict of {question_id} has unknown values: {verdict_values}")
        repeated_choice = output_fields["repeated_choice"]
        return Verdict(question_id, question_texts[question_id], task_id, *verdict_values,
                       output_fields["missing_object"], repeated_choice if repeated_choice in choice_ids else "",
                       output_fields["reason"])
    except (KeyError, TypeError) as error:
        raise ConversationError(f"the verdict of {question_id} has another form: {error!r}") from None
