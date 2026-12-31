"""A Python program of another installed plugin, which a command receives as an option: this plugin never names one.

The address is `<plugin>@<marketplace>:<path of the program in the plugin>`. The folder of the installed version is looked
up at every use, because an update of the plugin changes it while a job waits.
"""

import json
import re
from dataclasses import dataclass
from pathlib import Path

from shared_project import CLAUDE_FOLDER

INSTALLED_PLUGINS_PATH = CLAUDE_FOLDER / "plugins" / "installed_plugins.json"
PROGRAM_ADDRESS = re.compile(r"([\w.-]+@[\w.-]+):([\w.-]+(?:/[\w.-]+)*)")
USER_SCOPE = "user"


class MissingProgram(Exception):
    """The program is not installed, or its address has another form."""


@dataclass(frozen=True)
class InstalledProgram:
    program_address: str

    def address_parts(self) -> tuple[str, str]:
        address_match = PROGRAM_ADDRESS.fullmatch(self.program_address)
        if address_match is None or ".." in Path(address_match[2]).parts:
            raise MissingProgram(f"not <plugin>@<marketplace>:<path in the plugin>: {self.program_address}")
        return address_match[1], address_match[2]

    def plugin_root(self) -> Path:
        plugin_name, _ = self.address_parts()
        try:
            installations = json.loads(INSTALLED_PLUGINS_PATH.read_text(encoding="utf-8"))["plugins"][plugin_name]
            install_path = next(found["installPath"] for found in installations if found["scope"] == USER_SCOPE)
        except (OSError, ValueError, KeyError, TypeError, StopIteration):
            raise MissingProgram(f"the plugin {plugin_name} is not installed for the user") from None
        return Path(install_path)

    def program_path(self) -> Path:
        _, relative_path = self.address_parts()
        found_path = self.plugin_root() / relative_path
        if not found_path.is_file():
            raise MissingProgram(f"the installed version has no such program: {found_path}")
        return found_path
