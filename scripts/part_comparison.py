"""The third test of a part: the page, the requirements and the Definition Document name the same things."""

import json
import re

from part_files import ArchitecturePart
from part_page import MissingPage, PartPage, find_page, joined_words
from part_report import PartTest, mechanical_test
from part_requirements import PartRequirement, names_requirement, text_items
from truth_tables import RULES_FILE, outcome_names, rules_tables

DEFINITIONS_FOLDER = "architecture/architecture-definition-documents"
MARKDOWN_MARKS = re.compile(r"[`*]")


def missing_words(architecture_part: ArchitecturePart, requirements: dict[str, PartRequirement | None],
                  outcomes: list[str]) -> list[str]:
    """The words that the text of the requirements does not hold."""
    requirement_text = "\n".join(requirement.requirement_text for requirement in requirements.values() if requirement)
    searched_texts = [joined_words(requirement_text), joined_words(MARKDOWN_MARKS.sub("", requirement_text))]
    return [f"il testo dei requirement non contiene «{words}»"
            for words in dict.fromkeys([*architecture_part.part_data["terms"], *outcomes])
            if not any(joined_words(words) in searched_text for searched_text in searched_texts)]


def definition_problems(architecture_part: ArchitecturePart, requirements: dict[str, PartRequirement | None]) -> list[str]:
    vision_project = architecture_part.vision_project
    document_name = architecture_part.vision_id.replace("AV", "ADD")
    document_paths = sorted((vision_project.root_path / DEFINITIONS_FOLDER).glob(f"{document_name}-*.md"))
    if not document_paths:
        return [f"il Definition Document {document_name} non esiste"]
    document_items = [item_text for document_path in document_paths
                      for item_text in text_items(document_path.read_text(encoding="utf-8"))]
    return [f"il Definition Document non nomina {address}" for address in requirements
            if not any(names_requirement(item_text, vision_project.project_name, address) for item_text in document_items)]


def is_same_json(copied_text: str, file_data: dict | None) -> bool:
    try:
        return json.loads(copied_text) == file_data
    except ValueError:
        return False


def page_problems(architecture_part: ArchitecturePart, found_page: PartPage, rules_data: dict | None) -> list[str]:
    part_data = architecture_part.part_data
    # a page with a copy of the rules shows the outcomes from it
    shown_outcomes = [] if found_page.rules_copies else outcome_names(rules_tables(rules_data))
    held_words = [part_data["budget"], part_data["margin"], part_data["record"]["title"]] if found_page.is_single_file else []
    return [
        *(f"la pagina non contiene «{words}»" for words in dict.fromkeys([*part_data["terms"], *shown_outcomes])
          if not found_page.shows(words)),
        *(f"la pagina non contiene «{words}»" for words in dict.fromkeys(held_words) if not found_page.holds(words)),
        *(f"le regole nella pagina non sono quelle di {RULES_FILE}" for copied_text in found_page.rules_copies
          if not is_same_json(copied_text, rules_data)),
    ]


def comparison_test(architecture_part: ArchitecturePart, requirements: dict[str, PartRequirement | None],
                    rules_data: dict | None) -> PartTest:
    outcomes = outcome_names(rules_tables(rules_data))
    found_problems = missing_words(architecture_part, requirements, outcomes)
    if architecture_part.part_data["hasPage"]:
        try:
            found_problems += page_problems(architecture_part, find_page(architecture_part.folder_path), rules_data)
        except MissingPage as error:
            found_problems.append(str(error))
    elif rules_data is not None:
        found_problems.append(f"la parte ha {RULES_FILE}, cioè stati o condizioni, e non ha una pagina")
    found_problems += definition_problems(architecture_part, requirements)
    item_counts = {"terms": len(architecture_part.part_data["terms"]), "outcomes": len(outcomes),
                   "requirements": len(requirements)}
    return mechanical_test("comparison", "confronto", item_counts, found_problems)
