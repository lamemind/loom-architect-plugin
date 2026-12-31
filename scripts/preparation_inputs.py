"""What the chat that received the approval of a part hands over to the preparation of its work package.

- the Vision and the commit of the approval, which go together: the folder of the part is read at that commit, because it
  can hold the next part by the time the work is prepared
- a note with what the agent must pay attention to. The job keeps its text, because the file can be gone when it starts

All of them are optional: a record can have no Vision, and somebody can launch a preparation by hand.
"""

import argparse
import json
import re
from dataclasses import dataclass
from pathlib import Path

from part_files import PART_FILE, is_text, list_of
from project_visions import VISION_FILE
from repository_file import GitFolder, InvalidRequest
from vision_points import PAGES_FOLDER, VISIONS_FOLDER
from work_package import InvalidWorkPackage

VISION_ADDRESS = re.compile(r"([\w.-]+)·(AV[1-9]\d*)")
COMMIT_ID = re.compile(r"[0-9a-f]{7,40}")
VISION_OPTION = "--vision"
COMMIT_OPTION = "--approval-commit"
NOTE_OPTION = "--note-text"


@dataclass(frozen=True)
class PreparationInputs:
    vision_address: str = ""
    approval_commit: str = ""
    note_text: str = ""

    def __bool__(self) -> bool:
        return bool(self.vision_address or self.approval_commit or self.note_text)

    def job_arguments(self) -> list[str]:
        option_values = {VISION_OPTION: self.vision_address, COMMIT_OPTION: self.approval_commit, NOTE_OPTION: self.note_text}
        # with `=` a note that begins with a dash is not read as an option
        return [f"{option_name}={option_value}" for option_name, option_value in option_values.items() if option_value]

    @classmethod
    def from_job(cls, command: list[str]) -> "PreparationInputs":
        """The inputs that an earlier job received."""
        def option_value(option_name: str) -> str:
            return next((argument.partition("=")[2] for argument in command if argument.startswith(f"{option_name}=")), "")
        return cls(option_value(VISION_OPTION), option_value(COMMIT_OPTION), option_value(NOTE_OPTION))


@dataclass(frozen=True)
class ApprovedPart:
    """The folder of a part at the commit of its approval."""
    vision_address: str
    approval_commit: str
    project_root: Path
    folder_path: str
    file_names: tuple[str, ...]
    delegated_points: tuple[str, ...]


def add_input_options(argument_parser: argparse.ArgumentParser) -> None:
    argument_parser.add_argument(VISION_OPTION, default="", metavar="PROJECT·AVn", help="the Vision of the approved part")
    argument_parser.add_argument(COMMIT_OPTION, default="", metavar="SHA", help="the commit of the approval")


def read_note(note_path: Path | None) -> str:
    if note_path is None:
        return ""
    try:
        note_text = note_path.read_text(encoding="utf-8").strip()
    except (OSError, ValueError) as error:
        raise InvalidWorkPackage(f"the note cannot be read: {error}") from None
    if not note_text:
        raise InvalidWorkPackage(f"the note is empty: {note_path}")
    return note_text


def approved_part(inputs: PreparationInputs, registered_roots: dict[str, Path]) -> ApprovedPart | None:
    """The part that the human approved; None without a Vision. InvalidWorkPackage when the commit does not hold it."""
    if not inputs.vision_address and not inputs.approval_commit:
        return None
    if not inputs.vision_address or not inputs.approval_commit:
        raise InvalidWorkPackage(f"{VISION_OPTION} and {COMMIT_OPTION} go together")
    address_match = VISION_ADDRESS.fullmatch(inputs.vision_address)
    if address_match is None or address_match[1] not in registered_roots:
        raise InvalidWorkPackage(f"not a Vision of a project of the registry: {inputs.vision_address}")
    if not COMMIT_ID.fullmatch(inputs.approval_commit):
        raise InvalidWorkPackage(f"not the hash of a commit: {inputs.approval_commit}")
    project_root = registered_roots[address_match[1]]
    try:
        return read_part(inputs, project_root, address_match[2])
    except InvalidRequest as error:
        raise InvalidWorkPackage(f"the approved part cannot be read: {error}") from None


def read_part(inputs: PreparationInputs, project_root: Path, vision_id: str) -> ApprovedPart:
    git_folder, commit_id = GitFolder(project_root), inputs.approval_commit

    def committed_files(folder_path: str) -> list[str]:
        return git_folder.run_checked_git("ls-tree", "-r", "-z", "--name-only", commit_id, f"{folder_path}/").split("\0")

    vision_matches = filter(None, (VISION_FILE.match(Path(file_name).name) for file_name in committed_files(str(VISIONS_FOLDER))))
    vision_slug = next((found[3] for found in vision_matches if found[1] == vision_id), None)
    if vision_slug is None:
        raise InvalidWorkPackage(f"the commit {commit_id} has no {inputs.vision_address}")
    folder_path = f"{PAGES_FOLDER}/{vision_slug}"
    part_text = git_folder.run_checked_git("show", f"{commit_id}:./{folder_path}/{PART_FILE}")
    try:
        delegated_points = json.loads(part_text)["delegated"]
    except (ValueError, KeyError, TypeError):
        delegated_points = None
    if not list_of(is_text)(delegated_points):
        raise InvalidWorkPackage(f"{PART_FILE} of {inputs.vision_address} at {commit_id} has no list `delegated`")
    return ApprovedPart(inputs.vision_address, commit_id, project_root, folder_path,
                        tuple(filter(None, committed_files(folder_path))), tuple(delegated_points))
