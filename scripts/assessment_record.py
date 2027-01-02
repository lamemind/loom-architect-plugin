"""What an Assessment writes: the state of every requirement, the change requests on the violated rules, and the last fact of
the cell Assessment.

Every project receives one commit with its push, and the project of the roadmap is the last. Until that commit the work is
still to assess, so a writing that stopped halfway is repeated, and changes only what is missing.
"""

import os
from dataclasses import dataclass, field
from pathlib import Path

from assessed_work import AssessedWork, is_to_assess, read_record, read_work
from assessment_cell import FAILED_ONCE, PASSED, STOPPED_ASSESSMENT, STOPPED_CORRECTION, current_fact, with_fact
from assessment_outcome import AssessmentOutcome
from assessment_report import AssessedRequirement
from assessment_texts import assessment_message, fact_text, failure_text, requirement_state
from joint_commits import hook_refusal
from package_states import ASSESSING, CORRECTING, OpenRecord
from planned_changes import PlannedChanges
from project_commits import commit_project_changes, push_failure
from record_history import next_rejection
from repository_file import GitFolder
from requirement_file import STATE_COLUMN, with_cells
from violation_request import ViolatedRule, violated_rules
from work_package import ROADMAP_PATH, InvalidWorkPackage


class WorkChanged(Exception):
    """The tasks or the requirements are no longer those that the Assessment has proved."""


@dataclass
class WritingReport:
    outcome: str = ""
    change_requests: list[str] = field(default_factory=list)
    push_failures: list[str] = field(default_factory=list)


class AssessmentRecord:
    def __init__(self, package_name: str, projects: dict[str, str]):
        self.package_name = package_name
        self.projects = projects
        self.project_roots = {project_id: Path(project_root).resolve() for project_id, project_root in projects.items()}

    # <editor-fold desc="The changes">
    def plan_report(self, work: AssessedWork, saved_outcome: AssessmentOutcome) -> tuple[PlannedChanges, WritingReport]:
        """InvalidRequest when another session does not commit in time its change of a file to write."""
        report = saved_outcome.report
        planned_changes = PlannedChanges(self.project_roots)
        outcome = next_rejection(GitFolder(work.roadmap_root), work.record.package_number) if report.is_rejected else PASSED
        writing_report = WritingReport(outcome)
        assessed_by_name = {assessed.requirement: assessed for assessed in report.requirements}
        for requirement in work.requirements:
            project_root = self.project_roots[requirement.place.project_id]
            self.edit_state(planned_changes, requirement.place.project_id,
                            requirement.place.file_path.relative_to(project_root).as_posix(),
                            requirement.place.requirement_id, assessed_by_name[requirement.name], saved_outcome)
        for violated_rule in violated_rules(work.package_name, work.record.title, saved_outcome.session, report.violations):
            self.edit_change_request(planned_changes, violated_rule, writing_report)
        self.edit_fact(planned_changes, work.record, outcome, fact_text(report))
        return planned_changes, writing_report

    @staticmethod
    def edit_state(planned_changes: PlannedChanges, project_id: str, relative_path: str, requirement_id: str,
                   assessed: AssessedRequirement, saved_outcome: AssessmentOutcome) -> None:
        state_text = requirement_state(assessed, saved_outcome.assessment_day, saved_outcome.is_quoting)
        planned_changes.edit(project_id, relative_path,
                             lambda file_text: with_cells(file_text, requirement_id, {STATE_COLUMN: state_text}))

    def edit_change_request(self, planned_changes: PlannedChanges, violated_rule: ViolatedRule,
                            writing_report: WritingReport) -> None:
        project_root = self.project_roots[violated_rule.project_id]
        if violated_rule.is_reported(project_root):
            return
        shown_path = Path(os.path.relpath(violated_rule.rule_path, project_root)).as_posix()
        planned_changes.edit(violated_rule.project_id, violated_rule.request_path,
                             lambda _: violated_rule.request_text(shown_path))
        writing_report.change_requests.append(f"{violated_rule.project_id}/{violated_rule.request_path}")

    @staticmethod
    def edit_fact(planned_changes: PlannedChanges, record: OpenRecord, outcome: str, text_of_fact: str) -> None:
        new_fact = current_fact(outcome, record.record_tasks.names, text_of_fact)
        planned_changes.edit(record.roadmap_project, str(ROADMAP_PATH),
                             lambda roadmap_text: with_fact(roadmap_text, record.package_number, new_fact))
    # </editor-fold>

    def form_refusal(self, work: AssessedWork, saved_outcome: AssessmentOutcome) -> str:
        """What the hooks of the projects would say of the texts, else ''. Nothing is written."""
        planned_changes, _ = self.plan_report(work, saved_outcome)
        change_groups = map(planned_changes.changes_of, planned_changes.project_ids(work.record.roadmap_project))
        return hook_refusal(list(filter(None, change_groups)))

    def write_report(self, saved_outcome: AssessmentOutcome) -> WritingReport:
        """WorkChanged when the report no longer concerns the work of now."""
        work = self.unchanged_work(saved_outcome)
        planned_changes, writing_report = self.plan_report(work, saved_outcome)
        self.commit_projects(planned_changes, work.record, writing_report)
        return writing_report

    def unchanged_work(self, saved_outcome: AssessmentOutcome) -> AssessedWork:
        try:
            record = read_record(self.package_name, self.projects)
            if not is_to_assess(record):
                raise WorkChanged(f"its state is {record.state}")
            work = read_work(record, self.projects)
        except InvalidWorkPackage as error:
            raise WorkChanged(str(error)) from None
        if not saved_outcome.concerns(record.record_tasks.names, work.requirements_digest):
            raise WorkChanged("its tasks or its requirements are others")
        return work

    def write_failure(self, failure_reason: str) -> WritingReport:
        """The fact of a job that gave no outcome: the first one is repeated, and after the second the human decides.
        WorkChanged when the work is no longer to assess."""
        record = self.record_in(ASSESSING)
        is_second = record.is_fact_current and record.fact.outcome == FAILED_ONCE
        outcome = STOPPED_ASSESSMENT if is_second else FAILED_ONCE
        return self.write_fact(record, outcome, failure_text(outcome, failure_reason))

    def write_stopped_correction(self, stop_text: str) -> WritingReport:
        """The fact of a correction that goes on only with the human. WorkChanged when the work is no longer to correct."""
        return self.write_fact(self.record_in(CORRECTING), STOPPED_CORRECTION, stop_text)

    def record_in(self, expected_state: str) -> OpenRecord:
        try:
            record = read_record(self.package_name, self.projects)
        except InvalidWorkPackage as error:
            raise WorkChanged(str(error)) from None
        if record.state != expected_state:
            raise WorkChanged(f"its state is {record.state}")
        return record

    def write_fact(self, record: OpenRecord, outcome: str, text_of_fact: str) -> WritingReport:
        writing_report = WritingReport(outcome)
        planned_changes = PlannedChanges(self.project_roots)
        self.edit_fact(planned_changes, record, outcome, text_of_fact)
        self.commit_projects(planned_changes, record, writing_report)
        return writing_report

    @staticmethod
    def commit_projects(planned_changes: PlannedChanges, record: OpenRecord, writing_report: WritingReport) -> None:
        commit_message = assessment_message(writing_report.outcome, record.package_number, record.roadmap_project)
        for project_id in planned_changes.project_ids(record.roadmap_project):
            if file_changes := planned_changes.changes_of(project_id):
                print(f"commit {commit_project_changes(file_changes, commit_message)} of {project_id}")
            if failure_reason := push_failure(planned_changes.files_of(project_id)):
                writing_report.push_failures.append(f"{project_id}: {failure_reason}")
