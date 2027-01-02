"""The blocking change request on a work whose closing is still refused one hour after its Assessment has passed.

The recurring command tries the closing again at every activation, and its output is the only other place with the reason.
The format of the file belongs to the plugin that describes the change requests.
"""

import time
from pathlib import Path

from blocking_request import free_path
from change_request import REQUESTS_FOLDER
from job_queue import slug_text
from judgment_section import quoted
from package_states import OpenRecord
from repository_file import FormRefused, RepositoryFile
from request_closing import push_result

# A file that another session is changing keeps the closing from being written only for a while.
REPORT_DELAY_SECONDS = 3600

REQUEST_TEXT = """\
---
status: open
blocking: la chiusura di {package_name}
origin: {roadmap_project} · - · {package_name}
session: -
decided-by:
---

# La chiusura del work package {package_name} viene rifiutata

## Description

Il work package {package_number} di {roadmap_project}, {title}, ha superato l'Assessment il {instant} e non ha un uso da \
provare. Il comando ricorrente `assess-work.py enqueue` deve chiuderlo senza l'umano, ma la chiusura non riesce. \
Il motivo dell'ultimo tentativo è {refusal_text}

## Reason

Il comando non corregge la causa di un rifiuto, e riprova a ogni attivazione.

## Impact

Se nessuno decide, il lavoro resta «in chiusura» nella roadmap finché la causa non scompare.

- **Correggere la causa**: il comando chiude il lavoro all'attivazione successiva
- **Correggere il record nella roadmap**, quando il motivo riguarda una Request o un requirement che il record nomina
"""


def is_reported(requests_folder: Path, request_slug: str, fact_instant: str) -> bool:
    """Whether the same passed Assessment already has its change request, whatever was decided on it."""
    return any(fact_instant in file_path.read_text(encoding="utf-8", errors="replace")
               for file_path in requests_folder.glob(f"*-{request_slug}*.md"))


def report_refused_closing(record: OpenRecord, refusal_text: str, roadmap_root: Path) -> None:
    """Commits and pushes the change request in the project of the roadmap, when it is due and not yet written."""
    request_slug = f"refused-closing-{slug_text(record.package_name)}"
    if time.time() < record.fact.time + REPORT_DELAY_SECONDS:
        return
    if is_reported(roadmap_root / REQUESTS_FOLDER, request_slug, record.fact.instant):
        return
    request_file = RepositoryFile(roadmap_root, free_path(roadmap_root, request_slug))
    request_text = REQUEST_TEXT.format(
        package_name=record.package_name, package_number=record.package_number, roadmap_project=record.roadmap_project,
        title=quoted(record.title), instant=record.fact.instant, refusal_text=quoted(refusal_text))
    if hook_refusal := request_file.commit_text(request_text, f"change request: {request_slug}"):
        raise FormRefused(hook_refusal)
    print(f"  {record.package_name}: change request {request_file.relative_path}  {push_result(request_file)}")
