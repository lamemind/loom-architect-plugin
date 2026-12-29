"""The second test of a part: its states and conditions, as the truth tables of `rules.json`.

A table holds the facts with their values, the rows, i.e. the conditions with an outcome, the outcomes with the name that
the texts use, and the outcomes that some conditions forbid.
"""

import itertools
import json
from collections.abc import Iterator

from part_files import ArchitecturePart, InvalidPart, is_text, list_of, read_json
from part_report import NOT_PLANNED, PartTest, mechanical_test

RULES_FILE = "rules.json"
TABLES_FIELD = "tables"
TABLES_TEST = ("truth-tables", "tabelle di verità")


# <editor-fold desc="The file">
def is_fact_value(value: object) -> bool:
    return isinstance(value, (str, int, float, bool))


def is_condition(value: object) -> bool:
    return isinstance(value, dict) and all(
        is_fact_value(expected) or bool(expected) and list_of(is_fact_value)(expected) for expected in value.values())


def is_facts(value: object) -> bool:
    return isinstance(value, dict) and bool(value) and all(
        bool(fact_values) and list_of(is_fact_value)(fact_values) for fact_values in value.values())


def is_row(value: object) -> bool:
    return isinstance(value, dict) and is_condition(value.get("when")) and is_text(value.get("outcome"))


def is_ban(value: object) -> bool:
    return (isinstance(value, dict) and is_condition(value.get("when")) and bool(value.get("outcomes"))
            and list_of(is_text)(value["outcomes"]))


def is_labels(value: object) -> bool:
    return isinstance(value, dict) and bool(value) and all(map(is_text, value.values()))


TABLE_FIELDS = {
    "id": is_text, "facts": is_facts, "labels": is_labels, "rows": lambda value: bool(value) and list_of(is_row)(value),
    "never": lambda value: value is None or list_of(is_ban)(value),
}


def read_rules(architecture_part: ArchitecturePart) -> dict | None:
    """The content of `rules.json`; None for a part without states and conditions."""
    rules_path = architecture_part.folder_path / RULES_FILE
    if not rules_path.exists():
        return None
    rules_data = read_json(rules_path)
    truth_tables = rules_data.get(TABLES_FIELD) if isinstance(rules_data, dict) else None
    if not truth_tables or not list_of(lambda value: isinstance(value, dict))(truth_tables):
        raise InvalidPart(f"{rules_path}: `{TABLES_FIELD}` is not a list of tables")
    faults = [f"table {table_number}: `{field_name}` is missing or malformed"
              for table_number, truth_table in enumerate(truth_tables, start=1)
              for field_name, is_valid in TABLE_FIELDS.items() if not is_valid(truth_table.get(field_name))]
    if faults:
        raise InvalidPart(f"{rules_path}: {'; '.join(faults)}")
    return rules_data


def rules_tables(rules_data: dict | None) -> list[dict]:
    return rules_data[TABLES_FIELD] if rules_data else []


def outcome_names(truth_tables: list[dict]) -> list[str]:
    """The name of every outcome in the texts."""
    return list(dict.fromkeys(label for truth_table in truth_tables for label in truth_table["labels"].values()))
# </editor-fold>


def table_combinations(truth_table: dict) -> Iterator[dict]:
    fact_names = list(truth_table["facts"])
    return (dict(zip(fact_names, fact_values)) for fact_values in itertools.product(*truth_table["facts"].values()))


def describes(condition: dict, combination: dict) -> bool:
    return all(
        fact_name in combination
        and combination[fact_name] in (expected if isinstance(expected, list) else [expected])
        for fact_name, expected in condition.items())


def condition_text(facts: dict) -> str:
    return ", ".join(f"{fact_name}={json.dumps(value, ensure_ascii=False)}" for fact_name, value in facts.items())


def table_problems(truth_table: dict) -> list[str]:
    rows, bans, labels = truth_table["rows"], truth_table.get("never") or [], truth_table["labels"]
    found_problems, used_rows, used_bans, reached_outcomes = [], set(), set(), set()
    for combination in table_combinations(truth_table):
        row_indexes = [index for index, row in enumerate(rows) if describes(row["when"], combination)]
        ban_indexes = [index for index, ban in enumerate(bans) if describes(ban["when"], combination)]
        outcomes = list(dict.fromkeys(rows[index]["outcome"] for index in row_indexes))
        used_rows.update(row_indexes)
        used_bans.update(ban_indexes)
        reached_outcomes.update(outcomes)
        if not outcomes:
            found_problems.append(f"combinazione senza esito: {condition_text(combination)}")
        if len(outcomes) > 1:
            found_problems.append(f"combinazione con più esiti ({', '.join(outcomes)}): {condition_text(combination)}")
        found_problems += [f"esito vietato ({outcome}): {condition_text(combination)}" for outcome in outcomes
                           if any(outcome in bans[index]["outcomes"] for index in ban_indexes)]
    named_outcomes = dict.fromkeys([*labels, *(row["outcome"] for row in rows),
                                    *(outcome for ban in bans for outcome in ban["outcomes"])])
    found_problems += [
        *(f"riga che non descrive nessuna combinazione: {condition_text(row['when'])}"
          for index, row in enumerate(rows) if index not in used_rows),
        *(f"divieto che non descrive nessuna combinazione: {condition_text(ban['when'])}"
          for index, ban in enumerate(bans) if index not in used_bans),
        *(f"esito mai raggiunto: {outcome}" for outcome in named_outcomes if outcome not in reached_outcomes),
        *(f"esito senza un nome in `labels`: {outcome}" for outcome in named_outcomes if outcome not in labels),
    ]
    return [f"{truth_table['id']}: {problem}" for problem in found_problems]


def truth_tables_test(rules_data: dict | None) -> PartTest:
    if rules_data is None:
        return PartTest(*TABLES_TEST, NOT_PLANNED, {}, [])
    truth_tables = rules_tables(rules_data)
    item_counts = {"tables": len(truth_tables),
                   "combinations": sum(1 for truth_table in truth_tables for _ in table_combinations(truth_table))}
    return mechanical_test(*TABLES_TEST, item_counts,
                           [problem for truth_table in truth_tables for problem in table_problems(truth_table)])
