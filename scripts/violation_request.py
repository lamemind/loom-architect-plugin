"""The change request on a rule that an Assessment has found violated: it does not reject the work, and the triage decides.

The format of the file belongs to the plugin that describes the change requests.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from assessment_report import RuleViolation
from change_request import REQUESTS_FOLDER
from job_queue import slug_text
from judgment_section import quoted
from project_files import first_heading, read_text

REQUEST_TEXT = """\
---
status: open
blocking: no
origin: {project_id} · - · {package_name}
session: {session_id}
decided-by:
---

# Il lavoro {package_name} viola la regola «{rule_title}»

## Description

L'Assessment del work package {package_number} di {roadmap_project}, {package_title}, ha trovato una regola violata in \
{project_id}. La regola è {rule_title_quoted}, in `{rule_path}`.

{violation_lines}

## Reason

Una regola violata non respinge il lavoro, e l'Assessment non corregge ciò che trova.

## Impact

Se nessuno decide, il prodotto e la regola restano in contrasto.

- **Correggere il prodotto**: un lavoro nuovo lo riporta entro la regola
- **Ammettere l'eccezione o modificare la regola**: la decisione viene registrata nell'oggetto che contiene la regola
"""


@dataclass(frozen=True)
class ViolatedRule:
    """Every violation of one rule in one project, which needs one decision."""
    package_name: str
    package_title: str
    session_id: str
    project_id: str
    rule_path: Path
    violations: Sequence[RuleViolation]

    @property
    def request_slug(self) -> str:
        return f"violated-{slug_text(self.rule_path.stem)}-in-{slug_text(self.package_name)}"

    def is_reported(self, project_root: Path) -> bool:
        """Whether an earlier Assessment of the same work has already reported the rule, whatever was decided on it."""
        return any((project_root / REQUESTS_FOLDER).glob(f"*-{self.request_slug}.md"))

    @property
    def request_path(self) -> str:
        return f"{REQUESTS_FOLDER}/{date.today().isoformat()}-{self.request_slug}.md"

    def request_text(self, shown_path: str) -> str:
        """`shown_path` is the path of the rule, as the reader of the change request finds it."""
        rule_title = first_heading(read_text(self.rule_path))
        roadmap_project, _, package_number = self.package_name.partition("/")
        violation_lines = "\n".join(f"- la frase violata è {quoted(violation.rule_sentence)}, e il fatto osservato è "
                                    f"{quoted(violation.fact)}" for violation in self.violations)
        return REQUEST_TEXT.format(
            project_id=self.project_id, package_name=self.package_name, session_id=self.session_id,
            package_number=package_number, roadmap_project=roadmap_project, package_title=quoted(self.package_title),
            rule_title=rule_title, rule_title_quoted=quoted(rule_title), rule_path=shown_path,
            violation_lines=violation_lines)


def violated_rules(package_name: str, package_title: str, session_id: str, violations: Sequence[RuleViolation]
                   ) -> list[ViolatedRule]:
    violations_of_rule: dict[tuple[str, str], list[RuleViolation]] = {}
    for violation in violations:
        violations_of_rule.setdefault((violation.project, violation.rule_path), []).append(violation)
    return [ViolatedRule(package_name, package_title, session_id, project_id, Path(rule_path), rule_violations)
            for (project_id, rule_path), rule_violations in violations_of_rule.items()]
