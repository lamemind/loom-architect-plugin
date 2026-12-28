"""The theme of an entry of the architecture and the moment in which the decision of the human is needed.

The theme is a feature, `<project>/<file of architecture/requirements/ without its extension>`, or `none`. The moment
`before-launch` names open work packages of a roadmap, `<project of the roadmap>/<number of the work package>`. The
contract of the triage says how a conversation assigns them. They are written once, with the proposal, and nothing
updates them.
"""

from dataclasses import dataclass
from pathlib import Path

from work_package import REQUIREMENTS_FOLDER, ROADMAP_PATH, open_package_numbers

NO_THEME = "none"
BEFORE_LAUNCH = "before-launch"
KNOWN_MOMENTS = ("now", BEFORE_LAUNCH, "next-work", "human-choice")
THEME_FIELD = "triage-theme"
MOMENT_FIELD = "triage-when"


@dataclass(frozen=True)
class DecisionTiming:
    theme: str
    moment: str
    open_packages: tuple[str, ...]

    @property
    def moment_text(self) -> str:
        return f"{self.moment} {', '.join(self.open_packages)}".rstrip()

    def front_matter_fields(self) -> dict[str, str]:
        return {THEME_FIELD: self.theme, MOMENT_FIELD: self.moment_text}


def known_themes(projects: dict[str, str]) -> list[str]:
    """Every feature of the projects of the registry, and `none`."""
    return [NO_THEME, *(
        f"{project_id}/{file_path.stem}" for project_id, project_root in projects.items()
        for file_path in sorted((Path(project_root) / REQUIREMENTS_FOLDER).glob("*.md"))
    )]


def open_packages_of_roadmaps(projects: dict[str, str]) -> dict[Path, list[str]]:
    """The names of the open work packages of every roadmap; a project without a readable roadmap has none."""
    found_packages = {}
    for project_id, project_root in projects.items():
        roadmap_path = Path(project_root) / ROADMAP_PATH
        try:
            package_numbers = open_package_numbers(roadmap_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        found_packages[roadmap_path] = [f"{project_id}/{package_number}" for package_number in package_numbers]
    return found_packages


def known_open_packages(projects: dict[str, str]) -> list[str]:
    return [package_name for package_names in open_packages_of_roadmaps(projects).values()
            for package_name in package_names]


def timing_refusal(timing: DecisionTiming, projects: dict[str, str]) -> str:
    """Why the values cannot be written, read against the files as they are now; empty when they can."""
    reasons = []
    if timing.theme not in known_themes(projects):
        reasons.append(f"the theme «{timing.theme}» is neither `{NO_THEME}` nor <project>/<feature>, with a file in "
                       f"{REQUIREMENTS_FOLDER}/ of a project of the registry")
    if timing.moment not in KNOWN_MOMENTS:
        reasons.append(f"the moment «{timing.moment}» is not one of {', '.join(KNOWN_MOMENTS)}")
    elif timing.moment == BEFORE_LAUNCH and not timing.open_packages:
        reasons.append(f"{BEFORE_LAUNCH} names no open work package")
    elif timing.moment != BEFORE_LAUNCH and timing.open_packages:
        reasons.append(f"only {BEFORE_LAUNCH} names open work packages, and the moment is {timing.moment}")
    known_packages = known_open_packages(projects)
    unknown_packages = [package_name for package_name in timing.open_packages if package_name not in known_packages]
    if unknown_packages:
        reasons.append(f"not among the open work packages of a roadmap: {', '.join(unknown_packages)}")
    return "; ".join(reasons)
