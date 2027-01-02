"""What the conversation of an Assessment returns: the checks of every requirement, and the rules that the work violates.

The conversation declares no outcome. Each check has its own result, and the outcome of a requirement follows from them,
so a sentence that nobody proved stays visible. The names of the fields are the ones of assessment/assessment-contract.md.
"""

from collections import Counter
from collections.abc import Collection, Iterable, Sequence
from dataclasses import asdict, dataclass, replace

from conversation import ConversationError, object_schema
from judgment_conversations import single_line

PROVED = "proved"
MISSING = "missing"
TO_TRY = "to_try"
OUTSIDE = "outside"
CHECK_RESULTS = (PROVED, MISSING, TO_TRY, OUTSIDE)
SUITE_EVIDENCE = "suite"
EVIDENCE_KINDS = (SUITE_EVIDENCE, "observation")

FULL_TEXT = {"type": "string", "pattern": r"\S"}
ANY_TEXT = {"type": "string"}
REPORT_SCHEMA = object_schema(
    requirements={"type": "array", "items": object_schema(
        requirement=FULL_TEXT, proof=ANY_TEXT, checks={"type": "array", "items": object_schema(
            statement=FULL_TEXT, action=FULL_TEXT, observation=FULL_TEXT, evidence={"enum": list(EVIDENCE_KINDS)},
            result={"enum": list(CHECK_RESULTS)}, remaining=ANY_TEXT, quote=ANY_TEXT)})},
    violations={"type": "array", "items": object_schema(
        rule_path=FULL_TEXT, rule_sentence=FULL_TEXT, project=FULL_TEXT, fact=FULL_TEXT)},
)


@dataclass(frozen=True)
class RequirementCheck:
    statement: str
    action: str
    observation: str
    evidence: str
    result: str
    remaining: str
    quote: str


@dataclass(frozen=True)
class AssessedRequirement:
    """`requirement` is its name with the project, `<project>·R<n>`."""
    requirement: str
    proof: str
    checks: tuple[RequirementCheck, ...]

    def remaining_of(self, result: str) -> tuple[str, ...]:
        """What the checks with this result leave, each text once."""
        return tuple(dict.fromkeys(single_line(check.remaining) for check in self.checks if check.result == result))

    def has_result(self, result: str) -> bool:
        return any(check.result == result for check in self.checks)

    @property
    def outcome(self) -> str:
        """The first result of this order that a check has. PROVED when every check is proved."""
        return next((result for result in (MISSING, TO_TRY, OUTSIDE) if self.has_result(result)), PROVED)


@dataclass(frozen=True)
class RuleViolation:
    rule_path: str
    rule_sentence: str
    project: str
    fact: str


@dataclass(frozen=True)
class AssessmentReport:
    requirements: tuple[AssessedRequirement, ...]
    violations: tuple[RuleViolation, ...]

    def with_outcome(self, outcome: str) -> tuple[AssessedRequirement, ...]:
        return tuple(assessed for assessed in self.requirements if assessed.outcome == outcome)

    @property
    def is_rejected(self) -> bool:
        return bool(self.with_outcome(MISSING))

    def as_json(self) -> dict:
        return asdict(self)

    def with_texts_of(self, corrected_report: "AssessmentReport") -> "AssessmentReport":
        """The same results with the texts written again: a correction of the form cannot change what was found.
        ConversationError when the corrected report has other requirements or other results."""
        corrected_requirements = {assessed.requirement: assessed for assessed in corrected_report.requirements}
        if (corrected_requirements.keys() != {assessed.requirement for assessed in self.requirements}
                or len(corrected_report.violations) != len(self.violations)):
            raise ConversationError("the correction of the form changed the requirements or the violations")
        return AssessmentReport(
            tuple(with_checked_texts(assessed, corrected_requirements[assessed.requirement]) for assessed in self.requirements),
            self.violations)


def with_checked_texts(assessed: AssessedRequirement, corrected: AssessedRequirement) -> AssessedRequirement:
    if [check.result for check in assessed.checks] != [check.result for check in corrected.checks]:
        raise ConversationError(f"the correction of the form changed the results of {assessed.requirement}")
    return replace(assessed, proof=corrected.proof, checks=tuple(
        replace(check, remaining=corrected_check.remaining)
        for check, corrected_check in zip(assessed.checks, corrected.checks)))


def read_report(output_fields: dict) -> AssessmentReport:
    try:
        return AssessmentReport(
            tuple(AssessedRequirement(
                fields["requirement"], fields["proof"], tuple(RequirementCheck(**check) for check in fields["checks"]))
                for fields in output_fields["requirements"]),
            tuple(RuleViolation(**fields) for fields in output_fields["violations"]))
    except (KeyError, TypeError) as error:
        raise ConversationError(f"the output is not the report of an Assessment: {error!r}") from None


# <editor-fold desc="What makes a report incomplete">
@dataclass(frozen=True)
class ReportLimits:
    """What a report can name. `quotable_texts` are those that can leave a part of a requirement to another work."""
    requirement_names: Collection[str]
    quotable_texts: Sequence[str]
    rule_paths: Collection[str]
    project_ids: Collection[str]


def report_faults(report: AssessmentReport, limits: ReportLimits) -> list[str]:
    """In Italian for the conversation, which corrects them once; empty when the report can be used."""
    found_counts = Counter(assessed.requirement for assessed in report.requirements)
    return [
        *(f"{name}: il requirement manca" for name in limits.requirement_names if name not in found_counts),
        *(f"{name}: il requirement non è fra quelli del lavoro" for name in found_counts if name not in limits.requirement_names),
        *(f"{name}: il requirement compare {count} volte" for name, count in found_counts.items() if count > 1),
        *(f"{assessed.requirement}: {fault_text}" for assessed in report.requirements
          for fault_text in requirement_faults(assessed, limits.quotable_texts)),
        *(fault_text for violation in report.violations for fault_text in violation_faults(violation, limits)),
    ]


def requirement_faults(assessed: AssessedRequirement, quotable_texts: Sequence[str]) -> Iterable[str]:
    if not assessed.checks:
        yield "nessun controllo"
        return
    for check in assessed.checks:
        check_name = f"controllo «{single_line(check.statement)[:80]}»"
        if check.result != PROVED and not check.remaining.strip():
            yield f"{check_name}: `remaining` è vuoto con il risultato `{check.result}`"
        if check.result == OUTSIDE and not is_quoted(check.quote, quotable_texts):
            yield (f"{check_name}: la citazione non si trova nel record, nella Vision, nel Definition Document o nel "
                   "requirement")
    proved_checks = [check for check in assessed.checks if check.result == PROVED]
    if proved_checks and not assessed.proof.strip():
        yield "`proof` è vuoto"
    has_only_suites = proved_checks and all(check.evidence == SUITE_EVIDENCE for check in proved_checks)
    if assessed.outcome in (PROVED, OUTSIDE) and has_only_suites:
        yield "nessuna osservazione oltre alla suite, e una suite verde non basta"


def violation_faults(violation: RuleViolation, limits: ReportLimits) -> Iterable[str]:
    if violation.rule_path not in limits.rule_paths:
        yield f"violazione di {violation.rule_path}: non è un principle o uno standard dell'elenco"
    if violation.project not in limits.project_ids:
        yield f"violazione di {violation.rule_path}: {violation.project} non è un progetto del lavoro"


def is_quoted(quote: str, quotable_texts: Sequence[str]) -> bool:
    searched_words = plain_letters(quote)
    return bool(searched_words) and any(searched_words in plain_letters(quotable_text) for quotable_text in quotable_texts)


def plain_letters(markdown_text: str) -> str:
    """A text without what a quotation does not repeat exactly: the marks of Markdown, the spaces and the quotation marks."""
    return " ".join(markdown_text.translate(IGNORED_MARKS).casefold().split())


IGNORED_MARKS = str.maketrans(dict.fromkeys("*`«»“”\"…", "") | {"’": "'"})
# </editor-fold>
