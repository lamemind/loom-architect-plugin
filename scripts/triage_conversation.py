"""The conversation that examines a change request: `claude -p`, which only reads.

Its proposal has two outputs: the message of the examination, in the chat, and an object with the texts of the file.
Each has a turn of its own, because a conversation that must return an object writes no message. The message comes
first: a conversation finds the errors of a solution while it writes the evidence and the doubts, and the object can
still change.

Nothing that the conversation asks can write, also in a project whose settings allow commands that do:
- the tools are Read, Grep, Glob and Bash, without MCP servers, and `dontAsk` denies every command that Claude Code does
  not know as a read
- the settings of the project are left out, because an allow rule of theirs would win over that. Its CLAUDE.md comes
  back as the one of an additional folder
- the other projects and the formats of this plugin are open through a Read rule, which also covers Grep, Glob and the
  shell commands that read a file, and nothing else. As additional folders they would bring the CLAUDE.md of every
  project into the context

The options hold for the first phase alone: whoever resumes the conversation to answer gives it its own. A job of the
shuttle that brings the answer of the human, or executes the proposal under the delegation (answer_conversation), gives
the permission mode of the project, and denies whatever would ask a permission, because nobody is there to give it.
"""

import json
import os
import subprocess
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, replace
from decimal import Decimal, InvalidOperation
from pathlib import Path

from activity_models import ModelSetting
from change_request import Proposal

READING_TOOLS = "Read,Grep,Glob,Bash"
USAGE_FIELDS = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
TEXT_FIELDS = ("summary", "solution", "new_texts")
MEMORY_OF_FOLDERS = {"CLAUDE_CODE_ADDITIONAL_DIRECTORIES_CLAUDE_MD": "1"}


class ConversationError(Exception):
    """The conversation gave no proposal, or no answer."""


@dataclass(frozen=True)
class Turn:
    """One turn of `claude -p`: its result and the tokens that it spent, which count also when it failed."""
    result: dict
    spent_tokens: int
    is_failed: bool

    def checked_result(self) -> dict:
        if self.is_failed:
            raise ConversationError(f"the conversation ended with {self.result.get('subtype')}: "
                                    f"{str(self.result.get('result'))[:500]}")
        return self.result


def run_turn(command: list[str], message_text: str, folder: Path, environment: dict[str, str]) -> Turn:
    """Sends a message on the input of `claude -p`; ConversationError when the output has no result."""
    try:
        completed = subprocess.run(command, input=message_text, text=True, capture_output=True, cwd=folder,
                                   env=environment)
    except OSError as error:
        raise ConversationError(f"claude did not start: {error}") from None
    try:
        result = json.loads(completed.stdout, parse_float=Decimal)
        spent_tokens = sum(result["usage"].get(field_name) or 0 for field_name in USAGE_FIELDS)
    except (ValueError, KeyError, TypeError, AttributeError):
        raise ConversationError(f"claude exited {completed.returncode} without a result: "
                                f"{(completed.stderr or completed.stdout).strip()[-500:]}") from None
    return Turn(result, spent_tokens, completed.returncode != 0 or bool(result.get("is_error")))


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


class TriageConversation:
    def __init__(
        self, project_root: Path, shared_folder: Path, readable_roots: Sequence[Path], delegation_path: Path,
        title: str, schema: dict, setting: ModelSetting
    ):
        self.session_id = str(uuid.uuid4())
        self.spent_tokens = 0
        self.project_root = project_root
        self.schema_options = ["--json-schema", json.dumps(schema)]
        self.shared_options = [
            *setting.launch_options(), "--output-format", "json", "--name", title,
            "--setting-sources", "user", "--strict-mcp-config", "--tools", READING_TOOLS,
            "--permission-mode", "dontAsk", "--permission-prompts", "none",
            "--add-dir", str(project_root), str(shared_folder),
            "--allowedTools", *(f"Read(/{readable_root}/**)" for readable_root in readable_roots),
            # The triage declares the actions reserved to the human without knowing what the human delegated. A denial
            # wins over the rule above.
            "--disallowedTools", f"Read(/{delegation_path})", f"Bash(*{delegation_path.name}*)",
        ]

    def examine(self, first_message: str) -> None:
        """The message that the human reads in the chat, with what the file leaves out."""
        result = self.send_message(first_message, "--session-id")
        if not str(result.get("result") or "").strip():
            raise ConversationError("the conversation wrote no message of the examination")

    def propose(self) -> Proposal:
        return self.request_proposal(
            "Restituisci adesso l'oggetto della proposta, che il comando scrive nella change request. Prima "
            "controllalo con il messaggio dell'esame, come stabilisce il contratto: correggi ogni errore, riporta ogni "
            "dubbio che può cambiare la risposta dell'umano, e nei testi afferma soltanto ciò che le evidenze provano.",
            "--resume")

    def correct_texts(self, refused_proposal: Proposal, refusal_text: str) -> Proposal:
        """The same proposal with the texts written again: the judgment cannot change after the proposal."""
        corrected_proposal = self.request_proposal(
            "Il repo ha rifiutato il commit della change request con la tua proposta. Il messaggio del controllo è "
            f"questo:\n\n```text\n{refusal_text}\n```\n\nCorreggi la forma dei testi che il controllo respinge e "
            "restituisci di nuovo l'intero oggetto. La soluzione, l'esito, il tipo di caso, la confidenza, le azioni "
            "riservate e gli altri fatti non cambiano.", "--resume")
        corrected_texts = {field_name: getattr(corrected_proposal, field_name) for field_name in TEXT_FIELDS}
        return replace(refused_proposal, **corrected_texts)

    def request_proposal(self, message_text: str, session_option: str) -> Proposal:
        result = self.send_message(message_text, session_option, *self.schema_options)
        if not isinstance(result.get("structured_output"), dict):
            raise ConversationError(f"the conversation returned no proposal: {str(result.get('result'))[:500]}")
        return read_proposal(result["structured_output"])

    def send_message(self, message_text: str, session_option: str, *turn_options: str) -> dict:
        """The result of one turn, with its tokens added to the spent ones."""
        command = ["claude", "-p", session_option, self.session_id, *self.shared_options, *turn_options]
        turn = run_turn(command, message_text, self.project_root, {**os.environ, **MEMORY_OF_FOLDERS})
        self.spent_tokens += turn.spent_tokens
        return turn.checked_result()
