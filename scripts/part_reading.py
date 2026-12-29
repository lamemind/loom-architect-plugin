"""The fourth test of a part: a blind reader, who receives the text of the part as its only instruction.

A reading costs up to 1.5 million tokens, so it is kept in `reader-results.json`, next to `part.json`, and is valid until
the text of the part changes. The text leaves out what does not change the work: the cells Fonte, Task and Stato, the
delegated points and the page.
"""

import hashlib
import json
from collections.abc import Sequence
from dataclasses import asdict
from datetime import datetime

from activity_models import ModelSetting
from conversation import ConversationError
from judgment_conversations import READER_TITLE, ReaderConversation, Reading
from part_files import ArchitecturePart, InvalidPart, is_text, list_of, object_with, read_json
from part_report import GREEN, MISSING, RED, STALE, PartTest
from part_requirements import PartRequirement
from requirement_file import VERIFICATION_TITLE
from truth_tables import rules_tables

READINGS_FILE = "reader-results.json"
HIDDEN_NAMES = ("change-requests", "change-requests/**", "lessons-learned", "lessons-learned/**", READINGS_FILE)
DIGEST_LENGTH = 16
EMPTY_SECTION = "Nessuno."
READING_FIELDS = {"date": is_text, "session": is_text, "digest": is_text, "blocking": list_of(object_with("question")),
                  "delegated": list_of(is_text)}


# <editor-fold desc="The text">
def judged_text(architecture_part: ArchitecturePart, requirements: dict[str, PartRequirement | None],
                rules_data: dict | None) -> str:
    found_requirements = [requirement for requirement in requirements.values() if requirement]
    # an element can name several requirements of the part
    found_items = dict.fromkeys(item for requirement in found_requirements for item in requirement.verification_items)
    limit_lines = [f"- {limit['point']} {limit['text']}" for limit in architecture_part.part_data["limits"]]
    truth_tables = rules_tables(rules_data)
    tables_text = f"```json\n{json.dumps(truth_tables, ensure_ascii=False)}\n```" if truth_tables else EMPTY_SECTION
    return "\n\n".join([
        f"# {architecture_part.part_data['title']}", "## I requirement",
        *(f"**{requirement.requirement_address}.** {requirement.requirement_text}" for requirement in found_requirements),
        f"## {VERIFICATION_TITLE}", "\n\n".join(found_items),
        "## I limiti", "\n".join(limit_lines) or EMPTY_SECTION,
        "## Le tabelle di verità", tables_text])


def text_digest(digested_text: str) -> str:
    return hashlib.sha256(digested_text.encode("utf-8")).hexdigest()[:DIGEST_LENGTH]


def delegated_digest(architecture_part: ArchitecturePart) -> str:
    return text_digest(json.dumps(architecture_part.part_data["delegated"], ensure_ascii=False))
# </editor-fold>


# <editor-fold desc="The readings">
def is_reading(value: object) -> bool:
    return isinstance(value, dict) and all(is_valid(value.get(name)) for name, is_valid in READING_FIELDS.items())


def past_readings(architecture_part: ArchitecturePart) -> list[dict]:
    readings_path = architecture_part.folder_path / READINGS_FILE
    if not readings_path.exists():
        return []
    readings = read_json(readings_path)
    if not list_of(is_reading)(readings):
        raise InvalidPart(f"{readings_path} is not a list of readings with {', '.join(READING_FIELDS)}")
    return readings


def reader_outcome(readings: list[dict], current_digest: str) -> str:
    if not readings:
        return MISSING
    if readings[-1]["digest"] != current_digest:
        return STALE
    return RED if readings[-1]["blocking"] else GREEN


def is_stuck(readings: list[dict]) -> bool:
    """Whether the last two readings have blocking points, and the last one has no fewer than the one before."""
    return len(readings) > 1 and 0 < len(readings[-2]["blocking"]) <= len(readings[-1]["blocking"])


def reader_test(readings: list[dict], current_digest: str, spent_tokens: int | None) -> PartTest:
    test_outcome = reader_outcome(readings, current_digest)
    last_reading = readings[-1] if readings else {"blocking": [], "delegated": []}
    found_problems = [point["question"] for point in last_reading["blocking"]] if test_outcome == RED else []
    if is_stuck(readings):
        found_problems.append("due letture di fila senza meno punti blocking")
    item_counts = {"readings": len(readings), "blocking": len(last_reading["blocking"]),
                   "delegated": len(last_reading["delegated"])} if readings else {}
    reader_fields = {"blocking": last_reading["blocking"], "delegated": last_reading["delegated"],
                     "isStuck": is_stuck(readings), "digest": current_digest,
                     **({} if spent_tokens is None else {"spentTokens": spent_tokens})}
    return PartTest("blind-reader", "lettore cieco", test_outcome, item_counts, found_problems, reader_fields)


def is_same_reading(architecture_part: ArchitecturePart, last_reading: dict) -> bool:
    """Whether a new reading of the same text would also receive the same delegated points."""
    return last_reading.get("delegatedDigest") == delegated_digest(architecture_part)
# </editor-fold>


# <editor-fold desc="A new reading">
def reading_refusal(architecture_part: ArchitecturePart, mechanical_tests: Sequence[PartTest], reader_state: PartTest,
                    readings: list[dict]) -> str:
    """Why a reader does not start; empty when it can."""
    if red_labels := [part_test.test_label for part_test in mechanical_tests if not part_test.is_passed]:
        return f"the reader does not start while a test is red: {', '.join(red_labels)}"
    # another reading of the same text finds other points, and could become green by chance
    if reader_state.test_outcome == RED and is_same_reading(architecture_part, readings[-1]):
        return "the last reading has blocking points, and neither the text nor the delegated points changed after it"
    return ""


def run_reading(architecture_part: ArchitecturePart, read_text: str, setting: ModelSetting) -> tuple[Reading, int]:
    projects = {project.project_name: str(project.root_path) for project in architecture_part.loom_projects}
    reader = ReaderConversation(architecture_part.vision_project.root_path, projects, READER_TITLE, setting, HIDDEN_NAMES)
    try:
        reading = reader.read_text(read_text, architecture_part.part_data["delegated"])
    except ConversationError as error:
        raise ConversationError(f"the reading {reader.session_id} failed, with {reader.spent_tokens} tokens: {error}") from None
    return reading, reader.spent_tokens


def record_reading(architecture_part: ArchitecturePart, reading: Reading, read_text: str) -> None:
    """Adds the reading to the ones of this moment: the conversation lasts minutes, and another one can have ended."""
    readings_path = architecture_part.folder_path / READINGS_FILE
    new_reading = {
        "date": datetime.now().isoformat(timespec="minutes"), "session": reading.session_id,
        "digest": text_digest(read_text), "delegatedDigest": delegated_digest(architecture_part),
        "blocking": [asdict(blocking_point) for blocking_point in reading.blocking_points],
        "delegated": list(reading.delegated_points)}
    try:
        all_readings = [*past_readings(architecture_part), new_reading]
        readings_path.write_text(json.dumps(all_readings, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    except (OSError, InvalidPart) as error:  # the tokens are spent: the reading must not be lost
        raise ConversationError(f"the reading is not recorded: {error}\n{json.dumps(new_reading, ensure_ascii=False)}") from None

# </editor-fold>
