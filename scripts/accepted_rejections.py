"""The change request on a requirement that an Assessment has rejected, in a work that the human accepts as it is.

The requirement stays not satisfied, and nobody would decide on it: the change request brings it to the triage. The format
of the file belongs to the plugin that describes the change requests.
"""

import os
from dataclasses import dataclass
from pathlib import Path

from answer_texts import refusal_details
from assessment_cell import AssessmentFact
from blocking_request import free_path
from change_request import REQUESTS_FOLDER
from job_queue import slug_text
from judgment_section import quoted
from package_states import OpenRecord
from requirement_file import STATE_COLUMN, TEXT_COLUMN, requirement_cells
from work_package import PackageRequirement

REQUEST_TEXT = """\
---
status: open
blocking: no
origin: {requirement_project} · - · {package_name}
session: {session_id}
decided-by:
---

# {requirement_id} è stato respinto dall'Assessment, e l'umano ha accettato il lavoro

## Description

L'Assessment del work package {package_number} di {roadmap_project}, {title}, ha respinto il requirement \
{requirement_id}, in `{requirement_path}`. L'umano ha risposto «Accetta così», quindi il lavoro prosegue senza altre \
correzioni e il requirement conserva il proprio stato.

- il testo del requirement è {requirement_text}
- lo stato del requirement è {state_text}
- il motivo del rifiuto, del {instant}, è {rejection_text}

## Reason

La risposta dell'umano riguarda il lavoro, e non dice se il requirement va ancora realizzato.

## Impact

Se nessuno decide, il requirement resta non soddisfatto e nessun lavoro lo realizza.

- **Realizzare ciò che manca**: un lavoro nuovo completa il requirement, e un Assessment lo prova di nuovo
- **Modificare il requirement**: il suo testo descrive ciò che il lavoro ha prodotto
- **Ritirare il requirement**: il suo id passa fra quelli ritirati, e nessun lavoro lo nomina più
"""


@dataclass(frozen=True)
class AcceptedRejection:
    record: OpenRecord
    rejection: AssessmentFact
    requirement: PackageRequirement

    @property
    def request_slug(self) -> str:
        requirement_name = slug_text(f"{self.requirement.project_id} {self.requirement.requirement_id}")
        return f"accepted-rejection-{requirement_name}-in-{slug_text(self.record.package_name)}"

    def request_path(self, project_root: Path) -> str:
        """The path of its file: a new one, or the one that an interrupted answer has already written. The instant tells
        the same rejection from a later one of the same requirement."""
        for file_path in sorted((project_root / REQUESTS_FOLDER).glob(f"*-{self.request_slug}*.md")):
            if self.rejection.instant in file_path.read_text(encoding="utf-8", errors="replace"):
                return file_path.relative_to(project_root).as_posix()
        return free_path(project_root, self.request_slug)

    def request_text(self, project_root: Path) -> str:
        cells = requirement_cells(self.requirement.file_path.read_text(encoding="utf-8"), self.requirement.requirement_id)
        return REQUEST_TEXT.format(
            requirement_project=self.requirement.project_id, package_name=self.record.package_name,
            session_id=os.environ.get("CLAUDE_CODE_SESSION_ID") or "-", requirement_id=self.requirement.requirement_id,
            package_number=self.record.package_number, roadmap_project=self.record.roadmap_project,
            title=quoted(self.record.title), requirement_path=self.requirement.file_path.relative_to(project_root),
            requirement_text=quoted(cells[TEXT_COLUMN]), state_text=quoted(cells[STATE_COLUMN]),
            instant=self.rejection.instant, rejection_text=quoted(refusal_details(self.rejection)))
