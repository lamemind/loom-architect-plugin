"""The conversation of an Assessment: it has not done the work, and proves every requirement of the record.

`assessment/assessment-contract.md` is the first part of its first message. The second one, «Il lavoro», holds the record,
the requirements without their state, the objects of the design, the rules and a temporary folder.
"""

from collections.abc import Sequence
from pathlib import Path

from activity_models import ModelSetting
from assessed_work import AssessedWork, WorkRequirement
from assessment_report import REPORT_SCHEMA, AssessmentReport, read_report
from conversation import NO_GIT_STATUS, READING_TOOLS, Conversation, projects_description, read_rule
from installed_program import INSTALLED_PLUGINS_PATH

CONTRACT_PATH = Path(__file__).resolve().parent.parent / "assessment" / "assessment-contract.md"
# The first line of the message after a hook has refused the texts; the contract states it.
FORM_MESSAGE = "Correggi la forma dei testi."
PERMISSION_MODE = "auto"
# One object with every check of a large work could exceed the longest answer of the model.
REQUIREMENTS_OF_OBJECT = 4


# <editor-fold desc="The first message">
def requirement_part(requirement: WorkRequirement) -> str:
    return (f"### {requirement.name}\n\n"
            f"Si trova in `{requirement.place.file_path}`. Fonte: {requirement.source_text or 'nessuna'}\n\n"
            f"<requirement>\n{requirement.requirement_text}\n</requirement>\n\n"
            f"<verifica>\n{requirement.verification_text or 'Nessuna.'}\n</verifica>")


def path_lines(listed_paths: Sequence[Path], empty_text: str) -> str:
    return "\n".join(f"- `{listed_path}`" for listed_path in listed_paths) or empty_text


def work_text(work: AssessedWork, proof_folder: Path, human_words: str) -> str:
    registered_roots = {project_id: str(project_root)
                        for project_id, project_root in work.work_package.registered_roots.items()}
    requirement_parts = "\n\n".join(map(requirement_part, work.requirements))
    words_part = f"## Le parole dell'umano\n\nL'umano ha chiesto di ripetere l'Assessment: {human_words}\n\n" if human_words else ""
    return f"""\
# Il lavoro

- work package: {work.record.package_number} della roadmap di `{work.record.roadmap_project}`
- progetto della cartella corrente: `{work.work_package.project_id}`
- progetti del lavoro: {', '.join(f'`{project_id}`' for project_id in work.project_roots)}
- cartella temporanea: `{proof_folder}`

{projects_description(registered_roots)}
## Il record della roadmap

{work.record.package_row.record_text}

{words_part}## I requirement

La cella Stato non compare, perché la scrive chi ha svolto il lavoro.

{requirement_parts}

## La Vision e il Definition Document

{path_lines(work.design_paths(), 'Il record non ne nomina.')}

## I principle e gli standard

{path_lines(work.rule_paths(), 'I progetti del lavoro non ne contengono.')}

Prova adesso ogni requirement. Alla fine scrivi che cosa hai provato e che cosa manca: il comando ti chiede dopo l'oggetto.
"""
# </editor-fold>


class AssessmentAgent(Conversation):
    """It runs the suites and the product, so the commands are allowed as in the work of a project, and the tools that
    write a file are left out. What would ask a permission is denied, because nobody is there to give it."""

    turn_environment = NO_GIT_STATUS

    def __init__(self, work: AssessedWork, proof_folder: Path, setting: ModelSetting):
        self.work = work
        self.proof_folder = proof_folder
        readable_folders = [*work.work_package.registered_roots.values(), INSTALLED_PLUGINS_PATH.parent, proof_folder]
        super().__init__(work.work_package.project_root, f"assessment · {work.package_name}", setting, [
            "--permission-mode", PERMISSION_MODE, "--permission-prompts", "none", "--strict-mcp-config",
            "--tools", READING_TOOLS,
            "--allowedTools", *(read_rule(readable_folder / "**") for readable_folder in readable_folders)])

    def prove_requirements(self, human_words: str) -> None:
        contract_text = CONTRACT_PATH.read_text(encoding="utf-8").strip()
        self.send_message(f"{contract_text}\n\n---\n\n{work_text(self.work, self.proof_folder, human_words)}")

    def complete_proofs(self, fault_lines: str) -> None:
        self.send_message(f"Il comando ha controllato l'oggetto, che è incompleto:\n\n{fault_lines}\n\nEsegui adesso le "
                          "prove che mancano. È l'unico controllo che ricevi, e dopo il comando ti chiede di nuovo "
                          "l'intero oggetto.")

    def request_report(self, opening_text: str = "") -> AssessmentReport:
        """The report, asked for a few requirements at a time. The last object holds the violations."""
        requirement_names = [requirement.name for requirement in self.work.requirements]
        name_groups = [requirement_names[index:index + REQUIREMENTS_OF_OBJECT]
                       for index in range(0, len(requirement_names), REQUIREMENTS_OF_OBJECT)]
        found_requirements, found_violations = [], ()
        for group_number, name_group in enumerate(name_groups, 1):
            violations_text = ("In `violations` riporta le regole violate dal lavoro." if group_number == len(name_groups)
                               else "Lascia vuoto `violations`: lo riporti nell'ultimo oggetto.")
            message_parts = [opening_text if group_number == 1 else "",
                             f"Restituisci adesso l'oggetto {group_number} di {len(name_groups)}, con i soli requirement "
                             f"{', '.join(name_group)} e con i field che il contratto elenca. {violations_text}"]
            group_report = read_report(self.request_object("\n\n".join(filter(None, message_parts)), REPORT_SCHEMA))
            found_requirements += group_report.requirements
            found_violations = group_report.violations
        return AssessmentReport(tuple(found_requirements), found_violations)

    def correct_form(self, refusal_text: str) -> AssessmentReport:
        return self.request_report(f"{FORM_MESSAGE}\n\n```text\n{refusal_text.replace('```', '')}\n```")
