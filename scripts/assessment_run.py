"""One job that assesses a concluded work: the conversation, the check of its report, and what the report leaves in the files.

An Assessment is long and expensive, so its report is saved before anything is written in the projects. When another session
holds one of the files, the report stays in the folder of the execution, and the next job writes it.
"""

import tempfile
from collections.abc import Sequence
from pathlib import Path

from activity_models import activity_setting
from assessed_work import AssessedWork, is_to_assess, read_record, read_work
from assessment_agent import AssessmentAgent
from assessment_outcome import (
    CHANGED_OUTCOME, INTERRUPTED_OUTCOME, SKIPPED_OUTCOME, UNWRITTEN_OUTCOME, AssessmentOutcome, read_outcome,
)
from assessment_record import AssessmentRecord, WorkChanged, WritingReport
from assessment_report import MISSING, OUTSIDE, PROVED, TO_TRY, AssessmentReport, ReportLimits, report_faults
from assessment_texts import printed_report
from conversation import ConversationError
from job_processes import time_limit
from job_queue import write_spent_tokens
from judgment_conversations import single_line
from record_history import repetition_words
from repository_file import FormRefused, GitFolder, InvalidRequest, RequestChanged
from tree_snapshot import TreeSnapshot
from work_package import InvalidWorkPackage

ASSESSMENT_ACTIVITY = "work-assessment"
JOB_TIMEOUT_SECONDS = 3 * 3600
# What follows the proofs can correct the texts, and wait for the commits of another session.
CONVERSATION_LIMIT_SECONDS = JOB_TIMEOUT_SECONDS - 1800
FORM_LIMIT_SECONDS = 900
MAX_FORM_CORRECTIONS = 2
MAX_REASON_LENGTH = 600
MAX_LISTED_PATHS = 20
WRITING_FAULTS = (FormRefused, InvalidRequest, RequestChanged, OSError)
JOB_FAULTS = (ConversationError, InvalidWorkPackage, *WRITING_FAULTS)


class AssessmentFailed(Exception):
    """The conversation gave no usable report. The message says why."""


class AssessmentRun:
    """`previous_run` is the folder of an earlier job on the same work, whose report this one writes when it still holds."""

    def __init__(self, package_name: str, projects: dict[str, str], user_file: Path | None, run_folder: Path,
                 previous_run: Path | None):
        self.package_name = package_name
        self.projects = projects
        self.user_file = user_file
        self.run_folder = run_folder
        self.previous_outcome = read_outcome(previous_run) if previous_run else None
        self.record = AssessmentRecord(package_name, projects)
        self.outcome = AssessmentOutcome(package_name)
        self.changed_paths: Sequence[Path] = ()

    def execute(self) -> str:
        """Works, and returns the last line of the output. A fault is recorded as a failed Assessment and raised again."""
        self.outcome.save(self.run_folder)
        try:
            record = read_record(self.package_name, self.projects)
        except InvalidWorkPackage as error:
            return self.conclude(SKIPPED_OUTCOME, str(error))
        if not is_to_assess(record):
            return self.conclude(SKIPPED_OUTCOME, f"its state is {record.state}")
        try:
            self.obtain_report(read_work(record, self.projects))
        except AssessmentFailed as error:
            return self.conclude_failure(str(error))
        except JOB_FAULTS as error:
            print(self.conclude_failure(str(error)))
            raise
        except SystemExit:
            self.conclude(INTERRUPTED_OUTCOME, "a signal stopped the job")
            raise
        return self.write_report()

    # <editor-fold desc="The report">
    def obtain_report(self, work: AssessedWork) -> None:
        """Leaves in the outcome a report that can be written."""
        tasks, requirements_digest = work.record.record_tasks.names, work.requirements_digest
        if (self.previous_outcome and self.previous_outcome.report
                and self.previous_outcome.concerns(tasks, requirements_digest)):
            self.outcome = self.previous_outcome
            self.outcome.save(self.run_folder)
            print(f"the report of the conversation {self.outcome.session} was not written yet")
            return
        self.outcome.tasks, self.outcome.requirements_digest = tasks, requirements_digest
        with tempfile.TemporaryDirectory(prefix="assessment-", ignore_cleanup_errors=True) as proof_folder:
            agent = AssessmentAgent(work, Path(proof_folder), activity_setting(ASSESSMENT_ACTIVITY, self.user_file))
            self.outcome.session = agent.session_id
            self.outcome.save(self.run_folder)
            print(f"conversation {agent.session_id}  {agent.setting.model} {agent.setting.effort}")
            tree_snapshot = TreeSnapshot(work.project_roots.values())
            try:
                with time_limit(CONVERSATION_LIMIT_SECONDS, AssessmentFailed):
                    checked_report = self.checked_report(work, agent)
                self.save_report(checked_report)
                self.read_changed_paths(tree_snapshot)
                self.accept_form(work, agent)
            finally:
                write_spent_tokens(str(self.run_folder), agent.spent_tokens)
        print(printed_report(self.outcome.report))

    def save_report(self, report: AssessmentReport) -> None:
        self.outcome.report = report
        self.outcome.save(self.run_folder)

    def read_changed_paths(self, tree_snapshot: TreeSnapshot) -> None:
        try:
            self.changed_paths = tree_snapshot.changed_paths()
        except WRITING_FAULTS as error:  # the report is valid in any case
            print(f"the files changed meanwhile are not known: {error}")

    @staticmethod
    def checked_report(work: AssessedWork, agent: AssessmentAgent) -> AssessmentReport:
        """The report, which the conversation can complete once."""
        limits = ReportLimits([requirement.name for requirement in work.requirements], work.quotable_texts(),
                              list(map(str, work.rule_paths())), list(work.project_roots))
        human_words = repetition_words(GitFolder(work.roadmap_root), work.record.package_number)
        agent.prove_requirements(human_words)
        report = agent.request_report()
        if faults := report_faults(report, limits):
            fault_lines = "\n".join(f"- {fault_text}" for fault_text in faults)
            print(f"back to the conversation:\n{fault_lines}")
            agent.complete_proofs(fault_lines)
            report = agent.request_report()
            if faults := report_faults(report, limits):
                raise AssessmentFailed(f"l'oggetto della conversazione è ancora incompleto: {'; '.join(faults)}")
        return report

    def accept_form(self, work: AssessedWork, agent: AssessmentAgent) -> None:
        """Lets the conversation correct the texts that a hook refuses. After the last correction, or when the conversation
        does not answer, its words are written as a quotation: the results are not lost for their form."""
        try:
            with time_limit(FORM_LIMIT_SECONDS, AssessmentFailed):
                for _ in range(MAX_FORM_CORRECTIONS):
                    refusal_text = self.record.form_refusal(work, self.outcome)
                    if not refusal_text:
                        return
                    print(f"texts refused:\n{refusal_text}")
                    self.save_report(self.outcome.report.with_texts_of(agent.correct_form(refusal_text)))
                self.outcome.is_quoting = bool(self.record.form_refusal(work, self.outcome))
        except (ConversationError, AssessmentFailed) as error:
            print(f"the texts are not corrected: {error}")
            self.outcome.is_quoting = True
        except WRITING_FAULTS as error:  # the writing finds it again, and keeps the report
            print(f"the texts are not checked: {error}")
        self.outcome.save(self.run_folder)
    # </editor-fold>

    # <editor-fold desc="The outcome">
    def write_report(self) -> str:
        try:
            writing_report = self.record.write_report(self.outcome)
        except WorkChanged as error:
            return self.conclude(CHANGED_OUTCOME, str(error))
        except WRITING_FAULTS as error:
            return self.conclude(UNWRITTEN_OUTCOME, str(error))
        report = self.outcome.report
        result_counts = [f"{label}: {len(report.with_outcome(result))}" for label, result in (
            ("satisfied", PROVED), ("to try", TO_TRY), ("partial", OUTSIDE))]
        rejected_names = [assessed.requirement for assessed in report.with_outcome(MISSING)]
        return self.conclude(writing_report.outcome, "", "  ".join(
            [*result_counts, f"rejected: {', '.join(rejected_names) or '-'}", *writing_notes(writing_report)]))

    def conclude_failure(self, failure_reason: str) -> str:
        """Without the fact in the cell, nothing but the execution says that the Assessment has failed."""
        failure_reason = single_line(failure_reason)[:MAX_REASON_LENGTH]
        try:
            writing_report = self.record.write_failure(failure_reason)
        except (WorkChanged, *WRITING_FAULTS) as error:
            return self.conclude(UNWRITTEN_OUTCOME, f"{failure_reason}. The failure is not in the roadmap: {error}")
        return self.conclude(writing_report.outcome, failure_reason, "  ".join(writing_notes(writing_report)))

    def conclude(self, outcome: str, reason: str, details: str = "") -> str:
        self.outcome.outcome = outcome
        self.outcome.reason = single_line(reason)
        self.outcome.save(self.run_folder)
        return "  ".join(filter(None, (f"{outcome}  {self.package_name}", self.outcome.reason, details, self.changed_note())))

    def changed_note(self) -> str:
        if not self.changed_paths:
            return ""
        listed_paths = ", ".join(map(str, self.changed_paths[:MAX_LISTED_PATHS]))
        hidden_count = len(self.changed_paths) - MAX_LISTED_PATHS
        return (f"changed meanwhile, also by other sessions: {listed_paths}"
                f"{f' and {hidden_count} more' if hidden_count > 0 else ''}")
    # </editor-fold>


def writing_notes(writing_report: WritingReport) -> list[str]:
    change_requests, push_failures = writing_report.change_requests, writing_report.push_failures
    return [*([f"change requests: {', '.join(change_requests)}"] if change_requests else []),
            *([f"not pushed: {'; '.join(push_failures)}"] if push_failures else [])]
