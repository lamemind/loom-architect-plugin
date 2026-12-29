"""The block `### Lavoro` of the section of a Request, which says why its approval was withdrawn during the work.

The block follows the one of the judgment, and takes the place of an earlier one. The words of the conversation are
quoted, because nobody can correct their form. The format is the one of formats/request-for-architecture-work.md.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from delivery_conversation import BlockingQuestion, DeliveredCommit
from judgment_section import JUDGMENT_HEADING, block_bounds, labeled_list, quoted, with_section
from work_request import request_section

WORK_HEADING = "### Lavoro"


@dataclass(frozen=True)
class WithdrawalBlock:
    reason: str
    session_id: str
    blocking_points: Sequence[BlockingQuestion]
    published_commits: Sequence[DeliveredCommit]

    def block_text(self) -> str:
        return "\n".join([
            WORK_HEADING, "",
            f"- **Data**: {date.today().isoformat()}",
            "- **Esito del lavoro**: approvazione ritirata",
            f"- **Conversazione**: `{self.session_id}`",
            f"- **Motivo**: {quoted(self.reason)}",
            *labeled_list("Punti aggiunti alla Vision", [
                f"- {quoted(point.question)}, perché {quoted(point.reason)}" for point in self.blocking_points]),
            *labeled_list("Commit che restano nel progetto", [
                f"- `{commit.commit}`" for commit in self.published_commits]),
        ])


def with_withdrawal(file_text: str, request_id: str, withdrawal_block: WithdrawalBlock) -> str:
    body_lines = request_section(file_text, request_id).split("\n")[1:]
    if earlier_bounds := block_bounds(body_lines, WORK_HEADING):
        del body_lines[slice(*earlier_bounds)]
    judgment_end = (block_bounds(body_lines, JUDGMENT_HEADING) or (0, 0))[1]
    parts = ["\n".join(body_lines[:judgment_end]), withdrawal_block.block_text(), "\n".join(body_lines[judgment_end:])]
    return with_section(file_text, request_id, "\n\n".join(filter(None, map(str.strip, parts))))
