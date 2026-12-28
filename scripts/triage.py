#!/usr/bin/env -S python3 -IB
"""The triage: a conversation proposes the solution of a change request, or assigns a Request to a Vision.

Usage:
  triage.py enqueue --delegation <file> --projects <registry.json> --shared <folder>
                    [--project-settings <path>] [--shuttle-home <folder>] [--dry-run]
                    (--project <id> (<request>... | --every-open) | --every-project) [--work-requests]
  triage.py enqueue <the same options> --earlier-proposals (--project <id> [<request>...] | --every-project)
  triage.py run --project <id> --delegation <file> --projects <registry.json> --shared <folder>
                [--project-settings <path>] [--earlier-proposals] <request>
  triage.py answer --project <id> --projects <registry.json> --decision approve|reject [--permission-mode <mode>]
                   [--shuttle-home <folder>] <request>
  triage.py run-answer (--decision approve|reject | --decision delegate --delegation-row <row>)
                       [--permission-mode <mode>] <request>
  triage.py close --project <id> --projects <registry.json> --decision approve|leave <request>
  triage.py record (--status taken --link <path> | --status discarded --reason-file <file>) <request>

<request> is the file of a change request, as a path from the root of the project; `enqueue` accepts its name alone. It
can also be a Request, an idea of the human, as `architecture/architecture-work-requests.md#RQ<n>` or as `RQ<n>`.
--delegation is the file of the human with the case types and the delegated outcomes, in the format that
check-delegation.py describes. --projects is the registry, a JSON file with the key `projects`, id -> root: every triage
can read the files of all of them. --shared is the folder `architecture/` with the objects common to several projects.
--project-settings is the path, from the root of a project, of the JSON file whose key `permissionMode` is the
permission mode of its conversations: an execution under the delegation works with it, and with `manual`, which cannot
write, when the option, the file or the key is missing, or when the mode skips the permissions.

`enqueue` writes one job for each request in the lane `triage` of the queue of the shuttle: --shuttle-home, or
$LOOM_SHUTTLE_HOME. The blocking requests come first. A request can receive a triage when its status is `open`, so that
it has none, when it is neither in the queue nor running, and when it has no change that nobody has committed. With
named requests nothing is written when one of them cannot receive it. --every-open takes every request of the project
that can, and prints the open ones that it leaves out. --dry-run prints the list and writes nothing.

--every-project does the same in every project of the registry, and is made to run again and again without the human.
It also leaves out a request whose last triage ended without a result, for any reason, until a commit changes the
file: the same fault would come back at every run. The human enqueues such a request by naming it, or its project. A
project that cannot be read is printed as `unreadable`, and does not stop the others.

`run` is the job. It works in the project that holds the request, the working directory, and only as a job of the
shuttle, so that every triage shows among the executions:

1. a request whose status is no longer `open` ends the job: `skipped`
2. a conversation that can only read (triage_conversation.py) receives the contract of the triage, the section of the
   case types and the request. It writes its examination in the chat, with the evidence and the doubts, and only then
   returns the proposal, so that an error that it finds is corrected before the file exists. Its id is chosen here, for
   the human who resumes it
3. a theme or a moment that the files do not confirm (theme_and_moment.py) goes back to the conversation, which
   corrects these values alone up to MAX_CORRECTIONS times; after that the job is a fault, and the file is the original
   one. When somebody closed or changed the request in the meantime the proposal is dropped: `discarded`
4. when the delegation allows an `archive`, which needs no other change, the request is closed with the row that allows
   it: `applied`. An archiving whose examination found other facts goes on with the point 5, because nobody reads the
   examination of a request closed so, and only the conversation can hand them over
5. otherwise the proposal is written with the status `proposed`. When the delegation allows its outcome, a new job
   brings it to the conversation, which executes it: `delegated`. In every other case the proposal waits for the human:
   `proposed`. The same happens, with the reason in the proposal, when the commit of the point 4 is refused, and when
   the file of the delegation has a wrong row
6. a hook that refuses the commit of a proposal sends its message back to the conversation, which writes the texts
   again up to MAX_CORRECTIONS times; after that the job ends with `refused`, and the file is the original one
7. after `applied`, `delegated` and `proposed` the commit is pushed, in every project, as the versioning rules of the
   human prescribe

Every commit holds the file of the request alone. A push that git refuses, or a project without a remote that git
reaches, is no fault, and the push is not repeated. The last
line of the output names the outcome and what happened to the push, and the tokens go to
$LOOM_SHUTTLE_RUN_DIR/tokens.txt.

The answer of the human to a proposal, whose request has the status `proposed`, reaches its conversation without a chat
of the human: the human answers from the detail of the request, and reads the chat only when it stops.
- `answer` writes in the lane `triage` the job that brings the decision to the conversation: `approve` sends the message
  of approval that the contract of the triage states, `reject` asks for another solution. The name of the job sorts
  before the names of the triages, which start with the year, so the lane launches it first: the human waits for it.
  --permission-mode is the one of the project, and `bypassPermissions` is refused
- `run-answer` is that job: the conversation executes the decision in one turn, in which whatever would ask a
  permission is denied, and the commits are pushed as after `run`. The last line is `closed` when the conversation
  closed the request, and `waiting` when it stopped with a question, or with a solution that it could not complete
- `run-answer --decision delegate` is the job that `run` writes when the delegation allows the solution: nobody
  answered, and the message carries the row of the delegation. Its name sorts after the answers of the human and before
  the triages. It is written once, so a request left `proposed` waits for the human. A request that the conversation
  closes without `decided-by: delegate`, or with a review of the human, is a fault: its record would be false
- `close` closes the request without the conversation, with `decided-by: human`: `approve` when the outcome of the
  proposal is `archive`, which needs no other change, and `leave` when the human decides not to intervene.
  With `approve` the outcome also carries the summary of the proposal, and nobody verifies the fact again

A Request is a row of a file that every session shares, and its triage gives it a Vision, without the human:
- --every-open and --every-project leave the Requests out, unless --work-requests asks for them. A named Request needs
  no option. --every-project assigns again a Request whose triage ended without a Vision only when its words change: the
  other rows, the status and the date of the commit do not count
- `run` gives a conversation without tools the words of the Request and the name and the purpose of every Vision of the
  project (request_assignment.py). The conversation chooses one or names a new one. The command writes `taken` and the
  link in the row, adds the Request to the Vision, or creates the Vision as a draft, and commits these files alone. The
  last line is `assigned`, or `refused` when a hook refuses a new Vision after MAX_CORRECTIONS corrections
- a Vision with a change of another session, which waits up to LOCK_ATTEMPTS seconds, or out of its format, stays as it
  is: the row alone is written, and the output says why. When the Visions change during the choice, the choice is made
  again with the new list. `discarded` concerns a change of the row of the Request alone
- --earlier-proposals takes the Requests that an earlier version of this command left `proposed` with another outcome than
  `discard`, also after a triage without a result. Their proposal stays in the file, for whoever designs the Vision. No
  other command assigns them
- `record` is run by a conversation of that version, in the project, when the human confirmed an outcome and its objects
  are written. It writes in the row `taken` with the link, a path from `architecture/` that may end with `#` and the id
  of a requirement, or `discarded` with the reason. `--reason-file -` reads the standard input
- `close` accepts `leave` alone, which discards the Request, and refuses it when the proposal is already to discard it
- `run-answer` prints `closed` when the row is concluded. It refuses the decision `delegate`

Exit codes of `run` and `run-answer`: 0 the job worked, whatever the outcome · 1 a fault: the conversation, git, or a
file that cannot be read · 2 wrong usage · 143 stopped by SIGTERM. Exit codes of `enqueue` and `answer`: 0 jobs
written or listed · 2 nothing written. Exit codes of `close` and `record`: 0 closed · 1 a fault, or a hook that refused
the commit, and the file is the original one · 2 wrong usage, or a request that cannot be closed so.
"""

import argparse
import json
import os
import signal
import sys
from collections.abc import Callable, Sequence
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PLUGIN_ROOT / "scripts"))  # -I leaves out the folder of the script

from activity_models import activity_setting, resumed_setting  # noqa: E402
from change_request import (  # noqa: E402
    ARCHIVE_OUTCOME, REQUESTS_FOLDER, Proposal, RequestFile, applied_text, human_closed_text, proposal_outcome,
    proposal_summary,
)
from conversation import ConversationError  # noqa: E402
from delegation import (  # noqa: E402
    KNOWN_OUTCOMES, InvalidDelegation, load_case_types, load_delegation, load_projects, read_table, refusal_reason,
)
from job_queue import (  # noqa: E402
    DEFAULT_PERMISSION_MODE, PERMISSION_MODES, WrongUsage, absolute_path, check_shuttle_home, project_permission_mode,
    read_json_object, slug_text, unfinished_jobs, utc_stamp, write_job,
)
from repository_file import InvalidRequest, RequestChanged  # noqa: E402
from request_assignment import RequestAssignment  # noqa: E402
from theme_and_moment import known_open_packages, known_themes, open_packages_of_roadmaps, timing_refusal  # noqa: E402
from triage_conversation import TriageConversation, answer_conversation, output_schemas, timing_schemas  # noqa: E402
from work_request import (  # noqa: E402
    DISCARD_OUTCOME, WORK_REQUESTS_PATH, WorkRequest, named_request_id, object_link, reason_cell, request_addresses,
)

CONTRACT_PATH = PLUGIN_ROOT / "triage" / "triage-contract.md"
RESERVED_ACTIONS_HEADER = ["Id", "Azione o caso"]
TRIAGE_LANE = "triage"
TRIAGE_ACTIVITY = "triage"
TIMEOUT_SECONDS = 1800
MAX_CORRECTIONS = 2
# The messages that the conversation receives from the job of an answer; the contract of the triage states the first.
ANSWER_MESSAGES = {
    "approve": "Approvo la proposta.",
    "reject": "Rifiuto la proposta: proponi in chat una soluzione diversa.",
}
NO_ROADMAP_LINE = "  - nessuna\n"
DELEGATE_DECISION = "delegate"
# The first line of the message that executes a proposal under the delegation; the contract of the triage states it.
DELEGATED_MESSAGE = "Esegui la proposta entro la delega."
# The closings without the conversation: the review of the proposal, and the outcome that the request receives.
CLOSINGS = {
    "approve": ("approved", "L'umano ha approvato la proposta di archiviazione, e la change request è chiusa senza altre "
                            "modifiche e senza la conversazione di triage."),
    "leave": ("rejected", "L'umano ha deciso di non intervenire: la change request è chiusa senza eseguire la soluzione "
                          "della sezione `## Proposal`. Il comando non ha controllato se un'esecuzione interrotta prima "
                          "della chiusura ne ha già applicato una parte."),
}
REFUSED_PROPOSAL_REASON = "l'umano ha respinto la proposta"
# The lane launches the job with the lowest name: the human waits for an answer, and the triages start with the year.
ANSWER_JOB_PREFIX = "0-answer"
EXECUTION_JOB_PREFIX = "1-delegated"


class EndedTriage(NamedTuple):
    """An execution of the shuttle, in the order of its start."""
    start_time: float
    run_id: str


# <editor-fold desc="enqueue">
def triaged_request(job: dict, job_command: str) -> tuple[str, str] | None:
    """The root and the path of the request of a job of this command, `run` or `run-answer`; None for any other job."""
    command = job.get("command")
    if not isinstance(command, list) or len(command) < 3 or command[1] != job_command:
        return None
    return (job.get("cwd"), command[-1]) if Path(str(command[0])).name == Path(__file__).name else None


def busy_requests(shuttle_home: Path, job_command: str = "run") -> set[tuple[str, str]]:
    """The requests with a job of the command in the queue or running, as root and path."""
    return {found_key for job in unfinished_jobs(shuttle_home) if (found_key := triaged_request(job, job_command))}


def request_key(request_file: RequestFile) -> tuple[str, str]:
    return str(request_file.project_root), request_file.request_address


def triage_refusal(request_file: RequestFile, with_earlier_proposals: bool) -> str:
    """Why the state of the request does not admit a triage; empty when it does."""
    if isinstance(request_file, WorkRequest):
        return request_file.unassignable_reason(with_earlier_proposals)
    return "not a Request" if with_earlier_proposals else request_file.unavailable_reason()


def unavailable_reason(
    request_file: RequestFile, busy_keys: set[tuple[str, str]], with_earlier_proposals: bool = False
) -> str:
    """Why the request cannot receive a triage now; empty when it can."""
    if request_key(request_file) in busy_keys:
        return "its triage is already in the queue or running"
    return triage_refusal(request_file, with_earlier_proposals)


def request_at(project_root: Path, request_path: str) -> RequestFile:
    """The Request or the change request at a path from the root of the project."""
    request_id = named_request_id(request_path)
    return WorkRequest(project_root, request_id) if request_id else RequestFile(project_root, request_path)


def named_request(project_root: Path, request_path: str) -> RequestFile:
    """The request that the human names, also with the id of a Request or the name of a file alone."""
    if named_request_id(request_path):
        return request_at(project_root, request_path)
    return RequestFile(project_root, f"{REQUESTS_FOLDER}/{Path(request_path).name}")


def named_requests(
    project_root: Path, request_paths: list[str], busy_keys: set[tuple[str, str]], with_earlier_proposals: bool
) -> list[RequestFile]:
    """The requests that the human names, which must all be able to receive a triage."""
    request_files = {}
    for request_path in request_paths:
        request_file = named_request(project_root, request_path)
        reason = unavailable_reason(request_file, busy_keys, with_earlier_proposals)
        if reason:
            raise WrongUsage(f"{request_file.request_address}: {reason}")
        request_files[request_file.request_address] = request_file
    return list(request_files.values())


def ended_triages(shuttle_home: Path) -> dict[tuple[str, str], EndedTriage]:
    """The last triage that ended, for every request that had one."""
    last_triages: dict[tuple[str, str], EndedTriage] = {}
    for state_path in (shuttle_home / "runs").glob("*/run.json"):
        run_state = read_json_object(state_path)
        found_key = triaged_request(read_json_object(state_path.with_name("job.json")), "run")
        # a job that the shuttle rejected has no start
        start_text = run_state.get("started_at") or run_state.get("ended_at")
        if found_key is None or run_state.get("status") == "running" or not isinstance(start_text, str):
            continue
        ended_triage = EndedTriage(datetime.fromisoformat(start_text).timestamp(), state_path.parent.name)
        last_triages[found_key] = max(ended_triage, last_triages.get(found_key, ended_triage))
    return last_triages


def fruitless_reason(request_file: RequestFile, last_triages: dict[tuple[str, str], EndedTriage]) -> str:
    """Why a request that is still open is not examined again; empty when it never was, or when it changed since."""
    last_triage = last_triages.get(request_key(request_file))
    if last_triage is None or request_file.changed_since(last_triage.start_time):
        return ""
    return (f"its triage {last_triage.run_id} ended without {request_file.expected_result}, and the "
            f"{request_file.changing_part} has not changed since")


def change_request_paths(project_root: Path) -> list[str]:
    """The files of the change requests of a project; OSError when the project cannot be read."""
    try:
        file_names = sorted(name for name in os.listdir(project_root / REQUESTS_FOLDER) if name.endswith(".md"))
    except FileNotFoundError:
        os.listdir(project_root)  # a project without change requests is normal, and a missing project is not
        return []
    return [f"{REQUESTS_FOLDER}/{file_name}" for file_name in file_names]


def print_left_out(project_id: str, request_path: str, reason: str) -> None:
    print(f"  left out  {project_id}/{Path(request_path).name}: {reason}")


def work_request_addresses(project_id: str, project_root: Path) -> list[str]:
    """The Requests of the project; none, with the reason printed, when their file cannot be read."""
    try:
        return request_addresses(project_root)
    except InvalidRequest as error:
        print_left_out(project_id, WORK_REQUESTS_PATH, str(error))
        return []


def paths_to_examine(project_id: str, project_root: Path, with_work_requests: bool) -> list[str]:
    """The change requests of the project and, when they are wanted, its Requests."""
    return change_request_paths(project_root) + (
        work_request_addresses(project_id, project_root) if with_work_requests else [])


def every_open_request(
    project_id: str, project_root: Path, with_work_requests: bool, busy_keys: set[tuple[str, str]],
    last_triages: dict[tuple[str, str], EndedTriage]
) -> list[RequestFile]:
    """The requests of the project that can receive a triage; the open ones that are left out are printed."""
    request_files = []
    for request_path in paths_to_examine(project_id, project_root, with_work_requests):
        try:
            request_file = request_at(project_root, request_path)
            reason = unavailable_reason(request_file, busy_keys) or fruitless_reason(request_file, last_triages)
            is_open = request_file.status == "open"
        except InvalidRequest as error:
            reason, is_open = str(error), True
        if not reason:
            request_files.append(request_file)
        elif is_open:
            print_left_out(project_id, request_path, reason)
    return request_files


def every_earlier_proposal(
    project_id: str, project_root: Path, busy_keys: set[tuple[str, str]]
) -> list[RequestFile]:
    """The Requests whose proposal comes from before the Visions; the proposed ones that are left out are printed."""
    os.listdir(project_root)  # a project without Requests is normal, and a missing project is not
    request_files = []
    for request_address in work_request_addresses(project_id, project_root):
        try:
            work_request = request_at(project_root, request_address)
            if work_request.status != "proposed":
                continue
            reason = unavailable_reason(work_request, busy_keys, with_earlier_proposals=True)
        except InvalidRequest as error:
            reason = str(error)
        if reason:
            print_left_out(project_id, request_address, reason)
        else:
            request_files.append(work_request)
    return request_files


def every_project_request(
    projects: dict[str, str], find_requests: Callable[[str, Path], list[RequestFile]]
) -> list[tuple[str, RequestFile]]:
    """The requests of every project, each with the id of its project; a project that cannot be read is printed."""
    found_requests = []
    for project_id, project_root in projects.items():
        try:
            request_files = find_requests(project_id, Path(project_root).resolve())
        except OSError as error:
            print(f"  unreadable  {project_id}: {error}")
            continue
        found_requests += [(project_id, request_file) for request_file in request_files]
    return found_requests


def slug_of(project_id: str, request_file: RequestFile) -> str:
    return slug_text(f"{project_id}-{request_file.request_slug}")


def project_root_of(arguments: argparse.Namespace) -> Path:
    projects = load_projects(arguments.projects)
    if arguments.project_id not in projects:
        raise WrongUsage(f"not in the registry: {arguments.project_id}")
    return Path(projects[arguments.project_id]).resolve()


def check_choice(arguments: argparse.Namespace) -> None:
    """The arguments must choose the requests in one way alone."""
    if arguments.every_project == bool(arguments.project_id):
        raise WrongUsage("name a project with --project, or use --every-project")
    if arguments.every_project and arguments.requests:
        raise WrongUsage("--every-project takes neither a request nor --every-open")
    if arguments.earlier_proposals:
        if arguments.every_open or arguments.work_requests:
            raise WrongUsage("--earlier-proposals takes neither --every-open nor --work-requests")
        return
    if [bool(arguments.requests), arguments.every_open, arguments.every_project].count(True) != 1:
        raise WrongUsage("name the requests, or use --every-open" if arguments.project_id
                         else "--every-project takes neither a request nor --every-open")


def chosen_requests(arguments: argparse.Namespace) -> list[tuple[str, RequestFile]]:
    """The requests that the arguments choose, each with the id of its project: the blocking ones come first."""
    check_choice(arguments)
    busy_keys = busy_requests(arguments.shuttle_home)
    if arguments.earlier_proposals:
        busy_keys |= busy_requests(arguments.shuttle_home, "run-answer")
    # Whoever names a project asks for its triages again, also for the ones that ended without a result.
    last_triages = ended_triages(arguments.shuttle_home) if arguments.every_project else {}

    def find_requests(project_id: str, project_root: Path) -> list[RequestFile]:
        if arguments.earlier_proposals:
            return every_earlier_proposal(project_id, project_root, busy_keys)
        return every_open_request(project_id, project_root, arguments.work_requests, busy_keys, last_triages)

    if arguments.every_project:
        found_requests = every_project_request(load_projects(arguments.projects), find_requests)
    else:
        project_root = project_root_of(arguments)
        request_files = (
            named_requests(project_root, arguments.requests, busy_keys, arguments.earlier_proposals)
            if arguments.requests else find_requests(arguments.project_id, project_root))
        found_requests = [(arguments.project_id, request_file) for request_file in request_files]
    return sorted(found_requests, key=lambda found_request: not found_request[1].is_blocking)


def triage_job(project_id: str, request_file: RequestFile, arguments: argparse.Namespace) -> dict:
    return {
        "kind": "command",
        "lane": TRIAGE_LANE,
        "cwd": str(request_file.project_root),
        "timeout_seconds": TIMEOUT_SECONDS,
        "command": [
            str(Path(__file__).resolve()), "run", "--project", project_id, "--delegation", str(arguments.delegation),
            "--projects", str(arguments.projects), "--shared", str(arguments.shared),
            *(["--user-file", str(arguments.user_file)] if arguments.user_file else []),
            *(["--project-settings", arguments.project_settings] if arguments.project_settings else []),
            *(["--earlier-proposals"] if arguments.earlier_proposals else []),
            request_file.request_address,
        ],
        "label": f"triage · {project_id}/{request_file.request_slug}",
    }


def enqueue_triages(arguments: argparse.Namespace) -> int:
    check_shuttle_home(arguments.shuttle_home)
    load_delegation(arguments.delegation, set(load_projects(arguments.projects)))
    found_requests = chosen_requests(arguments)
    time_stamp = utc_stamp()
    for job_number, (project_id, request_file) in enumerate(found_requests, 1):
        request_name = Path(request_file.request_address).name
        print(f"  {'blocking' if request_file.is_blocking else request_file.status:8}  {project_id}/{request_name}")
        if not arguments.dry_run:
            job_name = f"{time_stamp}-{job_number:03d}-triage-{slug_of(project_id, request_file)}"
            write_job(arguments.shuttle_home / "queue", job_name, triage_job(project_id, request_file, arguments))
    print(f"triage enqueue: {len(found_requests)} jobs{' (dry run)' if arguments.dry_run else ''}")
    return 0
# </editor-fold>


# <editor-fold desc="run">
def quoted_names(names: list[str]) -> str:
    return ", ".join(f"`{name}`" for name in names) or "nessuno"


def timing_lines(projects: dict[str, str]) -> str:
    """The themes and the open work packages that the contract refers to."""
    package_lines = "".join(f"  - `{roadmap_path}`: {quoted_names(package_names)}\n"
                            for roadmap_path, package_names in open_packages_of_roadmaps(projects).items())
    return (f"- temi ammessi: {quoted_names(known_themes(projects))}\n"
            f"- roadmap del registro, con i work package aperti di ciascuna:\n{package_lines or NO_ROADMAP_LINE}")


def first_message(
    contract_text: str, case_types_section: str, request_file: RequestFile, projects: dict[str, str],
    arguments: argparse.Namespace
) -> str:
    project_lines = "".join(f"  - `{project_id}`: `{project_root}`\n" for project_id, project_root in projects.items()
                            if project_id != arguments.project_id)
    return (
        f"{contract_text.strip()}\n\n---\n\n{case_types_section}\n\n---\n\n# La change request\n\n"
        f"- progetto: `{arguments.project_id}`, nella cartella corrente\n"
        f"- file: `{request_file.relative_path}`\n"
        f"- cartella `architecture/` degli oggetti comuni a più progetti: `{arguments.shared}`\n"
        f"- regole e formati degli oggetti di `architecture/`: `{PLUGIN_ROOT}/skills/write-object/SKILL.md`, e un file "
        f"per ogni tipo in `{PLUGIN_ROOT}/formats/`\n"
        f"- altri progetti del registro, di cui puoi leggere i file:\n{project_lines}"
        f"{timing_lines(projects)}"
        f"- permessi della prima fase: passano i comandi che leggono i file, e i comandi di git che leggono la storia "
        f"del progetto corrente. Vengono negati i comandi di git su un altro progetto, come `git -C`, i cicli della "
        f"shell e ogni redirezione verso un file\n\n"
        f"<change-request>\n{request_file.original_text.strip()}\n</change-request>\n"
    )


def allowing_row(proposal: Proposal, request_file: RequestFile, arguments: argparse.Namespace) -> str:
    """The row of the delegation that lets the triage apply the proposal; empty, with the reason printed, otherwise."""
    try:
        delegation = load_delegation(arguments.delegation, set(load_projects(arguments.projects)))
    except InvalidDelegation as error:
        print(f"not delegated: {error}")
        return ""
    row = delegation.prevailing_row(arguments.project_id)
    reason = refusal_reason(row, proposal.outcome, proposal.reserved_actions, request_file.is_blocking)
    if reason:
        print(f"not delegated: {reason}")
    return "" if reason else str(row)


def confirm_timing(
    conversation: TriageConversation, proposal: Proposal, projects: dict[str, str]
) -> Proposal:
    """The proposal with a theme and a moment that the files confirm, also when they changed during the examination."""
    for remaining_corrections in range(MAX_CORRECTIONS, -1, -1):
        refusal_text = timing_refusal(proposal.timing, projects)
        if not refusal_text:
            return proposal
        print(f"theme or moment refused, {remaining_corrections} corrections left: {refusal_text}")
        if remaining_corrections:
            proposal = conversation.correct_timing(proposal, refusal_text)
    raise ConversationError(f"the conversation gave no valid theme and moment: {refusal_text}")


def settle_request(
    request_file: RequestFile, conversation: TriageConversation, proposal: Proposal, delegation_row: str,
    delegation_name: str
) -> str:
    """Writes the proposal in the file, or closes the request when the delegation allows to archive it; returns the
    outcome."""
    session_id = conversation.session_id
    commit_message = f"{request_file.commit_subject}, triage"
    failure_reason = ""
    if delegation_row and not proposal.needs_conversation:
        new_text = applied_text(request_file.original_text, proposal, session_id, delegation_row, delegation_name)
        failure_reason = request_file.commit_text(new_text, f"{commit_message} applied")
        if not failure_reason:
            return "applied"
    for remaining_corrections in range(MAX_CORRECTIONS, -1, -1):
        request_file.refresh()
        new_text = request_file.proposed_text(proposal, session_id, failure_reason)
        refusal_text = request_file.commit_text(new_text, f"{commit_message} proposed")
        if not refusal_text:
            return "proposed"
        print(f"commit refused, {remaining_corrections} corrections left:\n{refusal_text}")
        if remaining_corrections:
            proposal = conversation.correct_texts(proposal, refusal_text)
    return "refused"


def push_result(request_file: RequestFile) -> str:
    """Pushes the commits of the branch, and says what happened: a project without a remote, or that git cannot reach, is
    no fault."""
    refusal_text = request_file.push_commit()
    return f"not pushed: {refusal_text}" if refusal_text else "pushed"


def answer_job(request_file: RequestFile, job_label: str, *answer_options: str) -> dict:
    return {
        "kind": "command",
        "lane": TRIAGE_LANE,
        "cwd": str(request_file.project_root),
        "timeout_seconds": TIMEOUT_SECONDS,
        "command": [str(Path(__file__).resolve()), "run-answer", *answer_options, request_file.request_address],
        "label": job_label,
    }


def enqueue_execution(
    request_file: RequestFile, delegation_row: str, shuttle_home: Path, arguments: argparse.Namespace
) -> bool:
    """Writes the job that executes the proposal under the delegation; False when the human has already answered."""
    if request_key(request_file) in busy_requests(shuttle_home, "run-answer"):
        print("not delegated: the human has already answered the proposal")
        return False
    permission_mode = project_permission_mode(request_file.project_root, arguments.project_settings)
    job_name = f"{EXECUTION_JOB_PREFIX}-{utc_stamp()}-{slug_of(arguments.project_id, request_file)}"
    write_job(shuttle_home / "queue", job_name, answer_job(
        request_file, f"esecuzione delegata · {arguments.project_id}/{request_file.request_slug}",
        "--decision", DELEGATE_DECISION, "--delegation-row", delegation_row, "--permission-mode", permission_mode))
    print(f"execution enqueued as {job_name}, permission mode {permission_mode}")
    return True


def open_conversation(
    request_file: RequestFile, contract_text: str, case_types: Sequence[str], projects: dict[str, str],
    arguments: argparse.Namespace
) -> TriageConversation:
    """The conversation, not started yet, with the values that the contract admits."""
    reserved_actions = [action_id for action_id, _ in read_table(contract_text.splitlines(), RESERVED_ACTIONS_HEADER)]
    readable_roots = [*(Path(root).resolve() for root in projects.values()), PLUGIN_ROOT]
    return TriageConversation(
        request_file.project_root, arguments.shared, readable_roots,
        arguments.delegation, f"triage · {request_file.request_slug}",
        output_schemas(case_types, KNOWN_OUTCOMES, reserved_actions),
        timing_schemas(known_themes(projects), known_open_packages(projects)),
        activity_setting(TRIAGE_ACTIVITY, arguments.user_file))


def write_spent_tokens(run_folder: str, spent_tokens: int) -> None:
    if spent_tokens:  # without the file the number is unknown, and not zero
        Path(run_folder, "tokens.txt").write_text(f"{spent_tokens}\n", encoding="utf-8")


def run_assignment(work_request: WorkRequest, run_folder: str, arguments: argparse.Namespace) -> str:
    """Assigns the Request to a Vision, and returns the last line of the output."""
    assignment = RequestAssignment(work_request, activity_setting(TRIAGE_ACTIVITY, arguments.user_file))
    try:
        if not assignment.assign():
            return f"refused  {arguments.request}"
        return f"assigned  {arguments.request}  {push_result(work_request)}"
    finally:
        write_spent_tokens(run_folder, assignment.spent_tokens)


def run_examination(request_file: RequestFile, run_folder: str, arguments: argparse.Namespace) -> str:
    """Examines the change request and writes its proposal, or closes it, and returns the last line of the output."""
    case_types, case_types_section = load_case_types(arguments.delegation)
    contract_text = CONTRACT_PATH.read_text(encoding="utf-8")
    projects = load_projects(arguments.projects)
    conversation = open_conversation(request_file, contract_text, case_types, projects, arguments)
    print(f"conversation {conversation.session_id}  {conversation.setting.model} {conversation.setting.effort}")
    try:
        conversation.examine(first_message(contract_text, case_types_section, request_file, projects, arguments))
        proposal = confirm_timing(conversation, conversation.propose(), projects)
        print(json.dumps(asdict(proposal), indent=1, ensure_ascii=False, default=str))
        delegation_row = allowing_row(proposal, request_file, arguments)
        outcome = settle_request(request_file, conversation, proposal, delegation_row, arguments.delegation.name)
        push_outcome = "" if outcome == "refused" else f"  {push_result(request_file)}"
        if outcome == "proposed" and delegation_row and proposal.needs_conversation:
            shuttle_home = Path(run_folder).resolve().parent.parent  # the folder of a job is <home>/runs/<id>
            if enqueue_execution(request_file, delegation_row, shuttle_home, arguments):
                outcome = "delegated"
        return f"{outcome}  {arguments.request}{push_outcome}"
    finally:
        write_spent_tokens(run_folder, conversation.spent_tokens)


def run_triage(arguments: argparse.Namespace) -> int:
    run_folder = os.environ.get("LOOM_SHUTTLE_RUN_DIR")
    if not run_folder:
        raise WrongUsage("run is a job of the shuttle: write it with enqueue")
    request_file = request_at(Path.cwd(), arguments.request)
    reason = triage_refusal(request_file, arguments.earlier_proposals)
    if reason:
        print(f"skipped  {arguments.request}: {reason}")
        return 0
    run_request = run_assignment if isinstance(request_file, WorkRequest) else run_examination
    try:
        print(run_request(request_file, run_folder, arguments))
    except RequestChanged:
        print(f"discarded  {arguments.request}")
    return 0
# </editor-fold>


# <editor-fold desc="the answer of the human">
def enqueue_answer(arguments: argparse.Namespace) -> int:
    check_shuttle_home(arguments.shuttle_home)
    request_file = named_request(project_root_of(arguments), arguments.request)
    if request_key(request_file) in busy_requests(arguments.shuttle_home, "run-answer"):
        raise WrongUsage(f"{request_file.request_address}: an answer is already in the queue or running")
    reason = request_file.unavailable_reason("proposed") or ("" if request_file.triage_session
                                                              else "no conversation of the triage")
    if reason:
        raise WrongUsage(f"{request_file.request_address}: {reason}")
    job_name = f"{ANSWER_JOB_PREFIX}-{utc_stamp()}-{slug_of(arguments.project_id, request_file)}"
    write_job(arguments.shuttle_home / "queue", job_name, answer_job(
        request_file, f"risposta al triage · {arguments.project_id}/{request_file.request_slug}",
        "--decision", arguments.decision, "--permission-mode", arguments.permission_mode))
    print(f"triage answer: {arguments.decision} enqueued as {job_name}")
    return 0


def answer_message(arguments: argparse.Namespace) -> str:
    """The message that the conversation receives with the decision."""
    is_delegated = arguments.decision == DELEGATE_DECISION
    if is_delegated != bool(arguments.delegation_row):
        raise WrongUsage(f"--delegation-row goes with --decision {DELEGATE_DECISION}")
    if is_delegated:
        return f"{DELEGATED_MESSAGE}\n\nRiga della delega: `{arguments.delegation_row}`"
    return ANSWER_MESSAGES[arguments.decision]


def check_delegated_closing(closed_fields: dict[str, str]) -> None:
    """The human checks by sample what the delegation closed, and a closing that names the human would escape them."""
    decided_by, review = closed_fields.get("decided-by"), closed_fields.get("triage-review", "")
    if decided_by != "delegate" or review:
        raise ConversationError("the conversation closed the request under the delegation with "
                                f"decided-by «{decided_by}» and triage-review «{review}»")


def run_answer(arguments: argparse.Namespace) -> int:
    run_folder = os.environ.get("LOOM_SHUTTLE_RUN_DIR")
    if not run_folder:
        raise WrongUsage("run-answer is a job of the shuttle: write it with answer")
    message_text = answer_message(arguments)
    request_file = request_at(Path.cwd(), arguments.request)
    if arguments.decision == DELEGATE_DECISION and isinstance(request_file, WorkRequest):
        raise WrongUsage("a Request is never executed under the delegation")
    reason = request_file.unavailable_reason("proposed")
    session_id = request_file.triage_session if not reason else ""
    if not session_id:
        print(f"skipped  {arguments.request}: {reason or 'no conversation of the triage'}")
        return 0
    setting = resumed_setting(session_id, TRIAGE_ACTIVITY)
    print(f"conversation {session_id}  {setting.model} {setting.effort}")
    turn = answer_conversation(request_file.project_root, session_id, message_text, arguments.permission_mode, setting)
    Path(run_folder, "tokens.txt").write_text(f"{turn.spent_tokens}\n", encoding="utf-8")
    print(str(turn.checked_result().get("result") or "").strip())
    answered_file = request_at(Path.cwd(), arguments.request)
    print(f"{'closed' if answered_file.is_concluded else 'waiting'}  {arguments.request}  {push_result(request_file)}")
    if answered_file.is_concluded and arguments.decision == DELEGATE_DECISION:
        check_delegated_closing(answered_file.fields)
    return 0


def closing_result(request_file: RequestFile, refusal_text: str) -> int:
    """Pushes the commit of a closing, unless a hook refused it; returns the exit code."""
    if refusal_text:
        print(f"commit refused:\n{refusal_text}\nrefused  {request_file.request_address}")
        return 1
    print(f"closed  {request_file.request_address}  {push_result(request_file)}")
    return 0


def conclude_work_request(work_request: WorkRequest, status: str, outcome_text: str) -> int:
    """Writes the answer of the human in the row of the Request, and removes its proposal."""
    work_request.refresh()
    refusal_text = work_request.commit_text(work_request.concluded_text(status, outcome_text),
                                            f"{work_request.commit_subject}, {status}")
    return closing_result(work_request, refusal_text)


def leave_work_request(work_request: WorkRequest, decision: str) -> int:
    reason = work_request.unavailable_reason("proposed")
    if not reason and decision != "leave":
        reason = "without its conversation the proposal on a Request can only be refused, with leave"
    if not reason and work_request.proposed_outcome == DISCARD_OUTCOME:
        reason = "the proposal is already to discard it: the human confirms that, or writes what they want"
    if reason:
        raise WrongUsage(f"{work_request.request_address}: {reason}")
    return conclude_work_request(work_request, "discarded", REFUSED_PROPOSAL_REASON)


def read_reason(reason_path: str) -> str:
    return sys.stdin.read() if reason_path == "-" else Path(reason_path).read_text(encoding="utf-8")


def record_answer(arguments: argparse.Namespace) -> int:
    """What the conversation runs, after the human confirmed an outcome and its objects are written."""
    work_request = request_at(Path.cwd(), arguments.request)
    if not isinstance(work_request, WorkRequest):
        raise WrongUsage(f"not a Request: {arguments.request}")
    is_taken = arguments.status == "taken"
    if bool(arguments.link) != is_taken or bool(arguments.reason_file) == is_taken:
        raise WrongUsage("taken goes with --link alone, and discarded with --reason-file alone")
    reason = work_request.unavailable_reason("proposed")
    if reason:
        raise WrongUsage(f"{work_request.request_address}: {reason}")
    outcome_text = (object_link(work_request.project_root, arguments.link) if is_taken
                    else reason_cell(read_reason(arguments.reason_file)))
    if not outcome_text:
        raise WrongUsage("the reason is empty")
    return conclude_work_request(work_request, arguments.status, outcome_text)


def close_request(arguments: argparse.Namespace) -> int:
    request_file = named_request(project_root_of(arguments), arguments.request)
    if isinstance(request_file, WorkRequest):
        return leave_work_request(request_file, arguments.decision)
    reason = request_file.unavailable_reason("proposed")
    if not reason and arguments.decision == "approve" and proposal_outcome(request_file.original_text) != ARCHIVE_OUTCOME:
        reason = "without its conversation only a proposal of archiving is approved"
    if reason:
        raise WrongUsage(f"{request_file.relative_path}: {reason}")
    review, outcome_text = CLOSINGS[arguments.decision]
    if arguments.decision == "approve":
        summary_text = proposal_summary(request_file.original_text)
        outcome_text = "\n\n".join(filter(None, [outcome_text, summary_text]))
    refusal_text = request_file.commit_text(human_closed_text(request_file.original_text, review, outcome_text),
                                            request_file.commit_subject)
    return closing_result(request_file, refusal_text)
# </editor-fold>


def parse_arguments() -> argparse.Namespace:
    registry_arguments = argparse.ArgumentParser(add_help=False)
    registry_arguments.add_argument("--projects", type=absolute_path, required=True, metavar="REGISTRY")
    project_arguments = argparse.ArgumentParser(add_help=False)
    project_arguments.add_argument("--project", required=True, dest="project_id", metavar="ID")
    triage_arguments = argparse.ArgumentParser(add_help=False, parents=[registry_arguments])
    triage_arguments.add_argument("--delegation", type=absolute_path, required=True, metavar="FILE")
    triage_arguments.add_argument("--shared", type=absolute_path, required=True, metavar="FOLDER")
    triage_arguments.add_argument("--user-file", type=absolute_path, metavar="FILE",
                                  help="the model and the effort that the user chose for the activities")
    triage_arguments.add_argument("--earlier-proposals", action="store_true",
                                  help="the Requests with a proposal from before the Visions, except the discards")
    triage_arguments.add_argument("--project-settings", metavar="PATH",
                                  help="the JSON file with the key permissionMode, from the root of a project")
    queue_arguments = argparse.ArgumentParser(add_help=False)
    queue_arguments.add_argument("--shuttle-home", type=absolute_path, default=os.environ.get("LOOM_SHUTTLE_HOME"))
    answer_arguments = argparse.ArgumentParser(add_help=False)
    answer_arguments.add_argument("--permission-mode", default=DEFAULT_PERMISSION_MODE, choices=PERMISSION_MODES)
    request_help = "the change request, as a path or as the name of its file, or the Request, as its address or its id"
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    enqueue_parser = commands.add_parser("enqueue", parents=[triage_arguments, queue_arguments])
    enqueue_parser.add_argument("requests", nargs="*", metavar="request", help=request_help)
    enqueue_parser.add_argument("--project", dest="project_id", metavar="ID")
    enqueue_parser.add_argument("--every-open", action="store_true", help="every request that can receive a triage")
    enqueue_parser.add_argument("--every-project", action="store_true",
                                help="every request of every project, except those whose triage gave no proposal")
    enqueue_parser.add_argument("--work-requests", action="store_true",
                                help="with --every-open and --every-project, the Requests too")
    enqueue_parser.add_argument("--dry-run", action="store_true")
    run_parser = commands.add_parser("run", parents=[project_arguments, triage_arguments])
    run_parser.add_argument("request", help="the path of the change request, from the working directory")
    answer_parser = commands.add_parser(
        "answer", parents=[project_arguments, registry_arguments, queue_arguments, answer_arguments])
    answer_parser.add_argument("--decision", required=True, choices=list(ANSWER_MESSAGES))
    answer_parser.add_argument("request", help=request_help)
    run_answer_parser = commands.add_parser("run-answer", parents=[answer_arguments])
    run_answer_parser.add_argument("--decision", required=True, choices=[*ANSWER_MESSAGES, DELEGATE_DECISION])
    run_answer_parser.add_argument("--delegation-row", default="", metavar="ROW")
    run_answer_parser.add_argument("request", help="the path of the change request, from the working directory")
    close_parser = commands.add_parser("close", parents=[project_arguments, registry_arguments])
    close_parser.add_argument("--decision", required=True, choices=list(CLOSINGS))
    close_parser.add_argument("request", help=request_help)
    record_parser = commands.add_parser("record")
    record_parser.add_argument("--status", required=True, choices=["taken", "discarded"])
    record_parser.add_argument("--link", default="", metavar="PATH", help="the main object, as a path from architecture/")
    record_parser.add_argument("--reason-file", default="", metavar="FILE",
                               help="the file with the reason; - is the standard input")
    record_parser.add_argument("request", help="the address of the Request, from the working directory")
    return parser.parse_args()


COMMANDS = {
    "enqueue": enqueue_triages, "run": run_triage, "answer": enqueue_answer, "run-answer": run_answer,
    "close": close_request, "record": record_answer,
}
# A command that writes the queue writes nothing when it fails: an error of whoever runs it, and not a fault.
NOTHING_DONE_ON_FAILURE = {"enqueue", "answer"}


def main() -> int:
    arguments = parse_arguments()
    sys.stdout.reconfigure(line_buffering=True)  # the human reads the log of a job that is still running
    # As an exception, the signal of the shuttle still lets commit_text put the original text back.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    try:
        return COMMANDS[arguments.command](arguments)
    except WrongUsage as error:
        print(f"triage {arguments.command}: {error}", file=sys.stderr)
        return 2
    except (ConversationError, InvalidDelegation, InvalidRequest, RequestChanged, OSError) as error:
        print(f"triage {arguments.command}: {error}", file=sys.stderr)
        return 2 if arguments.command in NOTHING_DONE_ON_FAILURE else 1


if __name__ == "__main__":
    sys.exit(main())
