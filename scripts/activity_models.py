"""The model and the effort of an activity: the choice of the user, or the default that this plugin declares.

The file of the user holds the activities of every component: whoever enqueues a job gives its path. A value that is not
valid is skipped with a warning and never stops a launch, and an unknown model id is valid.
"""

import json
import re
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

DECLARATION_PATH = Path(__file__).resolve().parent.parent / "loom-activities.json"
TRANSCRIPTS_FOLDER = Path(".claude", "projects")
MODEL_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/@\[\]-]*")
EFFORT_LEVELS = ("low", "medium", "high", "xhigh", "max")
VALUE_CHECKS = {
    "model": lambda value: isinstance(value, str) and MODEL_PATTERN.fullmatch(value) is not None,
    "effort": lambda value: value in EFFORT_LEVELS,
}


@dataclass(frozen=True)
class ModelSetting:
    model: str
    effort: str

    def launch_options(self) -> list[str]:
        return ["--model", self.model, "--effort", self.effort]


def print_warning(warning_text: str) -> None:
    print(f"warning: {warning_text}", file=sys.stderr, flush=True)


def user_choice(user_file: Path, component_id: str, activity_id: str) -> dict:
    """The valid values that the user chose for the activity; a missing file is the normal case."""
    try:
        chosen_values = json.loads(user_file.read_text(encoding="utf-8"))
        for key in ("activities", component_id, activity_id):
            chosen_values = chosen_values.get(key, {})
        chosen_fields = dict(chosen_values)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, TypeError, AttributeError) as error:
        print_warning(f"{user_file} is ignored: {error}")
        return {}
    valid_values = {}
    for field_name, is_valid in VALUE_CHECKS.items():
        if field_name not in chosen_fields:
            continue
        if is_valid(chosen_fields[field_name]):
            valid_values[field_name] = chosen_fields[field_name]
        else:
            print_warning(f"{user_file}: {component_id}.{activity_id}.{field_name} is ignored: "
                          f"{chosen_fields[field_name]!r}")
    return valid_values


def activity_setting(activity_id: str, user_file: Path | None = None) -> ModelSetting:
    declaration = json.loads(DECLARATION_PATH.read_text(encoding="utf-8"))
    activity = next(activity for activity in declaration["activities"] if activity["id"] == activity_id)
    default_values = {field_name: activity[field_name] for field_name in VALUE_CHECKS}
    chosen_values = user_choice(user_file, declaration["component"], activity_id) if user_file else {}
    return ModelSetting(**{**default_values, **chosen_values})


def answer_records(session_id: str) -> Iterator[dict]:
    """The answers of the conversation, from the last one."""
    for transcript_path in (Path.home() / TRANSCRIPTS_FOLDER).glob(f"*/{session_id}.jsonl"):
        for line in reversed(transcript_path.read_text(encoding="utf-8", errors="replace").splitlines()):
            try:
                record = json.loads(line)
            except ValueError:  # the last line of a process that was stopped
                continue
            if isinstance(record, dict) and record.get("type") == "assistant" and isinstance(record.get("message"), dict):
                yield record


def resumed_setting(session_id: str, activity_id: str) -> ModelSetting:
    """What the conversation answered with, because another model would lose its cache and change its judgment."""
    setting = activity_setting(activity_id)
    for record in answer_records(session_id):
        answer_model = record["message"].get("model")
        if not VALUE_CHECKS["model"](answer_model):  # `<synthetic>`: a message that the CLI wrote by itself
            continue
        answer_effort = record.get("effort")
        return ModelSetting(answer_model, answer_effort if VALUE_CHECKS["effort"](answer_effort) else setting.effort)
    return setting
