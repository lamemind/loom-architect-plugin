#!/usr/bin/env -S python3 -IB
"""The triage of the change requests: one conversation for each request, which writes a proposal in its file.

Usage:
  triage.py enqueue --project <id> --delegation <file> --projects <registry.json> --shared <folder>
                    [--owner-file <path> --push-owner <owner>...] [--shuttle-home <folder>] [--dry-run]
                    (<request>... | --every-open)
  triage.py run --project <id> --delegation <file> --projects <registry.json> --shared <folder>
                [--owner-file <path> --push-owner <owner>...] <request>

<request> is the file of a change request, as a path from the root of the project; `enqueue` accepts its name alone.
--delegation is the file of the human with the case types and the thresholds, in the format that check-delegation.py
describes. --projects is the registry, a JSON file with the key `projects`, id -> root: every triage can read the files
of all of them. --shared is the folder `architecture/` with the objects common to several projects. --push-owner, which
can be repeated, is an owner whose projects accept a push, and --owner-file is the JSON file of the project, as a path
from its root, whose key `owner` names the owner: the triage pushes its commit only when the two agree, so without the
arguments, the file or the key every commit stays local.

`enqueue` writes one job for each request in the lane `triage` of the queue of the shuttle: --shuttle-home, or
$LOOM_SHUTTLE_HOME. The blocking requests come first. A request can receive a triage when it is open, has none, is
neither in the queue nor running, and has no change that nobody has committed. With named requests nothing is written
when one of them cannot receive it. --every-open takes every request of the project that can, and prints the open ones
that it leaves out. --dry-run prints the list and writes nothing.

`run` is the job. It works in the project that holds the request, the working directory, and only as a job of the
shuttle, so that every triage shows among the executions:

1. a request that is no longer open, or already has a triage, ends the job: `skipped`
2. a conversation that can only read (triage_conversation.py) receives the contract of the triage, the section of the
   case types and the request, and returns its proposal. Its id is chosen here, for the human who resumes it
3. when somebody closed or changed the request in the meantime the proposal is dropped: `discarded`
4. when the delegation allows the solution the request is closed, with the row that allows it: `applied`. The only
   outcome that the delegation can allow is `archive`, which needs no other change
5. otherwise the proposal waits for the human: `proposed`. The same happens, with the reason in the proposal, when the
   commit of the point 4 is refused, and when the file of the delegation has a wrong row
6. a hook that refuses the commit of a proposal sends its message back to the conversation, which writes the texts
   again up to MAX_CORRECTIONS times; after that the job ends with `refused`, and the file is the original one
7. after `applied` and `proposed` the commit is pushed, if the owner of the project accepts it, and the conversation
   writes its final message, with the evidence that the file leaves out

Every commit holds the file of the request alone. A push that git refuses is not repeated, and is no fault. The last
line of the output names the outcome and what happened to the push, and the tokens go to
$LOOM_SHUTTLE_RUN_DIR/tokens.txt.

Exit codes of `run`: 0 the job worked, whatever the outcome · 1 a fault: the conversation, git, or a file that cannot
be read; when only the final message is missing, the error says that the proposal is in the file · 2 wrong usage · 143
stopped by SIGTERM. Exit codes of `enqueue`: 0 jobs written or listed · 2 nothing written.
"""

import argparse
import json
import os
import re
import signal
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PLUGIN_ROOT / "scripts"))  # -I leaves out the folder of the script

from change_request import (  # noqa: E402
    REQUESTS_FOLDER, InvalidRequest, Proposal, RequestChanged, RequestFile, applied_text, proposed_text, read_fields,
)
from delegation import (  # noqa: E402
    KNOWN_OUTCOMES, InvalidDelegation, load_case_types, load_delegation, load_projects, read_table, refusal_reason,
)
from triage_conversation import ConversationError, TriageConversation, output_schema  # noqa: E402

CONTRACT_PATH = PLUGIN_ROOT / "triage" / "contract.md"
RESERVED_ACTIONS_HEADER = ["Id", "Azione o caso"]
TRIAGE_LANE = "triage"
TIMEOUT_SECONDS = 1800
MAX_CORRECTIONS = 2
WRITTEN_STATES = {  # the outcomes that leave a proposal in the file, as the conversation reads them
    "proposed": "aperta, in attesa della risposta dell'umano",
    "applied": "chiusa entro la delega dell'umano",
}


class WrongUsage(Exception):
    """The command cannot start with these arguments."""


# <editor-fold desc="enqueue">
def triaged_request(job: dict) -> tuple[str, str] | None:
    """The root and the path of the request that a job of the queue examines; None for any other job."""
    command = job.get("command")
    if not isinstance(command, list) or len(command) < 3 or command[1] != "run":
        return None
    return (job.get("cwd"), command[-1]) if Path(str(command[0])).name == Path(__file__).name else None


def read_json_object(json_path: Path) -> dict:
    """The object of a file, or an empty one: the shuttle moves the files while this command reads them."""
    try:
        content = json.loads(json_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return content if isinstance(content, dict) else {}


def busy_requests(shuttle_home: Path) -> set[tuple[str, str]]:
    """The requests whose triage is in the queue or running, as root and path."""
    # The shuttle moves a job from the queue to the runs: read in this order, no job can be missed.
    waiting_jobs = [read_json_object(job_path) for job_path in (shuttle_home / "queue").glob("*.json")]
    running_jobs = [
        read_json_object(state_path.with_name("job.json")) for state_path in (shuttle_home / "runs").glob("*/run.json")
        if read_json_object(state_path).get("status") == "running"
    ]
    return {request_key for job in waiting_jobs + running_jobs if (request_key := triaged_request(job))}


def is_blocking(request_file: RequestFile) -> bool:
    return read_fields(request_file.original_text).get("blocking", "no") not in ("no", "")


def unavailable_reason(request_file: RequestFile, busy_keys: set[tuple[str, str]]) -> str:
    """Why the request cannot receive a triage now; empty when it can."""
    if (str(request_file.project_root), request_file.relative_path) in busy_keys:
        return "its triage is already in the queue or running"
    return request_file.unavailable_reason()


def named_requests(
    project_root: Path, request_paths: list[str], busy_keys: set[tuple[str, str]]
) -> list[RequestFile]:
    """The requests that the human names, which must all be able to receive a triage."""
    request_files = []
    for file_name in dict.fromkeys(Path(request_path).name for request_path in request_paths):
        request_file = RequestFile(project_root, f"{REQUESTS_FOLDER}/{file_name}")
        reason = unavailable_reason(request_file, busy_keys)
        if reason:
            raise WrongUsage(f"{request_file.relative_path}: {reason}")
        request_files.append(request_file)
    return request_files


def every_open_request(project_root: Path, busy_keys: set[tuple[str, str]]) -> list[RequestFile]:
    """The requests of the project that can receive a triage; the open ones that cannot are printed."""
    request_files = []
    for file_path in sorted((project_root / REQUESTS_FOLDER).glob("*.md")):
        try:
            request_file = RequestFile(project_root, f"{REQUESTS_FOLDER}/{file_path.name}")
            reason = unavailable_reason(request_file, busy_keys)
            is_settled = read_fields(request_file.original_text).get("status") == "closed"
        except InvalidRequest as error:
            reason, is_settled = str(error), False
        if not reason:
            request_files.append(request_file)
        elif not is_settled:
            print(f"  left out  {file_path.name}: {reason}")
    return request_files


def write_job(queue_folder: Path, job_name: str, job: dict) -> None:
    temporary_path = queue_folder / f".{job_name}.json.tmp"
    temporary_path.write_text(json.dumps(job, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary_path.rename(queue_folder / f"{job_name}.json")


def enqueue_triages(arguments: argparse.Namespace) -> int:
    if arguments.shuttle_home is None or not (arguments.shuttle_home / "queue").is_dir():
        raise WrongUsage("--shuttle-home, or $LOOM_SHUTTLE_HOME, must name the folder of the shuttle with its queue")
    projects, project_id = load_projects(arguments.projects), arguments.project_id
    if project_id not in projects:
        raise WrongUsage(f"not in the registry: {project_id}")
    load_delegation(arguments.delegation, set(projects))
    project_root, busy_keys = Path(projects[project_id]).resolve(), busy_requests(arguments.shuttle_home)
    if bool(arguments.requests) == arguments.every_open:
        raise WrongUsage("name the requests, or use --every-open")
    chosen_requests = (every_open_request(project_root, busy_keys) if arguments.every_open
                       else named_requests(project_root, arguments.requests, busy_keys))
    chosen_requests.sort(key=lambda request_file: not is_blocking(request_file))
    push_options = [f"--push-owner={owner_name}" for owner_name in arguments.push_owners]
    if arguments.owner_file:
        push_options.append(f"--owner-file={arguments.owner_file}")
    time_stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    for job_number, request_file in enumerate(chosen_requests, 1):
        print(f"  {'blocking' if is_blocking(request_file) else 'open':8}  {project_id}/{request_file.file_path.name}")
        if arguments.dry_run:
            continue
        job_slug = re.sub(r"[^a-z0-9]+", "-", f"{project_id}-{request_file.request_slug}".lower()).strip("-")
        write_job(arguments.shuttle_home / "queue", f"{time_stamp}-{job_number:03d}-triage-{job_slug}", {
            "kind": "command",
            "lane": TRIAGE_LANE,
            "cwd": str(request_file.project_root),
            "timeout_seconds": TIMEOUT_SECONDS,
            "command": [
                str(Path(__file__).resolve()), "run", "--project", project_id, "--delegation", str(arguments.delegation),
                "--projects", str(arguments.projects), "--shared", str(arguments.shared), *push_options,
                request_file.relative_path,
            ],
            "label": f"triage · {project_id}/{request_file.request_slug}",
        })
    print(f"triage enqueue: {len(chosen_requests)} jobs{' (dry run)' if arguments.dry_run else ''}")
    return 0
# </editor-fold>


# <editor-fold desc="run">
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
        f"- altri progetti del registro, di cui puoi leggere i file:\n{project_lines}"
        f"- permessi della prima fase: passano i comandi che leggono i file, e i comandi di git che leggono la storia "
        f"del progetto corrente. Vengono negati i comandi di git su un altro progetto, come `git -C`, i cicli della "
        f"shell e ogni redirezione verso un file\n\n"
        f"<change-request>\n{request_file.original_text.strip()}\n</change-request>\n"
    )


def allowing_row(proposal: Proposal, arguments: argparse.Namespace) -> str:
    """The row of the delegation that lets the triage apply the proposal; empty, with the reason printed, otherwise."""
    try:
        delegation = load_delegation(arguments.delegation, set(load_projects(arguments.projects)))
    except InvalidDelegation as error:
        print(f"not delegated: {error}")
        return ""
    row = delegation.prevailing_row(proposal.case_type, arguments.project_id)
    reason = refusal_reason(row, proposal.outcome, proposal.confidence, proposal.reserved_actions)
    if reason:
        print(f"not delegated: {reason}")
    return "" if reason else str(row)


def settle_request(
    request_file: RequestFile, conversation: TriageConversation, proposal: Proposal, arguments: argparse.Namespace
) -> str:
    """Writes the proposal in the file, or closes the request when the delegation allows it; returns the outcome."""
    original_text, session_id = request_file.original_text, conversation.session_id
    commit_message = f"change request: {request_file.request_slug}, triage"
    failure_reason = ""
    delegation_row = allowing_row(proposal, arguments)
    if delegation_row:
        new_text = applied_text(original_text, proposal, session_id, delegation_row, arguments.delegation.name)
        failure_reason = request_file.commit_text(new_text, f"{commit_message} applied")
        if not failure_reason:
            return "applied"
    for remaining_corrections in range(MAX_CORRECTIONS, -1, -1):
        new_text = proposed_text(original_text, proposal, session_id, failure_reason)
        refusal_text = request_file.commit_text(new_text, f"{commit_message} proposed")
        if not refusal_text:
            return "proposed"
        print(f"commit refused, {remaining_corrections} corrections left:\n{refusal_text}")
        if remaining_corrections:
            proposal = conversation.correct_texts(proposal, refusal_text)
    return "refused"


def write_final_message(conversation: TriageConversation, outcome: str, final_line: str) -> None:
    try:
        conversation.write_final_message(WRITTEN_STATES[outcome])
    except ConversationError as error:
        raise ConversationError(f"the proposal is in the file, but the chat has no final message: {error}\n"
                                f"{final_line}") from None


def push_result(request_file: RequestFile, arguments: argparse.Namespace) -> str:
    """Pushes the commit when the owner of the project accepts it, and says what happened."""
    if not (arguments.owner_file and arguments.push_owners):
        return "not pushed: no owner accepts a push"
    project_owner = read_json_object(request_file.project_root / arguments.owner_file).get("owner")
    if project_owner not in arguments.push_owners:
        return f"not pushed: the owner of the project is {project_owner or 'unknown'}"
    refusal_text = request_file.push_commit()
    return f"not pushed: {refusal_text}" if refusal_text else "pushed"


def run_triage(arguments: argparse.Namespace) -> int:
    run_folder = os.environ.get("LOOM_SHUTTLE_RUN_DIR")
    if not run_folder:
        raise WrongUsage("run is a job of the shuttle: write it with enqueue")
    case_types, case_types_section = load_case_types(arguments.delegation)
    contract_text = CONTRACT_PATH.read_text(encoding="utf-8")
    reserved_actions = [action_id for action_id, _ in read_table(contract_text.splitlines(), RESERVED_ACTIONS_HEADER)]
    request_file = RequestFile(Path.cwd(), arguments.request)
    reason = request_file.unavailable_reason()
    if reason:
        print(f"skipped  {arguments.request}: {reason}")
        return 0
    projects = load_projects(arguments.projects)
    conversation = TriageConversation(
        request_file.project_root, arguments.shared, [Path(root).resolve() for root in projects.values()],
        arguments.delegation, f"triage · {request_file.request_slug}",
        output_schema(case_types, KNOWN_OUTCOMES, reserved_actions))
    print(f"conversation {conversation.session_id}")
    try:
        proposal = conversation.propose(
            first_message(contract_text, case_types_section, request_file, projects, arguments))
        print(json.dumps(asdict(proposal), indent=1, ensure_ascii=False, default=str))
        outcome = settle_request(request_file, conversation, proposal, arguments)
        if outcome in WRITTEN_STATES:
            final_line = f"{outcome}  {arguments.request}  {push_result(request_file, arguments)}"
            write_final_message(conversation, outcome, final_line)
        else:
            final_line = f"{outcome}  {arguments.request}"
    except RequestChanged:
        final_line = f"discarded  {arguments.request}"
    finally:
        if conversation.spent_tokens:  # without the file the number is unknown, and not zero
            Path(run_folder, "tokens.txt").write_text(f"{conversation.spent_tokens}\n", encoding="utf-8")
    print(final_line)
    return 0
# </editor-fold>


def absolute_path(path_text: str) -> Path:
    return Path(path_text).expanduser().resolve()


def parse_arguments() -> argparse.Namespace:
    shared_arguments = argparse.ArgumentParser(add_help=False)
    shared_arguments.add_argument("--project", required=True, dest="project_id", metavar="ID")
    shared_arguments.add_argument("--delegation", type=absolute_path, required=True, metavar="FILE")
    shared_arguments.add_argument("--projects", type=absolute_path, required=True, metavar="REGISTRY")
    shared_arguments.add_argument("--shared", type=absolute_path, required=True, metavar="FOLDER")
    shared_arguments.add_argument("--owner-file", metavar="PATH", help="from the root of the project")
    shared_arguments.add_argument("--push-owner", action="append", default=[], dest="push_owners", metavar="OWNER")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    enqueue_parser = commands.add_parser("enqueue", parents=[shared_arguments])
    enqueue_parser.add_argument("requests", nargs="*", metavar="request", help="the file of a change request")
    enqueue_parser.add_argument("--every-open", action="store_true", help="every request that can receive a triage")
    enqueue_parser.add_argument("--shuttle-home", type=absolute_path, default=os.environ.get("LOOM_SHUTTLE_HOME"))
    enqueue_parser.add_argument("--dry-run", action="store_true")
    run_parser = commands.add_parser("run", parents=[shared_arguments])
    run_parser.add_argument("request", help="the path of the change request, from the working directory")
    return parser.parse_args()


def main() -> int:
    arguments = parse_arguments()
    sys.stdout.reconfigure(line_buffering=True)  # the human reads the log of a job that is still running
    # As an exception, the signal of the shuttle still lets commit_text put the original text back.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    try:
        return enqueue_triages(arguments) if arguments.command == "enqueue" else run_triage(arguments)
    except WrongUsage as error:
        print(f"triage {arguments.command}: {error}", file=sys.stderr)
        return 2
    except (ConversationError, InvalidDelegation, InvalidRequest, OSError) as error:
        print(f"triage {arguments.command}: {error}", file=sys.stderr)
        return 2 if arguments.command == "enqueue" else 1


if __name__ == "__main__":
    sys.exit(main())
