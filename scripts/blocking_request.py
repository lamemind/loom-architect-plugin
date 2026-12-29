"""The blocking change request on a small Request that no other job realizes by itself.

The command writes it, and not a conversation, which would be missing just when `claude` does not answer. The format of
the file belongs to the plugin that describes the change requests.
"""

from collections.abc import Sequence
from datetime import date
from pathlib import Path

from change_request import REQUESTS_FOLDER
from delivery_conversation import DeliveredCommit
from delivery_progress import DeliveryProgress
from job_queue import slug_text
from judgment_section import quoted
from repository_file import FormRefused, RepositoryFile
from request_closing import push_result

REQUEST_TEXT = """\
---
status: open
blocking: il lavoro su {request_name}
origin: {project_id} · - · {request_name}
session: {session_id}
decided-by:
---

# Il lavoro su {request_name} è fallito, e nessun altro job parte da solo

## Description

La Request {request_name} è piccola e approvata, e il suo requirement è {requirement_id} di {project_id}, in \
`{requirement_path}`. Il comando `deliver-request.py` ha provato a realizzarla, e questi job sono falliti:

{failure_lines}

{reached_text} L'output di ogni job e la patch con il lavoro annullato si trovano nella cartella della sua esecuzione.

## Reason

Il comando esegue al massimo due job per la stessa approvazione, e non sceglie come proseguire. Il motivo dei \
fallimenti può essere nel codice, nel requirement o nel PC.

## Impact

Se nessuno decide, la Request resta approvata e non consegnata.

- **Rilanciare il lavoro**, dopo aver rimosso la causa, con `deliver-request.py enqueue --project {request_project} \
{request_id}`. Il lavoro riparte dal primo job, e non ripete ciò che è già pubblicato
- **Rinunciare a questa approvazione**, con `deliver-request.py reject`. La Request torna nella sua Vision, e un nuovo \
giudizio può riscriverne il requirement
"""


def reached_text(commits: Sequence[DeliveredCommit]) -> str:
    if not commits:
        return "Nessun commit del lavoro risulta nel progetto."
    commit_names = ", ".join(f"`{commit.commit[:10]}`" for commit in commits)
    return f"I commit del lavoro già presenti nel progetto sono {commit_names}."


def free_path(project_root: Path, request_slug: str) -> str:
    """The path of a file whose slug no other change request has, on any date."""
    requests_folder = project_root / REQUESTS_FOLDER
    slug_number = 1
    while True:
        file_slug = f"{request_slug}-{slug_number}" if slug_number > 1 else request_slug
        if not list(requests_folder.glob(f"*-{file_slug}.md")):
            return f"{REQUESTS_FOLDER}/{date.today().isoformat()}-{file_slug}.md"
        slug_number += 1


def write_blocking_request(project_id: str, project_root: Path, requirement_path: str, requirement_id: str,
                           progress: DeliveryProgress) -> str:
    """Commits and pushes the change request in the project of the requirement, and returns its path."""
    request_project, _, request_id = progress.request.partition("·")
    relative_path = free_path(project_root, f"undelivered-{slug_text(progress.request)}")
    request_file = RepositoryFile(project_root, relative_path)
    failure_lines = "\n".join(f"- esecuzione `{failed_job.run_id}`: {quoted(failed_job.reason)}"
                              for failed_job in progress.failed_jobs)
    request_text = REQUEST_TEXT.format(
        request_name=progress.request, project_id=project_id, session_id=progress.session or "-",
        requirement_id=requirement_id, requirement_path=requirement_path, failure_lines=failure_lines,
        reached_text=reached_text(progress.delivery.commits if progress.delivery else ()),
        request_project=request_project, request_id=request_id)
    commit_message = f"change request: undelivered-{slug_text(progress.request)}"
    if hook_refusal := request_file.commit_text(request_text, commit_message):
        raise FormRefused(f"the change request is not written: {hook_refusal}")
    print(f"change request {relative_path}  {push_result(request_file)}")
    return relative_path
