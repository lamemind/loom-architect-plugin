"""The end of a proposal without its conversation: the answers that change a file alone, and the push of their commit."""

from change_request import RequestFile
from job_queue import WrongUsage
from work_request import WorkRequest, action_entry, object_link, reason_cell

REFUSED_PROPOSAL_REASON = "l'umano ha respinto la proposta"
REJECTED_DISCARD_ACTION = "discard rejected"


def push_result(request_file: RequestFile) -> str:
    """Pushes the commits of the branch, and says what happened: a project without a remote, or that git cannot reach, is
    no fault."""
    refusal_text = request_file.push_commit()
    return f"not pushed: {refusal_text}" if refusal_text else "pushed"


def closing_result(request_file: RequestFile, refusal_text: str) -> int:
    """Pushes the commit of a closing, unless a hook refused it; returns the exit code."""
    if refusal_text:
        print(f"commit refused:\n{refusal_text}\nrefused  {request_file.request_address}")
        return 1
    print(f"closed  {request_file.request_address}  {push_result(request_file)}")
    return 0


def conclude_work_request(work_request: WorkRequest, status: str, outcome_entry: str) -> int:
    """Writes the answer of the human in the row of the Request, and removes its proposal."""
    work_request.refresh()
    refusal_text = work_request.commit_text(work_request.answered_text(status, outcome_entry),
                                            f"{work_request.commit_subject}, {status}")
    return closing_result(work_request, refusal_text)


def answer_discard(work_request: WorkRequest, is_confirmed: bool) -> int:
    if is_confirmed:
        return conclude_work_request(work_request, "discarded", work_request.discard_reason)
    return conclude_work_request(
        work_request, "taken" if work_request.has_vision else "open", action_entry(REJECTED_DISCARD_ACTION))


def leave_work_request(work_request: WorkRequest, decision: str) -> int:
    reason = work_request.unavailable_reason("proposed")
    if not reason and decision != "leave":
        reason = "without its conversation the proposal on a Request can only be refused, with leave"
    if not reason and work_request.is_discard_proposal:
        reason = "the proposal is already to discard it: the command answer confirms it or refuses it"
    if reason:
        raise WrongUsage(f"{work_request.request_address}: {reason}")
    return conclude_work_request(work_request, "discarded", REFUSED_PROPOSAL_REASON)


def record_outcome(work_request: WorkRequest, link_path: str, reason_text: str) -> int:
    """Writes `taken` with the link to an object, or `discarded` with the reason when there is no link."""
    reason = work_request.unavailable_reason("proposed")
    if reason:
        raise WrongUsage(f"{work_request.request_address}: {reason}")
    outcome_entry = object_link(work_request.project_root, link_path) if link_path else reason_cell(reason_text)
    if not outcome_entry:
        raise WrongUsage("the reason is empty")
    return conclude_work_request(work_request, "taken" if link_path else "discarded", outcome_entry)
