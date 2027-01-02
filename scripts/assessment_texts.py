"""The Italian texts that an Assessment leaves in the files: the state of a requirement and the fact of the cell Assessment.

The words of the conversation are written as they are in the state of a requirement. In the fact they stay between «»: what
reads the cell counts a requirement that the text names outside a quotation as rejected, or as one to try.
"""

import re
from collections.abc import Iterable, Sequence

from answer_texts import OUTSIDE_WORDS, PARTIAL_STATE
from assessment_cell import STOPPED_ASSESSMENT, STOPPED_CORRECTION, TO_TRY_WORDS
from assessment_report import MISSING, OUTSIDE, PROVED, TO_TRY, AssessedRequirement, AssessmentReport
from judgment_conversations import single_line
from judgment_section import quoted
from requirement_file import SATISFIED_STATE, UNSATISFIED_STATE

SENTENCE_END = re.compile(r"[.!?»”)]$")
MARKER_WORDS = re.compile("|".join((TO_TRY_WORDS, OUTSIDE_WORDS)))


def plain_sentence(conversation_words: str) -> str:
    """One line with its full stop, in which the words that whoever reads a state looks for have no capital letter."""
    sentence = MARKER_WORDS.sub(lambda found: found[0].lower(), single_line(conversation_words))
    return sentence if not sentence or SENTENCE_END.search(sentence) else f"{sentence}."


def quoted_sentence(plain_text: str) -> str:
    return f"{quoted(plain_text.removesuffix('.'))}."


def with_capital(plain_text: str) -> str:
    return plain_text[:1].upper() + plain_text[1:]


def requirement_state(assessed: AssessedRequirement, assessment_day: str, is_quoting: bool) -> str:
    """With `is_quoting` the words of the conversation stay between «», where a check of the prose does not read them."""
    def sentences(given_texts: Iterable[str]) -> str:
        return " ".join(quoted_sentence(text) if is_quoting else text for text in map(plain_sentence, given_texts) if text)

    opening_text = f"Assessment del {assessment_day}."
    if assessed.outcome == MISSING:
        return f"{UNSATISFIED_STATE}: {opening_text} {with_capital(sentences(assessed.remaining_of(MISSING)))}"
    state_name = SATISFIED_STATE if assessed.outcome == PROVED else PARTIAL_STATE
    state_parts = [f"{state_name}: {opening_text}", with_capital(sentences([assessed.proof]))]
    # what the human has to try is at the end: their answer replaces everything from those words on
    for result, label_words in ((OUTSIDE, OUTSIDE_WORDS), (TO_TRY, TO_TRY_WORDS)):
        if remaining_texts := assessed.remaining_of(result):
            state_parts.append(f"{label_words}: {sentences(remaining_texts)}")
    return " ".join(filter(None, state_parts))


def quoted_remaining(assessed_requirements: Sequence[AssessedRequirement], result: str) -> str:
    """The requirements with what the checks with this result leave, as one sentence."""
    requirement_texts = [
        f"`{assessed.requirement}`: {quoted_sentence(' '.join(map(plain_sentence, assessed.remaining_of(result))))}"
        for assessed in assessed_requirements]
    return f"{'; '.join(text.removesuffix('.') for text in requirement_texts)}."


def fact_text(report: AssessmentReport) -> str:
    if report.is_rejected:
        return quoted_remaining(report.with_outcome(MISSING), MISSING)
    partial_names = ", ".join(f"`{assessed.requirement}`" for assessed in report.requirements if assessed.has_result(OUTSIDE))
    requirements_to_try = report.with_outcome(TO_TRY)
    return " ".join(filter(None, (
        "Nessun requirement è respinto." if partial_names or requirements_to_try else "Ogni requirement è soddisfatto.",
        f"Un altro lavoro completa {partial_names}." if partial_names else "",
        f"{TO_TRY_WORDS}: {quoted_remaining(requirements_to_try, TO_TRY)}" if requirements_to_try else "")))


def failure_text(outcome: str, failure_reason: str) -> str:
    opening_text = ("Due job dell'Assessment non hanno prodotto un esito" if outcome == STOPPED_ASSESSMENT
                    else "Il job dell'Assessment non ha prodotto un esito")
    return f"{opening_text}: {quoted(failure_reason)}."


def stopped_correction_text(reason: str, is_question: bool, task_name: str) -> str:
    """`is_question` tells a correction that needs the human from one whose jobs have failed."""
    opening_text = ("La correzione si è fermata, e aspetta l'umano" if is_question
                    else "Due job della correzione non hanno concluso il lavoro")
    task_text = f" La correzione si trova in `{task_name}`." if task_name else ""
    return f"{opening_text}: {quoted(reason)}.{task_text}"


def assessment_message(outcome: str, package_number: str, roadmap_project: str) -> str:
    phase_name = "correzione" if outcome == STOPPED_CORRECTION else "Assessment"
    return f"roadmap: work package {package_number} di {roadmap_project}, {phase_name}: {outcome}"


def printed_report(report: AssessmentReport) -> str:
    """Every check, for whoever reads the output of the job."""
    report_lines = []
    for assessed in report.requirements:
        report_lines.append(f"{assessed.requirement}  {assessed.outcome}")
        for check in assessed.checks:
            report_lines += [f"  {check.result:<8} {single_line(check.statement)}",
                             f"           {check.evidence}: {single_line(check.action)}",
                             f"           {single_line(check.observation)}"]
            if check.remaining.strip():
                report_lines.append(f"           remaining: {single_line(check.remaining)}")
    report_lines += [f"violation  {violation.rule_path} in {violation.project}: {single_line(violation.fact)}"
                     for violation in report.violations]
    return "\n".join(report_lines)
