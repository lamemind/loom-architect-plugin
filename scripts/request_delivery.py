"""The work on one approved Request: what the conversation receives, what it leaves, and which step comes next.

Until the closure nothing here changes a file of the architecture. Whatever ends the work before the delivery, a signal
too, undoes the changes that the conversation has not committed: half a work would make the tests of the others red.
"""

import signal
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

from activity_models import activity_setting
from approved_request import ApprovalLost, ApprovedRequest
from change_request import REQUESTS_FOLDER
from delivery_check import CheckedDelivery, DeliveryCheck
from delivery_conversation import (
    BlockingQuestion, DeliveryConversation, DeliveryReport, EarlierWork, WorkAssignment, WorkReport,
)
from delivery_progress import DeliveryProgress
from delivery_record import DeliveryRecord
from own_changes import OwnChanges
from repository_file import InvalidRequest
from withdrawal_section import WithdrawalBlock
from work_request import ARCHITECTURE_FOLDER
from work_tree import WorkTree

DELIVERY_ACTIVITY = "request-delivery"
# The job lasts at most two hours, and what follows the work can wait for the commits of another session.
WORK_LIMIT_SECONDS = 6000
MAX_FORM_CORRECTIONS = 2


class WorkFailed(Exception):
    """The work is not delivered, and another job can try again. The message says why."""


class WorkStopped(Exception):
    """The Request is not small, or its delivery is up to the human: the approval no longer holds."""

    def __init__(self, reason: str, blocking_points: Sequence[BlockingQuestion] = ()):
        super().__init__(reason)
        self.reason = reason
        self.blocking_points = tuple(blocking_points)


@contextmanager
def time_limit(limit_seconds: int) -> Iterator[None]:
    """The job ends its own work before the shuttle does it, so that the failure counts and leaves nothing behind."""
    def stop_work(*_: object) -> None:
        raise WorkFailed(f"the work did not end in {limit_seconds // 60} minutes")

    signal.signal(signal.SIGALRM, stop_work)
    signal.alarm(limit_seconds)
    try:
        yield
    finally:
        signal.alarm(0)


class RequestDelivery:
    """`progress` holds what the previous jobs have reached, and receives what this one reaches."""

    def __init__(self, request: ApprovedRequest, projects: dict[str, str], user_file: Path | None, run_folder: Path,
                 progress: DeliveryProgress, record: DeliveryRecord):
        self.request = request
        self.record = record
        self.projects = projects
        self.run_folder = run_folder
        self.progress = progress
        self.place = request.requirement_place()
        self.writable_objects = request.writable_objects()
        self.work_tree = WorkTree(self.place.project_root, *(object_path.parent for object_path, _ in self.writable_objects))
        busy_files = tuple(self.work_tree.changed_contents())
        readable_folders = [*(Path(project_root).resolve() for project_root in projects.values()), run_folder.parent]
        self.conversation = DeliveryConversation(
            self.place.project_root, self.work_assignment(busy_files),
            [self.place.file_path, request.work_request.file_path], readable_folders,
            activity_setting(DELIVERY_ACTIVITY, user_file))
        head_commits = self.work_tree.head_commits()
        self.own_changes = OwnChanges(self.work_tree, self.conversation.session_id, head_commits)
        self.progress.base_commits = {**head_commits, **progress.base_commits}
        self.progress.session = self.conversation.session_id
        self.progress.save(run_folder)
        self.delivery_check = DeliveryCheck(self.work_tree, self.progress.base_commits)

    def work_assignment(self, busy_files: tuple[Path, ...]) -> WorkAssignment:
        requirement_text, state_text, verification_text = self.request.requirement_texts()
        return WorkAssignment(
            self.request.request_name, self.place.requirement_id, self.place.file_path, requirement_text, state_text,
            verification_text, tuple(self.request.delegated_points()), tuple(self.writable_objects), busy_files, self.projects)

    def execute(self) -> None:
        """Brings the work to its delivery, from the first step that is missing. WorkFailed or WorkStopped otherwise."""
        try:
            with time_limit(WORK_LIMIT_SECONDS):
                self.complete_delivery()
        except BaseException:
            self.undo_changes()
            raise

    def complete_delivery(self) -> None:
        earlier_delivery = self.progress.delivery
        checked_earlier = self.delivery_check.check(earlier_delivery) if earlier_delivery else None
        if checked_earlier and not checked_earlier.faults and not earlier_delivery.failure_reason:
            print("the previous job has already delivered the work")
            return
        print(f"conversation {self.conversation.session_id}  {self.conversation.setting.model} "
              f"{self.conversation.setting.effort}")
        earlier_work = self.earlier_work(checked_earlier)
        if checked_earlier and checked_earlier.commits and not earlier_work.patch_paths:
            self.conversation.resume_delivery(earlier_work)
        else:
            self.do_work(earlier_work)
            # what nobody approves any more must not be published
            if refusal_reason := ApprovedRequest(self.request.request_name, self.projects).refusal_reason():
                raise ApprovalLost(refusal_reason)
            self.conversation.deliver()
        self.receive_delivery()

    def earlier_work(self, checked_earlier: CheckedDelivery | None) -> EarlierWork | None:
        """What the previous jobs have left; None when they left nothing."""
        delivered_commits = checked_earlier.commits if checked_earlier else ()
        delivered_hashes = {commit.commit for commit in delivered_commits}
        later_commits = [
            f"`{commit_line}`, in `{repository.project_root}`" for repository in self.work_tree.repositories
            for commit_line in repository.commits_since(self.progress.base_commits[str(repository.project_root)])
            if commit_line.partition(" ")[0] not in delivered_hashes]
        patch_paths = tuple(filter(Path.is_file, map(Path, self.progress.patches)))
        if not self.progress.failed_jobs and not patch_paths and not delivered_commits and not later_commits:
            return None
        return EarlierWork(
            self.progress.failed_jobs[-1].reason if self.progress.failed_jobs else "", patch_paths,
            tuple(f"`{commit.commit}`, in `{commit.repository}`" for commit in delivered_commits), tuple(later_commits),
            bool(checked_earlier and checked_earlier.is_pushed))

    # <editor-fold desc="The first phase">
    def do_work(self, earlier_work: EarlierWork | None) -> None:
        self.conversation.do_work(earlier_work)
        self.own_changes.read_contents()
        work_report = self.conversation.report_work()
        self.own_changes.add_reported(work_report.changed_files)
        self.print_work(work_report)
        work_report = self.with_accepted_form(work_report)
        if stop := self.stop_of(work_report):
            raise stop
        if busy_paths := self.own_changes.busy_paths():
            raise WorkFailed(f"another session is changing files that the work needs: {', '.join(map(str, busy_paths))}")
        if failure_reason := work_report.failure_reason():
            raise WorkFailed(failure_reason)
        self.progress.test_runs = list(work_report.test_runs)
        self.progress.delegated_choices = list(work_report.delegated_choices)
        self.progress.save(self.run_folder)

    @staticmethod
    def print_work(work_report: WorkReport) -> None:
        print(f"work: {work_report.summary}")
        for test_run in work_report.test_runs:
            print(f"  {'green' if test_run.is_green else 'red'}  {test_run.command}: {test_run.result_text}")

    def with_accepted_form(self, work_report: WorkReport) -> WorkReport:
        """The texts that the command will write, corrected while nothing is published. The last correction is not
        checked: the closure can also be written without the choices."""
        for _ in range(MAX_FORM_CORRECTIONS):
            stop = self.stop_of(work_report)
            if not stop and work_report.failure_reason():
                break  # the texts of a failed job stay in its output
            refusal_text = (self.record.withdrawal_refusal(self.withdrawal_block(stop)) if stop
                            else self.record.closure_refusal(work_report.test_runs, work_report.delegated_choices))
            if not refusal_text:
                break
            print(f"texts refused:\n{refusal_text}")
            work_report = self.conversation.correct_form(work_report, refusal_text)
        return work_report

    def withdrawal_block(self, stop: WorkStopped) -> WithdrawalBlock:
        published_commits = self.progress.delivery.commits if self.progress.delivery else ()
        return WithdrawalBlock(stop.reason, self.conversation.session_id, stop.blocking_points, published_commits)

    def stop_of(self, work_report: WorkReport) -> WorkStopped | None:
        """Why the approval does not hold any more; None when the work can go on."""
        blocking_points = [*work_report.blocking_points, *map(self.undeclared_question, self.undeclared_objects())]
        if blocking_points:
            return WorkStopped("il requirement non basta a completare il lavoro", blocking_points)
        reserved_reason = work_report.reserved_delivery.strip()
        return WorkStopped(reserved_reason) if reserved_reason else None

    def undeclared_objects(self) -> list[str]:
        """The objects of the architecture that the conversation has written and that the requirement does not declare. A
        change request is no such object: the rules of the project can ask for one."""
        architecture_folders = {repository.project_root / ARCHITECTURE_FOLDER for repository in self.work_tree.repositories}
        architecture_folders |= {Path(project_root).resolve() / ARCHITECTURE_FOLDER for project_root in self.projects.values()}
        declared_paths = {object_path for object_path, _ in self.writable_objects}
        found_objects = []
        for file_path in self.own_changes.pending_paths():
            for architecture_folder in architecture_folders:
                if (file_path.is_relative_to(architecture_folder) and file_path not in declared_paths
                        and not file_path.is_relative_to(architecture_folder.parent / REQUESTS_FOLDER)):
                    found_objects.append(file_path.relative_to(architecture_folder.parent).as_posix())
        return sorted(set(found_objects))

    def undeclared_question(self, object_path: str) -> BlockingQuestion:
        return BlockingQuestion(
            f"Che cosa deve cambiare in {object_path} per realizzare {self.place.requirement_name}?", object_path,
            "il lavoro ha modificato un oggetto che il giudizio della Request non dichiara")
    # </editor-fold>

    # <editor-fold desc="The second phase">
    def receive_delivery(self) -> None:
        """Records the steps that git confirms, and raises WorkFailed when one is missing."""
        self.own_changes.read_contents()
        delivery_report = self.conversation.report_delivery()
        checked_delivery = self.delivery_check.check(delivery_report)
        for commit in checked_delivery.commits:
            print(f"commit {commit.commit} of {Path(commit.repository).name}"
                  f"{'' if checked_delivery.is_pushed else ', not pushed'}")
        failure_reasons = [*filter(None, [delivery_report.failure_reason.strip()]), *checked_delivery.faults,
                           *self.uncommitted_faults(checked_delivery)]
        self.record_delivery(delivery_report, checked_delivery, "; ".join(failure_reasons))
        if failure_reasons:
            raise WorkFailed("; ".join(failure_reasons))

    def record_delivery(self, delivery_report: DeliveryReport, checked_delivery: CheckedDelivery, failure_reason: str
                        ) -> None:
        confirmed_report = replace(delivery_report, commits=checked_delivery.commits, failure_reason=failure_reason)
        if delivery_report.version and not checked_delivery.is_published:
            confirmed_report = replace(confirmed_report, version="", tag="", tag_repository="")
        self.progress.delivery = confirmed_report if checked_delivery.commits else self.progress.delivery
        if checked_delivery.commits:
            self.progress.patches = []  # the commits hold what the conversation took from them
        self.progress.save(self.run_folder)

    def uncommitted_faults(self, checked_delivery: CheckedDelivery) -> list[str]:
        pending_paths = [file_path for file_path in self.own_changes.pending_paths() if not file_path.is_dir()]
        # a repository inside another one is a submodule, and its new commit is a change of the outer one
        changed_paths = self.work_tree.changed_contents().keys() - self.own_changes.contents_before.keys()
        pending_paths += [folder_path for folder_path in {Path(commit.repository) for commit in checked_delivery.commits}
                          if folder_path in changed_paths]
        return [f"not committed: {', '.join(map(str, sorted(pending_paths)))}"] if pending_paths else []
    # </editor-fold>

    def undo_changes(self) -> None:
        """What cannot be undone stays in the output: a second error must not hide the one that ended the work."""
        try:
            undone_changes = self.own_changes.undo(self.run_folder)
        except (InvalidRequest, OSError) as error:
            print(f"the changes of the conversation are not undone: {error}")
            return
        if undone_changes.patch_paths:
            self.progress.patches = list(map(str, undone_changes.patch_paths))
            self.progress.save(self.run_folder)
            print(f"changes undone, and saved in {', '.join(patch_path.name for patch_path in undone_changes.patch_paths)}")
        for file_path in undone_changes.kept_paths:
            print(f"not undone, because another session has changed it too: {file_path}")
        for file_path in undone_changes.unknown_paths:
            print(f"changed during the work, and nobody knows by whom: {file_path}")
