"""The conversation that corrects a rejected work: it creates one task, executes it, publishes it and concludes it.

`correction/correction-contract.md` is the first part of its first message. The second one, «La correzione», holds the
rejection, what the task must hold, its place, the requirements and what the earlier jobs have left. The names of the
fields here are the ones of the contract.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from activity_models import ModelSetting
from answer_texts import refusal_details
from assessed_work import AssessedWork, WorkRequirement
from assessment_agent import path_lines
from assessment_cell import NOT_WORKING, AssessmentFact
from conversation import Conversation, ConversationError, object_schema, projects_description, read_rule
from correction_task import CorrectionTasks
from delivery_conversation import (
    DELIVERY_SCHEMA, FULL_TEXT, MAX_LISTED_FILES, WORK_SCHEMA, WRITING_PERMISSION_MODE, DeliveryReport, EarlierWork,
    ReportedFile, listed_part, read_delivery_report,
)
from installed_program import INSTALLED_PLUGINS_PATH
from requirement_file import STATE_COLUMN, requirement_cells

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
CONTRACT_PATH = PLUGIN_ROOT / "correction" / "correction-contract.md"
CONCLUDED, STOPPED, FAILED = "concluded", "stopped", "failed"
CORRECTION_RESULTS = (CONCLUDED, STOPPED, FAILED)
DELIVERY_FIELDS = {name: schema for name, schema in DELIVERY_SCHEMA["properties"].items() if name != "failure_reason"}
CORRECTION_SCHEMA = object_schema(
    outcome={"type": "string", "enum": list(CORRECTION_RESULTS)},
    reason={"type": "string"},
    summary=FULL_TEXT,
    changed_files=WORK_SCHEMA["properties"]["changed_files"],
    **DELIVERY_FIELDS,
)


@dataclass(frozen=True)
class CorrectionReport:
    outcome: str
    reason: str
    summary: str
    changed_files: tuple[ReportedFile, ...]
    delivery: DeliveryReport


def read_correction_report(output_fields: dict) -> CorrectionReport:
    try:
        delivery_fields = {name: output_fields[name] for name in DELIVERY_FIELDS}
        return CorrectionReport(
            output_fields["outcome"], output_fields["reason"].strip(), output_fields["summary"],
            tuple(ReportedFile(**fields) for fields in output_fields["changed_files"]),
            read_delivery_report({**delivery_fields, "failure_reason": ""}))
    except (KeyError, TypeError, AttributeError) as error:
        raise ConversationError(f"the output is not a report on the correction: {error!r}") from None


# <editor-fold desc="The first message">
@dataclass(frozen=True)
class CorrectionAssignment:
    """`refused_names` is empty when the human has refused the result with words alone. `proof_path` is the file with the
    checks of the Assessment that has rejected the work."""
    work: AssessedWork
    tasks: CorrectionTasks
    refused_names: Sequence[str]
    busy_files: Sequence[Path]
    proof_path: Path | None
    earlier_work: EarlierWork | None

    @property
    def fact(self) -> AssessmentFact:
        return self.work.record.fact

    def description(self) -> str:
        busy_lines = [f"`{file_path}`" for file_path in self.busy_files[:MAX_LISTED_FILES]]
        if hidden_count := len(self.busy_files) - len(busy_lines):
            busy_lines.append(f"altri {hidden_count}, che `git status` elenca")
        registered_roots = {project_id: str(project_root)
                            for project_id, project_root in self.work.work_package.registered_roots.items()}
        return "\n\n".join(filter(None, (
            self.opening_part(), self.refusal_part(),
            listed_part("I deliverable della task", self.deliverable_lines()),
            listed_part("Le task della correzione che esistono già", self.task_lines(), "Nessuna: crea la task."),
            self.earlier_work.description() if self.earlier_work else "",
            "# I requirement del lavoro", *map(self.requirement_part, self.work.requirements),
            f"# Il record della roadmap\n\n{self.work.record.package_row.record_text}",
            f"# La Vision e il Definition Document\n\n{path_lines(self.work.design_paths(), 'Il record non ne nomina.')}",
            listed_part("I file già modificati da altre session", busy_lines, "Nessuno."),
            f"# Dove leggere\n\n{projects_description(registered_roots)}".strip(),
            "Esegui adesso la correzione, fino alla conclusione della task.")))

    def opening_part(self) -> str:
        record, place = self.work.record, self.tasks.place
        return (f"# La correzione\n\n"
                f"- work package: {record.package_number} della roadmap di `{record.roadmap_project}`\n"
                f"- progetto in cui lavori: `{place.project.project_name}`, nella cartella corrente\n"
                f"- frase della Description: «{self.tasks.phrase}»\n"
                f"- campo Work Package: `{self.tasks.roadmap_pointer()}`\n"
                f"- sede della task: {self.place_text()}")

    def place_text(self) -> str:
        perimeter, is_epic = self.tasks.place.perimeter, self.tasks.place.is_epic
        if perimeter is None:
            return "nessuna epica e nessuna lista custom. Il campo Parent Task resta vuoto"
        return (f"una task child dell'epica {perimeter.task_id}. Il campo Parent Task contiene `{perimeter.task_id}`" if is_epic
                else f"un membro della lista custom {perimeter.task_id}. Il campo Parent Task resta vuoto")

    def refusal_part(self) -> str:
        refusing_subject = "L'umano ha usato il risultato, e ha risposto «Non funziona»" if self.fact.outcome == NOT_WORKING \
            else "Il lavoro è stato respinto"
        proof_text = f"\n\nI controlli dell'Assessment, con ciò che ha eseguito e osservato, sono in `{self.proof_path}`." \
            if self.proof_path else ""
        return f"# Il rifiuto\n\n{refusing_subject}:\n\n<rifiuto>\n{self.fact.fact_text}\n</rifiuto>{proof_text}"

    def deliverable_lines(self) -> list[str]:
        """One for every rejected requirement, or one alone for the words of the human."""
        if self.refused_names:
            return [f"`{requirement_name}`, con ciò che il rifiuto e il suo stato dicono che manca"
                    for requirement_name in self.refused_names]
        return [f"ciò che l'umano ha chiesto: {refusal_details(self.fact)}"]

    def task_lines(self) -> list[str]:
        return [f"{found.reference.task_id}, in `{found.file_path}`, con la Prog {found.progress or 'assente dalla lista'}. "
                "Riprendila" for found in self.tasks.current_tasks()]

    @staticmethod
    def requirement_part(requirement: WorkRequirement) -> str:
        state_text = requirement_cells(requirement.place.file_path.read_text(encoding="utf-8"),
                                       requirement.place.requirement_id).get(STATE_COLUMN, "")
        return (f"## {requirement.name}\n\n"
                f"Si trova in `{requirement.place.file_path}`. Fonte: {requirement.source_text or 'nessuna'}\n\n"
                f"<requirement>\n{requirement.requirement_text}\n</requirement>\n\n"
                f"<verifica>\n{requirement.verification_text or 'Nessuna.'}\n</verifica>\n\nLo stato: {state_text}")
# </editor-fold>


class CorrectionAgent(Conversation):
    """It works in the project of the task, whose permission mode must let it write without the human: what would ask a
    permission is denied."""

    def __init__(self, work: AssessedWork, project_root: Path, runs_folder: Path, setting: ModelSetting):
        readable_folders = [*work.work_package.registered_roots.values(), PLUGIN_ROOT, INSTALLED_PLUGINS_PATH.parent, runs_folder]
        super().__init__(project_root, f"correzione · {work.package_name}", setting, [
            "--permission-mode", WRITING_PERMISSION_MODE, "--permission-prompts", "none",
            "--allowedTools", *(read_rule(readable_folder / "**") for readable_folder in readable_folders),
            "--disallowedTools", "AskUserQuestion", "Agent"])

    def correct_work(self, assignment: CorrectionAssignment) -> None:
        contract_text = CONTRACT_PATH.read_text(encoding="utf-8").strip()
        self.send_message(f"{contract_text}\n\n---\n\n{assignment.description()}\n")

    def complete_work(self, fault_lines: str) -> None:
        self.send_message(f"Il comando ha controllato i file e git, e la correzione non è conclusa:\n\n{fault_lines}\n\n"
                          "Completa adesso ciò che manca. È l'unico controllo che ricevi, e dopo il comando ti chiede di "
                          "nuovo l'oggetto.")

    def report_work(self) -> CorrectionReport:
        return read_correction_report(self.request_object(
            "Restituisci adesso l'oggetto, con i field che il contratto elenca. Non modificare file.", CORRECTION_SCHEMA))
