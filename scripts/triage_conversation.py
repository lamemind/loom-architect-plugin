"""The conversation that examines a change request: `claude -p`, which only reads.

Its proposal has two outputs: the message of the examination, in the chat, and an object with the texts of the file.
Each has a turn of its own, because a conversation that must return an object writes no message. The message comes
first: a conversation finds the errors of a solution while it writes the evidence and the doubts, and the object can
still change.

Nothing that the conversation asks can write: conversation.reading_options says why.

The options hold for the first phase alone: whoever resumes the conversation to answer gives it its own. A job of the
shuttle that brings the answer of the human, or executes the proposal under the delegation (answer_conversation), gives
the permission mode of the project, and denies whatever would ask a permission, because nobody is there to give it.
"""

import os
from collections.abc import Sequence
from dataclasses import replace
from decimal import Decimal, InvalidOperation
from pathlib import Path

from activity_models import ModelSetting
from change_request import Proposal
from conversation import Conversation, ConversationError, Turn, read_rule, reading_options, run_turn

TEXT_FIELDS = ("summary", "solution", "new_texts")


def answer_conversation(
    project_root: Path, session_id: str, message_text: str, permission_mode: str, setting: ModelSetting
) -> Turn:
    """The decision on the proposal, in a turn without the human: what would ask a permission is denied."""
    command = ["claude", "-p", "--resume", session_id, *setting.launch_options(), "--output-format", "json",
               "--permission-mode", permission_mode, "--permission-prompts", "none"]
    return run_turn(command, message_text, project_root, dict(os.environ))


def output_schema(case_types: Sequence[str], known_outcomes: Sequence[str], reserved_actions: Sequence[str]) -> dict:
    """The JSON schema of the output that the contract describes."""
    fields = {
        "case_type": {"enum": list(case_types)},
        "outcome": {"enum": list(known_outcomes)},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
        "reserved_actions": {"type": "array", "items": {"enum": list(reserved_actions)}},
        "has_other_facts": {"type": "boolean"},
        **{field_name: {"type": "string"} for field_name in TEXT_FIELDS},
    }
    return {"type": "object", "additionalProperties": False, "required": list(fields), "properties": fields}


def read_proposal(output_fields: dict) -> Proposal:
    try:
        return Proposal(
            case_type=output_fields["case_type"],
            outcome=output_fields["outcome"],
            confidence=Decimal(str(output_fields["confidence"])),
            reserved_actions=tuple(dict.fromkeys(output_fields["reserved_actions"])),
            has_other_facts=output_fields["has_other_facts"],
            **{field_name: output_fields[field_name] for field_name in TEXT_FIELDS},
        )
    except (KeyError, TypeError, InvalidOperation) as error:
        raise ConversationError(f"the output is not a proposal: {error!r}") from None


class TriageConversation(Conversation):
    def __init__(
        self, project_root: Path, shared_folder: Path, readable_roots: Sequence[Path], delegation_path: Path,
        title: str, schema: dict, setting: ModelSetting
    ):
        super().__init__(project_root, title, setting, [
            *reading_options(project_root, shared_folder, readable_roots),
            # The triage declares the actions reserved to the human without knowing what the human delegated. A denial
            # wins over the rules above.
            "--disallowedTools", read_rule(delegation_path), f"Bash(*{delegation_path.name}*)",
        ])
        self.schema = schema

    def examine(self, first_message: str) -> None:
        """The message that the human reads in the chat, with what the file leaves out."""
        result = self.send_message(first_message)
        if not str(result.get("result") or "").strip():
            raise ConversationError("the conversation wrote no message of the examination")

    def propose(self) -> Proposal:
        return self.request_proposal(
            "Restituisci adesso l'oggetto della proposta, che il comando scrive nella change request. Prima "
            "controllalo con il messaggio dell'esame, come stabilisce il contratto: correggi ogni errore, riporta ogni "
            "dubbio che può cambiare la risposta dell'umano, e nei testi afferma soltanto ciò che le evidenze provano.")

    def correct_texts(self, refused_proposal: Proposal, refusal_text: str) -> Proposal:
        """The same proposal with the texts written again: the judgment cannot change after the proposal."""
        corrected_proposal = self.request_proposal(
            "Il repo ha rifiutato il commit della change request con la tua proposta. Il messaggio del controllo è "
            f"questo:\n\n```text\n{refusal_text}\n```\n\nCorreggi la forma dei testi che il controllo respinge e "
            "restituisci di nuovo l'intero oggetto. La soluzione, l'esito, il tipo di caso, la confidenza, le azioni "
            "riservate e gli altri fatti non cambiano.")
        corrected_texts = {field_name: getattr(corrected_proposal, field_name) for field_name in TEXT_FIELDS}
        return replace(refused_proposal, **corrected_texts)

    def request_proposal(self, message_text: str) -> Proposal:
        return read_proposal(self.request_object(message_text, self.schema))
