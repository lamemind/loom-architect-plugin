"""The conversation that examines a change request, or a Request: `claude -p`, which only reads.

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
from change_request import Proposal, SolutionProposal
from conversation import Conversation, ConversationError, Turn, read_rule, reading_options, run_turn
from theme_and_moment import KNOWN_MOMENTS, DecisionTiming

TEXT_FIELDS = ("summary", "solution", "new_texts")


def answer_conversation(
    project_root: Path, session_id: str, message_text: str, permission_mode: str, setting: ModelSetting
) -> Turn:
    """The decision on the proposal, in a turn without the human: what would ask a permission is denied."""
    command = ["claude", "-p", "--resume", session_id, *setting.launch_options(), "--output-format", "json",
               "--permission-mode", permission_mode, "--permission-prompts", "none"]
    return run_turn(command, message_text, project_root, dict(os.environ))


def object_schema(field_schemas: dict[str, dict]) -> dict:
    return {"type": "object", "additionalProperties": False, "required": list(field_schemas),
            "properties": field_schemas}


def timing_schemas(themes: Sequence[str], open_packages: Sequence[str]) -> dict[str, dict]:
    """The schemas of the theme and of the moment, which list what exists now."""
    # An empty `enum` is not a valid schema.
    packages_schema = {"items": {"enum": list(open_packages)}} if open_packages else {"maxItems": 0}
    return {
        "theme": {"enum": list(themes)},
        "moment": {"enum": list(KNOWN_MOMENTS)},
        "open_packages": {"type": "array", **packages_schema},
    }


def solution_schemas(known_outcomes: Sequence[str]) -> dict[str, dict]:
    """The schemas of the fields that every proposal has, besides the theme and the moment."""
    return {
        "outcome": {"enum": list(known_outcomes)},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
        **{field_name: {"type": "string"} for field_name in TEXT_FIELDS},
    }


def output_schemas(
    case_types: Sequence[str], known_outcomes: Sequence[str], reserved_actions: Sequence[str]
) -> dict[str, dict]:
    """The schemas of the proposal on a change request, without the theme and the moment."""
    return {
        "case_type": {"enum": list(case_types)},
        "reserved_actions": {"type": "array", "items": {"enum": list(reserved_actions)}},
        "has_other_facts": {"type": "boolean"},
        **solution_schemas(known_outcomes),
    }


def read_timing(output_fields: dict) -> DecisionTiming:
    try:
        return DecisionTiming(output_fields["theme"], output_fields["moment"],
                              tuple(dict.fromkeys(output_fields["open_packages"])))
    except (KeyError, TypeError) as error:
        raise ConversationError(f"the output has no theme and moment: {error!r}") from None


def solution_values(output_fields: dict) -> dict:
    """The values of the fields that every proposal has."""
    return {
        "outcome": output_fields["outcome"],
        "confidence": Decimal(str(output_fields["confidence"])),
        "timing": read_timing(output_fields),
        **{field_name: output_fields[field_name] for field_name in TEXT_FIELDS},
    }


class TriageConversation(Conversation):
    examined_object = "change request"
    settled_judgment = ("La soluzione, l'esito, il tipo di caso, la confidenza, il tema, il momento, le azioni riservate "
                        "e gli altri fatti non cambiano.")

    def __init__(
        self, project_root: Path, shared_folder: Path, readable_roots: Sequence[Path], delegation_path: Path,
        title: str, judgment_schemas: dict[str, dict], timing_schemas: dict[str, dict], setting: ModelSetting
    ):
        super().__init__(project_root, title, setting, [
            *reading_options(project_root, shared_folder, readable_roots),
            # The triage declares the actions reserved to the human without knowing what the human delegated. A denial
            # wins over the rules above.
            "--disallowedTools", read_rule(delegation_path), f"Bash(*{delegation_path.name}*)",
        ])
        self.proposal_schema = object_schema({**judgment_schemas, **timing_schemas})
        self.timing_schema = object_schema(timing_schemas)

    def examine(self, first_message: str) -> None:
        """The message that the human reads in the chat, with what the file leaves out."""
        result = self.send_message(first_message)
        if not str(result.get("result") or "").strip():
            raise ConversationError("the conversation wrote no message of the examination")

    def propose(self) -> SolutionProposal:
        return self.request_proposal(
            f"Restituisci adesso l'oggetto della proposta, che il comando scrive nella {self.examined_object}. Prima "
            "controllalo con il messaggio dell'esame, come stabilisce il contratto: correggi ogni errore, riporta ogni "
            "dubbio che può cambiare la risposta dell'umano, e nei testi afferma soltanto ciò che le evidenze provano.")

    def correct_texts(self, refused_proposal: SolutionProposal, refusal_text: str) -> SolutionProposal:
        """The same proposal with the texts written again: the judgment cannot change after the proposal."""
        corrected_proposal = self.request_proposal(
            f"Il repo ha rifiutato il commit della {self.examined_object} con la tua proposta. Il messaggio del controllo è "
            f"questo:\n\n```text\n{refusal_text}\n```\n\nCorreggi la forma dei testi che il controllo respinge e "
            f"restituisci di nuovo l'intero oggetto. {self.settled_judgment}")
        corrected_texts = {field_name: getattr(corrected_proposal, field_name) for field_name in TEXT_FIELDS}
        return replace(refused_proposal, **corrected_texts)

    def correct_timing(self, refused_proposal: SolutionProposal, refusal_text: str) -> SolutionProposal:
        """The same proposal with another theme and another moment."""
        corrected_fields = self.request_object(
            "Il comando non può scrivere il tema e il momento della proposta. Il motivo è questo:\n\n"
            f"```text\n{refusal_text}\n```\n\nControlla di nuovo i file, che possono essere cambiati durante l'esame, e "
            "restituisci il tema, il momento e i work package aperti, secondo §Il tema e il momento del contratto. Il resto "
            "della proposta non cambia.", self.timing_schema)
        return replace(refused_proposal, timing=read_timing(corrected_fields))

    def request_proposal(self, message_text: str) -> SolutionProposal:
        output_fields = self.request_object(message_text, self.proposal_schema)
        try:
            return self.read_proposal(output_fields)
        except (KeyError, TypeError, InvalidOperation) as error:
            raise ConversationError(f"the output is not a proposal: {error!r}") from None

    def read_proposal(self, output_fields: dict) -> SolutionProposal:
        return Proposal(
            case_type=output_fields["case_type"],
            reserved_actions=tuple(dict.fromkeys(output_fields["reserved_actions"])),
            has_other_facts=output_fields["has_other_facts"],
            **solution_values(output_fields),
        )


class WorkRequestConversation(TriageConversation):
    """The conversation that examines a Request: its proposal always waits for the human."""

    examined_object = "Request"
    settled_judgment = "La soluzione, l'esito, la confidenza, il tema e il momento non cambiano."

    def read_proposal(self, output_fields: dict) -> SolutionProposal:
        known_outcomes = self.proposal_schema["properties"]["outcome"]["enum"]
        # a task is an outcome of a change request, and an idea of the human never becomes one directly
        if output_fields["outcome"] not in known_outcomes:
            raise ConversationError(f"«{output_fields['outcome']}» is not an outcome of a Request: "
                                    f"{', '.join(known_outcomes)}")
        return SolutionProposal(**solution_values(output_fields))
