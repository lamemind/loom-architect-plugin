"""A conversation without the human: `claude -p`, one process for each turn, whose result is a JSON object."""

import json
import os
import subprocess
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from activity_models import ModelSetting, answer_records

READING_TOOLS = "Read,Grep,Glob,Bash"
USAGE_FIELDS = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
MEMORY_OF_FOLDERS = {"CLAUDE_CODE_ADDITIONAL_DIRECTORIES_CLAUDE_MD": "1"}
# The titles of the last commits can name the answer that a conversation must find by itself.
NO_GIT_STATUS = {"CLAUDE_CODE_DISABLE_GIT_INSTRUCTIONS": "1"}
STRING_LIST = {"type": "array", "items": {"type": "string"}}


class ConversationError(Exception):
    """The conversation gave no result, or not the one that it was asked for."""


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


def usage_tokens(usage: dict) -> int:
    return sum(usage.get(field_name) or 0 for field_name in USAGE_FIELDS)


def transcript_tokens(session_id: str) -> int | None:
    """The tokens of every answer of a conversation; None when its transcript has no answer."""
    usage_of_message = {}
    for record in answer_records(session_id):  # from the last one, and an answer with several blocks has several records
        usage_of_message.setdefault(record["message"].get("id"), record["message"].get("usage") or {})
    return sum(map(usage_tokens, usage_of_message.values())) if usage_of_message else None


def run_turn(session_id: str, command: list[str], message_text: str, folder: Path, environment: dict[str, str]) -> Turn:
    """Sends a message on the input of `claude -p`; ConversationError when the output has no result."""
    earlier_tokens = transcript_tokens(session_id) or 0  # a resumed conversation has the answers of its other turns
    try:
        completed = subprocess.run(command, input=message_text, text=True, capture_output=True, cwd=folder,
                                   env=environment)
    except OSError as error:
        raise ConversationError(f"claude did not start: {error}") from None
    try:
        result = json.loads(completed.stdout, parse_float=Decimal)
        reported_tokens = usage_tokens(result["usage"])
    except (ValueError, KeyError, TypeError, AttributeError):
        raise ConversationError(f"claude exited {completed.returncode} without a result: "
                                f"{(completed.stderr or completed.stdout).strip()[-500:]}") from None
    # after a wait for a command in the background the result has the tokens of the last answer only
    spent_tokens = max(reported_tokens, (transcript_tokens(session_id) or 0) - earlier_tokens)
    return Turn(result, spent_tokens, completed.returncode != 0 or bool(result.get("is_error")))


def object_schema(**properties: dict) -> dict:
    return {"type": "object", "additionalProperties": False, "required": list(properties), "properties": properties}


def projects_description(projects: dict[str, str]) -> str:
    project_lines = "".join(f"  - `{project_id}`: `{project_root}`\n" for project_id, project_root in projects.items())
    return f"- progetti del registro, di cui puoi leggere i file:\n{project_lines}"


def read_rule(readable_path: Path) -> str:
    return f"Read(/{readable_path})"


def reading_options(project_root: Path, shared_folder: Path, readable_roots: Iterable[Path]) -> list[str]:
    """The options of a conversation that can only read, also in a project whose settings allow commands that write:
    - the tools are Read, Grep, Glob and Bash, without MCP servers, and `dontAsk` denies every command that Claude Code
      does not know as a read
    - the settings of the project are left out, because an allow rule of theirs would win over that. Its CLAUDE.md comes
      back as the one of an additional folder
    - the other folders are open through a Read rule, which also covers Grep, Glob and the shell commands that read a
      file, and nothing else. As additional folders they would bring the CLAUDE.md of every project into the context
    """
    return [
        "--setting-sources", "user", "--strict-mcp-config", "--tools", READING_TOOLS,
        "--permission-mode", "dontAsk", "--permission-prompts", "none",
        "--add-dir", str(project_root), str(shared_folder),
        "--allowedTools", *(read_rule(readable_root / "**") for readable_root in readable_roots),
    ]


class Conversation:
    """Its id is chosen here, for the human who resumes it."""

    turn_environment = MEMORY_OF_FOLDERS

    def __init__(self, project_root: Path, title: str, setting: ModelSetting, permission_options: Sequence[str]):
        self.session_id = str(uuid.uuid4())
        self.setting = setting
        self.spent_tokens = 0
        self.project_root = project_root
        self.is_started = False
        self.shared_options = [*setting.launch_options(), "--output-format", "json", "--name", title, *permission_options]

    def send_message(self, message_text: str, *turn_options: str) -> dict:
        """The result of one turn, with its tokens added to the spent ones."""
        session_option = "--resume" if self.is_started else "--session-id"
        self.is_started = True
        command = ["claude", "-p", session_option, self.session_id, *self.shared_options, *turn_options]
        turn = run_turn(self.session_id, command, message_text, self.project_root,
                        {**os.environ, **self.turn_environment})
        self.spent_tokens += turn.spent_tokens
        return turn.checked_result()

    def request_object(self, message_text: str, schema: dict) -> dict:
        """The object of a turn of its own: a conversation that must return an object writes no message."""
        result = self.send_message(message_text, "--json-schema", json.dumps(schema))
        if not isinstance(result.get("structured_output"), dict):
            raise ConversationError(f"the conversation returned no object: {str(result.get('result'))[:500]}")
        return result["structured_output"]
