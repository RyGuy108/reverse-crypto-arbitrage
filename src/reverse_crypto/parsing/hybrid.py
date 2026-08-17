"""Rules-first parser with an optional LLM fallback."""

from reverse_crypto.domain import SourceDocument
from reverse_crypto.parsing.base import EventParser, ParseResult
from reverse_crypto.parsing.validation import EventValidator


class HybridEventParser:
    name = "hybrid-v1"

    def __init__(
        self,
        *,
        rules: EventParser,
        fallback: EventParser | None = None,
        validator: EventValidator | None = None,
        rules_confidence_threshold: float = 0.75,
    ) -> None:
        self.rules = rules
        self.fallback = fallback
        self.validator = validator or EventValidator()
        self.rules_confidence_threshold = rules_confidence_threshold

    async def parse(self, document: SourceDocument) -> ParseResult:
        rules_result = self.validator.validate(document, await self.rules.parse(document))
        if (
            rules_result.succeeded
            and rules_result.event is not None
            and rules_result.event.confidence >= self.rules_confidence_threshold
        ):
            return rules_result
        if self.fallback is None:
            return rules_result
        fallback_result = await self.fallback.parse(document)
        return self.validator.validate(document, fallback_result)

