"""The page of a part: the published version of a live area, or the only `.html` file in the folder of the part.

A live area keeps every version in `v<n>/`, with an HTML file for each section and `version.json`, whose presence
publishes the version.
"""

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path

from vision_points import PAGE_SUFFIX

VERSION_FOLDER = re.compile(r"v([1-9]\d*)")
VERSION_FILE = "version.json"
RULES_ELEMENT = "rules"
SCRIPT_ELEMENT = re.compile(r"<script\b([^>]*)>(.*?)</script\s*>", re.IGNORECASE | re.DOTALL)
DATA_SCRIPT = re.compile(rf"""\btype\s*=\s*["']?application/([\w.+-]+\+)?json\b|\bid\s*=\s*["']?{RULES_ELEMENT}\b""",
                         re.IGNORECASE)
UNSEEN_ELEMENTS = ("script", "style")


class MissingPage(Exception):
    """The part has no page that the test can read: the message says why, for whoever designs it."""


def joined_words(searched_text: str) -> str:
    return " ".join(searched_text.split())


def text_values(json_value: object) -> Iterator[str]:
    """Every text inside a JSON value, without the names of the fields."""
    if isinstance(json_value, str):
        yield json_value
    elif isinstance(json_value, (list, dict)):
        for inner_value in json_value.values() if isinstance(json_value, dict) else json_value:
            yield from text_values(inner_value)


def parsed_json(json_text: str) -> object:
    """The value of a JSON text; None when it is not valid."""
    try:
        return json.loads(json_text)
    except ValueError:
        return None


class PageReader(HTMLParser):
    """Collects the text that a page shows, and the content of the elements with the id of the rules."""

    def __init__(self, page_source: str):
        super().__init__(convert_charrefs=True)
        self.visible_parts: list[str] = []
        self.rules_copies: list[str] = []
        self.unseen_element = ""
        self.rules_tag = ""
        self.rules_depth = 0
        self.feed(page_source)
        self.close()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in UNSEEN_ELEMENTS:
            self.unseen_element = tag
        if self.rules_depth:
            self.rules_depth += tag == self.rules_tag
        elif dict(attrs).get("id") == RULES_ELEMENT:
            self.rules_tag, self.rules_depth = tag, 1
            self.rules_copies.append("")

    def handle_endtag(self, tag: str) -> None:
        if tag == self.unseen_element:
            self.unseen_element = ""
        if self.rules_depth:
            self.rules_depth -= tag == self.rules_tag

    def handle_data(self, data: str) -> None:
        if self.rules_depth:
            self.rules_copies[-1] += data
        if not self.unseen_element:
            self.visible_parts.append(data)


@dataclass(frozen=True)
class PartPage:
    """`searched_texts` leaves out the embedded data, which holds every word, also those that nobody sees."""
    is_single_file: bool
    searched_texts: tuple[str, ...]
    embedded_text: str
    rules_copies: tuple[str, ...]

    def shows(self, searched_words: str) -> bool:
        return any(joined_words(searched_words) in searched_text for searched_text in self.searched_texts)

    def holds(self, searched_words: str) -> bool:
        """Whether the page shows some words, or has them in the data from which it writes its texts."""
        return self.shows(searched_words) or joined_words(searched_words) in self.embedded_text


def page_of_files(html_paths: list[Path], shown_values: list[str], is_single_file: bool) -> PartPage:
    searched_texts, embedded_texts, rules_copies = [joined_words("\n".join(shown_values))], [], []
    for html_path in html_paths:
        page_source = html_path.read_text(encoding="utf-8")
        page_reader = PageReader(page_source)
        # the scripts of a page write its texts too, while a tag can divide a sentence in the source
        page_code = SCRIPT_ELEMENT.sub(lambda script: "" if DATA_SCRIPT.search(script[1]) else script[0], page_source)
        searched_texts += [joined_words(page_code), joined_words("".join(page_reader.visible_parts))]
        embedded_texts += [text for script_attributes, script_text in SCRIPT_ELEMENT.findall(page_source)
                           if DATA_SCRIPT.search(script_attributes) for text in text_values(parsed_json(script_text))]
        rules_copies += page_reader.rules_copies
    return PartPage(is_single_file, tuple(searched_texts), joined_words("\n".join(embedded_texts)), tuple(rules_copies))


def version_sections(version_folder: Path, version_data: object) -> list[Path]:
    """The files of the sections of a version; empty when `version.json` does not publish it."""
    listed_sections = version_data.get("sections") if isinstance(version_data, dict) else None
    if not isinstance(listed_sections, list):
        return []
    file_names = [section.get("file") if isinstance(section, dict) else None for section in listed_sections]
    is_valid = all(isinstance(file_name, str) and file_name == Path(file_name).name and file_name.endswith(PAGE_SUFFIX)
                   and (version_folder / file_name).is_file() for file_name in file_names)
    return [version_folder / file_name for file_name in file_names] if is_valid else []


def published_version(folder_path: Path) -> PartPage | None:
    """The published version with the highest number: one that is not valid is still in preparation."""
    version_folders = [child_path for child_path in folder_path.iterdir() if VERSION_FOLDER.fullmatch(child_path.name)]
    for version_folder in sorted(version_folders, key=lambda path: int(path.name[1:]), reverse=True):
        version_path = version_folder / VERSION_FILE
        version_data = parsed_json(version_path.read_text(encoding="utf-8")) if version_path.is_file() else None
        if section_paths := version_sections(version_folder, version_data):
            return page_of_files(section_paths, list(text_values(version_data)), is_single_file=False)
    return None


def find_page(folder_path: Path) -> PartPage:
    if version_page := published_version(folder_path):
        return version_page
    html_paths = sorted(child_path for child_path in folder_path.iterdir()
                        if child_path.is_file() and child_path.suffix == PAGE_SUFFIX)
    if not html_paths:
        raise MissingPage("la parte non ha una pagina")
    if len(html_paths) > 1:
        raise MissingPage(f"la cartella contiene più di una pagina: {', '.join(path.name for path in html_paths)}")
    return page_of_files(html_paths, [], is_single_file=True)
