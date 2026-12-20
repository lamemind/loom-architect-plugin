#!/usr/bin/env -S python3 -IB
"""The triage of the change requests: one conversation for each open request, which writes a proposal in its file.

Usage:
  triage.py enqueue (--project <id>... | --every-project) --delegation <file> --projects <registry.json>
                    --shared <folder> [--shuttle-home <folder>] [--dry-run]
  triage.py run --project <id> --delegation <file> --projects <registry.json> --shared <folder> <request>

--delegation is the file of the human with the case types and the thresholds, in the format that check-delegation.py
describes. --projects is the registry, a JSON file with the key `projects`, id -> root. --shared is the folder
`architecture/` with the objects common to several projects, which every triage can read.

`enqueue` writes one job for each change request of the projects that is open and has no triage, in the lane `triage`
of the queue of the shuttle: --shuttle-home, or $LOOM_SHUTTLE_HOME. The blocking requests come first, then the order is
the one of the files. A request whose triage is already in the queue or running is left out, and so is a file with a
change that nobody has committed. --dry-run prints the list and writes nothing.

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

Every commit holds the file of the request alone, and nothing is ever pushed. The last line of the output names the
outcome, and the tokens go to $LOOM_SHUTTLE_RUN_DIR/tokens.txt.

Exit codes of `run`: 0 the job worked, whatever the outcome · 1 a fault: the conversation, git, or a file that cannot
be read · 2 wrong usage · 143 stopped by SIGTERM. Exit codes of `enqueue`: 0 jobs written or listed · 2 nothing written.
"""

import argparse
import json
import os
import re
import signal
import sys
from collections.abc import Iterator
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


def waiting_requests(project_id: str, project_root: Path, busy_keys: set[tuple[str, str]]) -> Iterator[RequestFile]:
    """The requests of a project that need a triage; the ones left out for a reason to know are printed."""
    for file_path in sorted((project_root / REQUESTS_FOLDER).glob("*.md")):
        relative_path = f"{REQUESTS_FOLDER}/{file_path.name}"
        try:
            request_file = RequestFile(project_root, relative_path)
            reason = request_file.unavailable_reason()
        except InvalidRequest as error:
            reason = str(error)
        if not reason and (str(project_root), relative_path) in busy_keys:
            reason = "its triage is already in the queue or running"
        if not reason:
            yield request_file
        elif not reason.startswith(("status closed", "triage ")):
            print(f"  left out  {project_id}/{file_path.name}: {reason}")


def write_job(queue_folder: Path, job_name: str, job: dict) -> None:
    temporary_path = queue_folder / f".{job_name}.json.tmp"
    temporary_path.write_text(json.dumps(job, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary_path.rename(queue_folder / f"{job_name}.json")


def enqueue_triages(arguments: argparse.Namespace) -> int:
    if arguments.shuttle_home is None or not (arguments.shuttle_home / "queue").is_dir():
        raise WrongUsage("--shuttle-home, or $LOOM_SHUTTLE_HOME, must name the folder of the shuttle with its queue")
    projects = load_projects(arguments.projects)
    unknown_ids = set(arguments.project_ids) - set(projects)
    if unknown_ids:
        raise WrongUsage(f"not in the registry: {', '.join(sorted(unknown_ids))}")
    load_delegation(arguments.delegation, set(projects))
    busy_keys = busy_requests(arguments.shuttle_home)
    chosen_requests = [
        (project_id, request_file)
        for project_id in (projects if arguments.every_project else dict.fromkeys(arguments.project_ids))
        for request_file in waiting_requests(project_id, Path(projects[project_id]).resolve(), busy_keys)
    ]
    chosen_requests.sort(key=lambda chosen: not is_blocking(chosen[1]))
    time_stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    for job_number, (project_id, request_file) in enumerate(chosen_requests, 1):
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
                "--projects", str(arguments.projects), "--shared", str(arguments.shared), request_file.relative_path,
            ],
            "label": f"triage · {project_id}/{request_file.request_slug}",
        })
    print(f"triage enqueue: {len(chosen_requests)} jobs{' (dry run)' if arguments.dry_run else ''}")
    return 0
# </editor-fold>


# <editor-fold desc="run">
def first_message(contract_text: str, case_types_section: str, request_file: RequestFile, arguments) -> str:
    return (
        f"{contract_text.strip()}\n\n---\n\n{case_types_section}\n\n---\n\n# La change request\n\n"
        f"- progetto: `{arguments.project_id}`, nella cartella corrente\n"
        f"- file: `{request_file.relative_path}`\n"
        f"- cartella `architecture/` degli oggetti comuni a più progetti: `{arguments.shared}`\n"
        f"- permessi della prima fase: passano i comandi che leggono, eseguiti nella cartella corrente. Vengono negati "
        f"`git -C`, i cicli della shell e ogni redirezione verso un file\n\n"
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
    conversation = TriageConversation(
        request_file.project_root, arguments.shared, arguments.delegation, f"triage · {request_file.request_slug}",
        output_schema(case_types, KNOWN_OUTCOMES, reserved_actions))
    print(f"conversation {conversation.session_id}")
    try:
        proposal = conversation.propose(first_message(contract_text, case_types_section, request_file, arguments))
        print(json.dumps(asdict(proposal), indent=1, ensure_ascii=False, default=str))
        outcome = settle_request(request_file, conversation, proposal, arguments)
    except RequestChanged:
        outcome = "discarded"
    finally:
        if conversation.spent_tokens:  # without the file the number is unknown, and not zero
            Path(run_folder, "tokens.txt").write_text(f"{conversation.spent_tokens}\n", encoding="utf-8")
    print(f"{outcome}  {arguments.request}")
    return 0
# </editor-fold>


def absolute_path(path_text: str) -> Path:
    return Path(path_text).expanduser().resolve()


def parse_arguments() -> argparse.Namespace:
    shared_arguments = argparse.ArgumentParser(add_help=False)
    shared_arguments.add_argument("--delegation", type=absolute_path, required=True, metavar="FILE")
    shared_arguments.add_argument("--projects", type=absolute_path, required=True, metavar="REGISTRY")
    shared_arguments.add_argument("--shared", type=absolute_path, required=True, metavar="FOLDER")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    enqueue_parser = commands.add_parser("enqueue", parents=[shared_arguments])
    enqueued_projects = enqueue_parser.add_mutually_exclusive_group(required=True)
    enqueued_projects.add_argument("--project", action="append", default=[], dest="project_ids", metavar="ID")
    enqueued_projects.add_argument("--every-project", action="store_true")
    enqueue_parser.add_argument("--shuttle-home", type=absolute_path, default=os.environ.get("LOOM_SHUTTLE_HOME"))
    enqueue_parser.add_argument("--dry-run", action="store_true")
    run_parser = commands.add_parser("run", parents=[shared_arguments])
    run_parser.add_argument("--project", required=True, dest="project_id", metavar="ID")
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
