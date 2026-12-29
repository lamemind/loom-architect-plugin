"""The outcome of every test of a part, as check-part.py prints it for a human and for a program."""

from dataclasses import dataclass, field

GREEN = "green"
RED = "red"
NOT_PLANNED = "not-planned"
MISSING = "missing"
STALE = "stale"
OUTCOME_LABELS = {GREEN: "verde", RED: "rosso", NOT_PLANNED: "non previsto", MISSING: "da eseguire", STALE: "da ripetere"}
PASSING_OUTCOMES = (GREEN, NOT_PLANNED)
COUNT_LABELS = {
    "points": "punti", "openPoints": "aperti", "limits": "limiti", "requirements": "requirement", "tables": "tabelle",
    "combinations": "combinazioni", "terms": "parole", "outcomes": "esiti", "readings": "letture", "blocking": "blocking",
    "delegated": "delegati",
}
OUTCOME_WIDTH = max(map(len, OUTCOME_LABELS.values())) + 1


@dataclass(frozen=True)
class PartTest:
    test_id: str
    test_label: str
    test_outcome: str
    item_counts: dict[str, int]
    found_problems: list[str]
    reader_fields: dict = field(default_factory=dict)

    @property
    def is_passed(self) -> bool:
        return self.test_outcome in PASSING_OUTCOMES

    def output_fields(self) -> dict:
        return {"id": self.test_id, "label": self.test_label, "outcome": self.test_outcome,
                "outcomeLabel": OUTCOME_LABELS[self.test_outcome], "counts": self.item_counts,
                "problems": self.found_problems, **self.reader_fields}

    def output_text(self) -> str:
        count_texts = [f"{COUNT_LABELS[count_name]} {count}" for count_name, count in self.item_counts.items()]
        heading_line = f"{OUTCOME_LABELS[self.test_outcome]:<{OUTCOME_WIDTH}}{self.test_label}"
        return "\n".join([f"{heading_line}: {', '.join(count_texts)}" if count_texts else heading_line,
                          *(f"{'':<{OUTCOME_WIDTH}}- {problem}" for problem in self.found_problems)])


def mechanical_test(test_id: str, test_label: str, item_counts: dict[str, int], found_problems: list[str]) -> PartTest:
    return PartTest(test_id, test_label, RED if found_problems else GREEN, item_counts, found_problems)
