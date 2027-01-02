"""The last refusal of the result of a work package: a rejection of an Assessment, or «Non funziona».

The cell Assessment keeps the last fact alone, and after a correction that stopped it holds the reason of the stop. What the
correction had to do is then in the commits of the roadmap.
"""

from collections.abc import Iterator, Sequence

from answer_texts import refusal_details, without_quotes
from assessment_cell import NOT_WORKING, REJECTED_ONCE, REJECTED_TWICE, AssessmentFact, parse_fact
from repository_file import RepositoryFile
from work_package import InvalidWorkPackage, PackageRequirement, named_requirements, open_package

REFUSALS = (REJECTED_ONCE, REJECTED_TWICE, NOT_WORKING)


def last_refusal(roadmap_file: RepositoryFile, package_number: str) -> AssessmentFact | None:
    """None when neither the roadmap nor its commits hold one."""
    return next((fact for roadmap_text in roadmap_versions(roadmap_file)
                 if (fact := readable_fact(roadmap_text, package_number)) and fact.outcome in REFUSALS), None)


def roadmap_versions(roadmap_file: RepositoryFile) -> Iterator[str]:
    """The text of now, and the one of every commit that changed a refusal, from the last."""
    yield roadmap_file.original_text
    commit_ids = roadmap_file.run_checked_git("log", "--format=%H", f"-G{'|'.join(REFUSALS)}", "--", roadmap_file.relative_path)
    for commit_id in commit_ids.split():
        shown = roadmap_file.run_git("show", f"{commit_id}:./{roadmap_file.relative_path}")
        yield shown.stdout.decode("utf-8", "replace") if shown.returncode == 0 else ""


def readable_fact(roadmap_text: str, package_number: str) -> AssessmentFact | None:
    try:
        return parse_fact(open_package(roadmap_text, package_number).assessment_text)
    except InvalidWorkPackage:  # an earlier version can have another form, or not have the record
        return None


def refused_requirements(refusal: AssessmentFact, requirements: Sequence[PackageRequirement], roadmap_project: str
                         ) -> list[PackageRequirement]:
    """The requirements that the refusal names; none when the human has refused the result with words alone."""
    named_ids, ranged_ids = named_requirements(without_quotes(refusal_details(refusal)), roadmap_project)
    refused_ids = {(project_id, f"R{number}") for project_id, number in named_ids | ranged_ids}
    return [requirement for requirement in requirements
            if (requirement.project_id, requirement.requirement_id) in refused_ids]
