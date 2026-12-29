"""What git says of a delivery: the commits, the push and the tag that a conversation has declared.

The tests are not repeated, because a command written by a model would run here outside the controls of its permission
mode. A project without a remote needs the commits alone.
"""

import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from delivery_conversation import DeliveredCommit, DeliveryReport
from repository_file import git_message
from work_tree import WorkRepository, WorkTree

NETWORK_TIMEOUT_SECONDS = 120


@dataclass(frozen=True)
class CheckedDelivery:
    """`commits` are the declared ones that exist. A fault says what is missing, in the words of the last line."""
    commits: tuple[DeliveredCommit, ...]
    is_pushed: bool
    is_published: bool
    faults: tuple[str, ...]


class DeliveryCheck:
    """`base_commits` are the last ones from before the work, by the folder of their repository."""

    def __init__(self, work_tree: WorkTree, base_commits: dict[str, str]):
        self.work_tree = work_tree
        self.base_commits = base_commits

    def check(self, report: DeliveryReport) -> CheckedDelivery:
        commit_faults = {commit: self.commit_fault(commit) for commit in report.commits}
        found_commits = tuple(commit for commit, fault_text in commit_faults.items() if not fault_text)
        faults = [*filter(None, commit_faults.values()), *([] if report.commits else ["the delivery has no commit"])]
        push_faults = self.push_faults(found_commits)
        publication_faults = [] if push_faults else self.publication_faults(report, found_commits)
        return CheckedDelivery(found_commits, bool(found_commits) and not push_faults,
                               not push_faults and not publication_faults and bool(report.version),
                               tuple([*faults, *push_faults, *publication_faults]))

    def commit_fault(self, declared_commit: DeliveredCommit) -> str:
        """Why a commit is not one of the work; empty when it is."""
        repository = self.repository_named(declared_commit.repository)
        commit_name = f"the commit {declared_commit.commit[:10]}"
        if repository is None:
            return f"{commit_name} names a repository that the project does not have: {declared_commit.repository}"
        if not repository.is_ancestor(declared_commit.commit, "HEAD"):
            return f"{commit_name} is not in the current branch of {repository.project_root.name}"
        base_commit = self.base_commits.get(str(repository.project_root))
        if base_commit and repository.is_ancestor(declared_commit.commit, base_commit):
            return f"{commit_name} comes from before the work"
        return ""

    def push_faults(self, commits: Sequence[DeliveredCommit]) -> list[str]:
        found_faults = []
        for repository_folder in dict.fromkeys(commit.repository for commit in commits):
            repository = self.repository_named(repository_folder)
            remote_name = remote_of(repository)
            if not remote_name:
                continue
            if refusal_text := network_refusal(repository, "fetch", "--quiet", remote_name):
                found_faults.append(f"the remote of {repository.project_root.name} cannot be read: {refusal_text}")
                continue
            found_faults += [
                f"the commit {commit.commit[:10]} is not on the remote of {repository.project_root.name}"
                for commit in commits if commit.repository == repository_folder
                and not repository.run_git("branch", "--remotes", "--contains", commit.commit).stdout.strip()]
        return found_faults

    def publication_faults(self, report: DeliveryReport, commits: Sequence[DeliveredCommit]) -> list[str]:
        if not report.version:
            return [] if report.unpublished_reason.strip() else ["no version, and no reason for its absence"]
        if not report.tag:
            return []
        repository = self.repository_named(report.tag_repository)
        if repository is None:
            return [f"the tag {report.tag} names no repository of the project"]
        tagged_commit = commit_of_tag(repository, report.tag)
        if not tagged_commit:
            return [f"the tag {report.tag} does not exist"]
        return [f"the tag {report.tag} does not contain the commit {commit.commit[:10]}" for commit in commits
                if self.repository_named(commit.repository) is repository
                and not repository.is_ancestor(commit.commit, tagged_commit)]

    def repository_named(self, folder_name: str) -> WorkRepository | None:
        return self.work_tree.repository_at(Path(folder_name).resolve()) if folder_name else None


def remote_of(repository: WorkRepository) -> str:
    """The remote of the current branch, or the only one that there is; empty without a remote."""
    branch_name = repository.run_git("symbolic-ref", "--quiet", "--short", "HEAD").stdout.decode().strip()
    configured_remote = repository.run_git("config", f"branch.{branch_name}.remote").stdout.decode().strip()
    remote_names = repository.run_checked_git("remote").splitlines()
    if configured_remote in remote_names:
        return configured_remote
    return "origin" if "origin" in remote_names else next(iter(remote_names), "")


def network_refusal(repository: WorkRepository, *git_arguments: str) -> str:
    """What git says when it cannot reach a remote; empty when the command succeeds."""
    try:
        completed = repository.run_git(*git_arguments, timeout=NETWORK_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        return f"no answer in {NETWORK_TIMEOUT_SECONDS} seconds"
    return "" if completed.returncode == 0 else git_message(completed) or "git gave no reason"


def commit_of_tag(repository: WorkRepository, tag_name: str) -> str:
    """The commit of a tag on the remote, or in the repository when it has none; empty when the tag does not exist."""
    remote_name = remote_of(repository)
    if not remote_name:
        return repository.run_git("rev-parse", "--verify", "--quiet", f"refs/tags/{tag_name}^{{commit}}"
                                  ).stdout.decode().strip()
    tag_reference = f"refs/tags/{tag_name}"
    try:
        completed = repository.run_git("ls-remote", "--tags", remote_name, tag_reference, f"{tag_reference}^{{}}",
                                       timeout=NETWORK_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        return ""
    # the line of an annotated tag names the tag itself, and the one that ends with ^{} its commit
    reference_commits = dict(reversed(line.split("\t")) for line in completed.stdout.decode().splitlines())
    return reference_commits.get(f"{tag_reference}^{{}}") or reference_commits.get(tag_reference, "")
