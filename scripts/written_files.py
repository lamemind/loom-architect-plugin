"""What a conversation wrote with its own tools, read in its transcript: the content that it left in every file.

A transcript records each use of Edit and Write with its result. The content of a file whose changes cannot be followed
from one use to the next is UNKNOWN_CONTENT: nobody can then say whether another session has changed the file.
"""

import json
from collections.abc import Callable, Iterator
from pathlib import Path

from activity_models import TRANSCRIPTS_FOLDER

UNKNOWN_CONTENT = b"\0unknown"
WRITING_TOOLS = ("Write", "Edit", "NotebookEdit")


def tool_uses(session_id: str) -> Iterator[tuple[str, dict, dict]]:
    """The name, the input and the result of every use of a writing tool that succeeded, in their order."""
    pending_uses: dict[str, tuple[str, dict]] = {}
    for transcript_path in (Path.home() / TRANSCRIPTS_FOLDER).glob(f"*/{session_id}.jsonl"):
        for line in transcript_path.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                record = json.loads(line)
                content_blocks = record["message"]["content"]
            except (ValueError, KeyError, TypeError):  # another kind of record, or the last line of a stopped process
                continue
            for block in content_blocks if isinstance(content_blocks, list) else []:
                if block.get("type") == "tool_use" and block.get("name") in WRITING_TOOLS:
                    pending_uses[block["id"]] = (block["name"], block["input"])
                elif block.get("type") == "tool_result" and block.get("tool_use_id") in pending_uses:
                    tool_name, tool_input = pending_uses.pop(block["tool_use_id"])
                    tool_result = record.get("toolUseResult")
                    if not block.get("is_error"):
                        yield tool_name, tool_input, tool_result if isinstance(tool_result, dict) else {}


def edited_content(earlier_content: bytes | None, tool_input: dict, tool_result: dict) -> bytes:
    """The result can hold the text before the edit, and the strings as the tool has found them in the file."""
    original_text = tool_result.get("originalFile")
    if original_text is None:
        if earlier_content is None or earlier_content == UNKNOWN_CONTENT:
            return UNKNOWN_CONTENT
        original_text = earlier_content.decode("utf-8", "replace")
    old_text = tool_result.get("oldString", tool_input.get("old_string"))
    new_text = tool_result.get("newString", tool_input.get("new_string"))
    if not old_text or new_text is None or old_text not in original_text:
        return UNKNOWN_CONTENT
    replaces_all = tool_result.get("replaceAll", tool_input.get("replace_all", False))
    return original_text.replace(old_text, new_text, -1 if replaces_all else 1).encode("utf-8")


def written_contents(session_id: str, content_before: Callable[[Path], bytes | None]) -> dict[Path, bytes]:
    """The last content that the conversation gave to every file. `content_before` is the one from before its work."""
    found_contents: dict[Path, bytes] = {}
    for tool_name, tool_input, tool_result in tool_uses(session_id):
        given_path = tool_input.get("file_path") or tool_input.get("notebook_path")
        if not given_path:
            continue
        file_path = real_path(given_path)
        if tool_name == "Write" and isinstance(tool_input.get("content"), str):
            found_contents[file_path] = tool_input["content"].encode("utf-8")
        elif tool_name == "Edit":
            earlier_content = found_contents[file_path] if file_path in found_contents else content_before(file_path)
            found_contents[file_path] = edited_content(earlier_content, tool_input, tool_result)
        else:
            found_contents[file_path] = UNKNOWN_CONTENT
    return found_contents


def real_path(given_path: str) -> Path:
    """The path as git names it: the folders are followed, and a file that is itself a link is not."""
    absolute_path = Path(given_path).absolute()
    return absolute_path.parent.resolve() / absolute_path.name


def same_content(one_content: bytes | None, other_content: bytes | None) -> bool:
    """The tools keep the line ends of the file, which the text of a transcript does not tell."""
    if one_content is None or other_content is None:
        return one_content is other_content
    return one_content.replace(b"\r\n", b"\n") == other_content.replace(b"\r\n", b"\n")
