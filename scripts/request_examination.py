"""The turns of the judgment of a Request: the proposal of the architect, its readings and its corrections.

A reading costs more than every other check, so a reader is called only when nothing else already excludes the proposal,
and only on a text that the hooks of the repository accept: the text that was read is the one that gets committed.
Nothing here writes a file.
"""

import json
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass

from conversation import Conversation
from judgment_conversations import (
    ArchitectConversation, BlockingPoint, ReaderConversation, Reading, RequestProposal, proposed_text,
)

MAX_READINGS = 2
MAX_FORM_CORRECTIONS = 2


class FormRefused(Exception):
    """A hook refuses the texts of the architect also after its corrections. The message is the one of the hook."""


@dataclass(frozen=True)
class ExaminedRequest:
    """The last proposal, with every reading. `final_reading` is None when nobody read that proposal."""
    proposal: RequestProposal
    readings: tuple[Reading, ...]
    final_reading: Reading | None

    @property
    def blocking_points(self) -> tuple[BlockingPoint, ...]:
        return self.final_reading.blocking_points if self.final_reading else ()


class RequestExamination:
    """- `open_reader` opens a new conversation for every reading
    - `exclusion_reasons` says what already excludes a proposal, before the reader; an empty list lets it be read
    - `form_refusal` says what the hooks refuse of its texts, else ''
    """

    def __init__(self, architect: ArchitectConversation, open_reader: Callable[[], ReaderConversation],
                 exclusion_reasons: Callable[[RequestProposal], Sequence[str]],
                 form_refusal: Callable[[RequestProposal], str]):
        self.architect = architect
        self.open_reader = open_reader
        self.exclusion_reasons = exclusion_reasons
        self.form_refusal = form_refusal
        self.conversations: list[Conversation] = [architect]

    @property
    def spent_tokens(self) -> int:
        return sum(conversation.spent_tokens for conversation in self.conversations)

    def examine(self, first_message: str) -> ExaminedRequest:
        self.print_conversation("architect", self.architect)
        proposal = self.architect.propose(first_message)
        readings: list[Reading] = []
        while True:
            print(json.dumps(asdict(proposal), indent=1, ensure_ascii=False))
            if proposal.is_discard or self.exclusion_reasons(proposal):
                return ExaminedRequest(proposal, tuple(readings), None)
            proposal = self.with_accepted_form(proposal, self.form_refusal)
            reading = self.read_proposal(proposal)
            readings.append(reading)
            if not reading.blocking_points or len(readings) == MAX_READINGS:
                return ExaminedRequest(proposal, tuple(readings), reading)
            proposal = self.architect.answer_reader(reading.blocking_points)

    def with_accepted_form(self, proposal: RequestProposal, form_refusal: Callable[[RequestProposal], str]) -> RequestProposal:
        for remaining_corrections in range(MAX_FORM_CORRECTIONS, -1, -1):
            refusal_text = form_refusal(proposal)
            if not refusal_text:
                return proposal
            print(f"texts refused, {remaining_corrections} corrections left:\n{refusal_text}")
            if remaining_corrections:
                proposal = self.architect.correct_form(proposal, refusal_text)
        raise FormRefused(refusal_text)

    def read_proposal(self, proposal: RequestProposal) -> Reading:
        reader = self.open_reader()
        self.conversations.append(reader)
        self.print_conversation("reader", reader)
        reading = reader.read_text(proposed_text(proposal))
        print(json.dumps(asdict(reading), indent=1, ensure_ascii=False))
        return reading

    @staticmethod
    def print_conversation(position_name: str, conversation: Conversation) -> None:
        print(f"{position_name} {conversation.session_id}  {conversation.setting.model} {conversation.setting.effort}")
