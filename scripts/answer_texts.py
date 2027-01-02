"""The Italian texts that an answer of the human leaves in the files: the facts of the cell Assessment, the state of a
requirement, the reasons of the concluded tasks and the messages of the commits.

The words of the human stay between «» as they are, on one line: inner quotation marks become “”.
"""

import re
from collections.abc import Sequence
from datetime import date

from assessment_cell import NOT_WORKING, STOPPED_ASSESSMENT, TO_TRY_WORDS, AssessmentFact
from judgment_section import quoted
from package_states import (
    ACCEPT_ANSWER, ASSESSING, CLOSING, CORRECTING, DECIDE, NOT_WORKING_ANSWER, OPEN, RETRY_ANSWER, STOP_ANSWER, TO_USE,
    WORKS_ANSWER,
)
from requirement_file import SATISFIED_STATE

# What closes a work that nobody has to use: the human has approved it with the record, and gives no answer.
AUTOMATIC_CLOSING = "close"
PARTIAL_STATE = "in parte"
# In the state of a requirement, before the part that another work realizes.
OUTSIDE_WORDS = "Fuori da questo lavoro"
STATE_LABELS = {OPEN: "aperto", CORRECTING: "in correzione", ASSESSING: "in Assessment", DECIDE: "decidi tu",
                TO_USE: "da usare", CLOSING: "in chiusura"}
ANSWER_LABELS = {WORKS_ANSWER: "Funziona", NOT_WORKING_ANSWER: "Non funziona", RETRY_ANSWER: "Riprova",
                 ACCEPT_ANSWER: "Accetta così", STOP_ANSWER: "Ferma il lavoro"}
RETRY_WORDS = "L'umano ha risposto «Riprova»"
RETRY_OPENING = re.compile(rf"^{RETRY_WORDS}(?:, con queste parole: «[^»]*»)?\.\s*")
# In the message of a commit, before the words that no file keeps.
COMMITTED_WORDS = "Parole dell'umano: "
QUOTED_TEXT = re.compile(r"«[^»]*»")


# <editor-fold desc="The facts">
def is_retry(fact: AssessmentFact) -> bool:
    """Whether a `rejected 1` comes from the human, and not from an Assessment: it begins a new count of the rejections."""
    return fact.fact_text.startswith(RETRY_WORDS)


def refusal_details(refusal: AssessmentFact) -> str:
    """What a correction must know of a rejection, or of the words with which the human has refused the result."""
    if refusal.outcome == NOT_WORKING:
        return f"Nella risposta precedente, «Non funziona», l'umano ha scritto: {refusal.fact_text}."
    return RETRY_OPENING.sub("", refusal.fact_text)


def retry_text(human_words: str, refusal: AssessmentFact | None) -> str:
    opening_text = f"{RETRY_WORDS}, con queste parole: {quoted(human_words)}." if human_words else f"{RETRY_WORDS}."
    return " ".join(filter(None, (opening_text, refusal_details(refusal) if refusal else "")))


def accepted_text(current_fact: AssessmentFact, refusal: AssessmentFact | None, rejected_names: Sequence[str],
                  names_to_try: Sequence[str]) -> str:
    """What the human has accepted, and the requirements that still wait for the human's proof."""
    if current_fact.outcome == STOPPED_ASSESSMENT:
        accepted = f"prima della fine dell'Assessment, che si era fermato per questo motivo: {quoted(current_fact.fact_text)}"
    elif rejected_names:
        accepted = f"con questi requirement respinti: {code_names(rejected_names)}"
    elif refusal and refusal.outcome == NOT_WORKING:
        accepted = f"senza la correzione che aveva chiesto con queste parole: {refusal.fact_text}"
    else:
        accepted = "com'è adesso"
    to_try_text = f" {TO_TRY_WORDS}: {code_names(names_to_try)}." if names_to_try else ""
    return f"L'umano ha accettato il lavoro {accepted}.{to_try_text}"


def code_names(names: Sequence[str]) -> str:
    return ", ".join(f"`{name}`" for name in names)


def without_quotes(text: str) -> str:
    """A text without the words of others, which can name a requirement for any reason."""
    return QUOTED_TEXT.sub("", text)
# </editor-fold>


# <editor-fold desc="The state of a requirement">
def waits_for_proof(state_text: str) -> bool:
    return state_text.startswith(PARTIAL_STATE) and TO_TRY_WORDS in state_text


def proved_state(state_text: str) -> str:
    """The state after «Funziona», with what the Assessment had already proved. The use of the human does not complete a
    requirement of which another work realizes a part."""
    proof_text = state_text.removeprefix(PARTIAL_STATE).partition(TO_TRY_WORDS)[0].strip(" :;,.—-(«*`")
    sentences = [f"{proof_text}." if proof_text else "",
                 f"Il {date.today().isoformat()} l'umano ha usato il risultato, e ha risposto «Funziona»"]
    state_name = PARTIAL_STATE if OUTSIDE_WORDS in proof_text else SATISFIED_STATE
    return f"{state_name}: {' '.join(filter(None, sentences))}"
# </editor-fold>


def conclusion_reason(action_name: str, package_number: str, roadmap_project: str) -> str:
    """Why a task is concluded. It is the same at every repetition: a conclusion interrupted halfway is recognized by it."""
    work_name = f"il work package {package_number} di {roadmap_project}"
    return {
        WORKS_ANSWER: f"l'umano ha usato {work_name}, e ha risposto «Funziona»",
        ACCEPT_ANSWER: f"l'umano ha accettato {work_name} senza altre correzioni",
        STOP_ANSWER: f"l'umano ha fermato {work_name}",
        AUTOMATIC_CLOSING: f"{work_name} ha superato l'Assessment, e non ha un uso da provare",
    }[action_name]


def commit_message(action_name: str, package_number: str, roadmap_project: str, human_words: str = "") -> str:
    """`human_words` are those that no file keeps."""
    outcome_text = (f"l'umano ha risposto «{ANSWER_LABELS[action_name]}»" if action_name in ANSWER_LABELS
                    else "chiuso dopo l'Assessment, senza un uso da provare")
    subject = f"roadmap: work package {package_number} di {roadmap_project}, {outcome_text}"
    return f"{subject}\n\n{COMMITTED_WORDS}{quoted(human_words)}" if human_words else subject
