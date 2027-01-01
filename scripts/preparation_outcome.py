"""The outcome of a preparation: one rule, for the last line of its job and for the list of what waits for the human.

The first condition that is true decides:
1. the agent works, i.e. the job is in the queue or running, or the chat is in a turn: the human has nothing to do
2. a question waits for the human: `waiting`
3. a run of one of the tasks has begun: the human has nothing to do
4. every requirement has a task, every preflight has ended, there is no second epic and, with an epic, its plan passes the
   check: `prepared`
5. otherwise: `incomplete`

The job skips the first and the third one: its last line says what the preparation has reached.
"""

from dataclasses import dataclass

from prepared_work import PreparedWork

WAITING = "waiting"
PREPARED = "prepared"
INCOMPLETE = "incomplete"
INTERRUPTED_JOB = "il job si è interrotto"


@dataclass(frozen=True)
class PreparationState:
    has_open_question: bool
    is_interrupted: bool
    prepared_work: PreparedWork

    @property
    def outcome(self) -> str:
        if self.has_open_question:
            return WAITING
        return PREPARED if self.prepared_work.is_complete else INCOMPLETE

    @property
    def missing_parts(self) -> tuple[str, ...]:
        """Why the work cannot start, in the words that the human reads; empty when nothing is missing."""
        if self.prepared_work.is_complete:
            return ()
        return (*([INTERRUPTED_JOB] if self.is_interrupted else []), *self.prepared_work.missing_parts)

    def has_entry(self, is_agent_working: bool) -> bool:
        """Whether the list shows the outcome. The questions are in the list by themselves, each with its own text."""
        return not (is_agent_working or self.has_open_question or self.prepared_work.has_begun)
