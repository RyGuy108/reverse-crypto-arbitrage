"""Deterministic checks applied after every extraction method."""

from decimal import Decimal

from reverse_crypto.domain import SourceDocument
from reverse_crypto.parsing.base import IssueSeverity, ParseIssue, ParseResult


class EventValidator:
    """Reject hallucinated or internally inconsistent event fields."""

    max_conversion_factor = Decimal("1e18")

    def validate(self, document: SourceDocument, result: ParseResult) -> ParseResult:
        if result.event is None:
            return result

        event = result.event
        issues = [*result.issues]
        if document.id not in event.source_document_ids:
            issues.append(
                self._error("source_mismatch", "Event does not reference the parsed document.")
            )
        if event.terms.old_asset == event.terms.new_asset:
            issues.append(
                self._error("identical_assets", "Old and new asset symbols must differ.")
            )
        if event.terms.conversion_factor > self.max_conversion_factor:
            issues.append(
                self._error("implausible_ratio", "Conversion factor exceeds the safety bound.")
            )

        searchable = self._normalize(f"{document.title}. {document.raw_text}")
        for index, evidence in enumerate(event.evidence):
            if self._normalize(evidence.quote) not in searchable:
                issues.append(
                    self._error(
                        "unsupported_evidence",
                        f"Evidence quote {index} does not appear in the source document.",
                    )
                )
        if not event.evidence:
            issues.append(
                ParseIssue(
                    code="missing_evidence",
                    message="Event has no source evidence and requires manual review.",
                    severity=IssueSeverity.WARNING,
                )
            )
        return result.model_copy(update={"issues": issues})

    @staticmethod
    def _normalize(value: str) -> str:
        return " ".join(value.split()).casefold()

    @staticmethod
    def _error(code: str, message: str) -> ParseIssue:
        return ParseIssue(code=code, message=message, severity=IssueSeverity.ERROR)
