"""The tokens of the preflights that the agent of the preparation has launched.

The launcher writes the task of every conversation in the file of the links of the project, one JSON object for each line.
The conversations on a task of the work that the file did not name before the job are the preflights of the job.
"""

import json
from pathlib import Path

from conversation import transcript_tokens
from project_files import read_text


class PreflightTokens:
    def __init__(self, links_path: Path):
        self.links_path = links_path
        self.earlier_sessions = self.task_of_session().keys()

    def task_of_session(self) -> dict[str, str]:
        found_tasks = {}
        for line_text in read_text(self.links_path).splitlines():
            try:
                link = json.loads(line_text)
            except ValueError:  # a line that another program is writing
                continue
            if isinstance(link, dict) and link.get("sessionId") and link.get("taskId"):
                found_tasks[link["sessionId"]] = link["taskId"]
        return found_tasks

    def spent_on(self, task_ids: set[str]) -> int | None:
        """The sum for the preflights of these tasks; None when one of them does not say its tokens."""
        spent_tokens = [transcript_tokens(session_id) for session_id, task_id in self.task_of_session().items()
                        if task_id in task_ids and session_id not in self.earlier_sessions]
        return None if None in spent_tokens else sum(spent_tokens)
