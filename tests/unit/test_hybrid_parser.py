import json
from pathlib import Path

from reverse_crypto.domain import SourceDocument
from reverse_crypto.parsing import HybridEventParser, ParseResult, RuleBasedEventParser


def sample_document() -> SourceDocument:
    line = Path("data/samples/announcements.jsonl").read_text().splitlines()[0]
    return SourceDocument.model_validate(json.loads(line))


class RecordingFallback:
    name = "recording-fallback"

    def __init__(self, result: ParseResult) -> None:
        self.result = result
        self.called = False

    async def parse(self, document: SourceDocument) -> ParseResult:
        self.called = True
        return self.result.model_copy(update={"document_id": str(document.id)})


async def test_hybrid_avoids_llm_when_rules_are_confident() -> None:
    document = sample_document()
    fallback = RecordingFallback(ParseResult(document_id="unused", parser="fallback"))
    parser = HybridEventParser(rules=RuleBasedEventParser(), fallback=fallback)

    result = await parser.parse(document)

    assert result.succeeded
    assert fallback.called is False


async def test_hybrid_calls_fallback_when_rules_fail() -> None:
    document = sample_document().model_copy(
        update={"raw_text": "A migration is planned, with details to follow."}
    )
    fallback = RecordingFallback(ParseResult(document_id="unused", parser="fallback"))
    parser = HybridEventParser(rules=RuleBasedEventParser(), fallback=fallback)

    await parser.parse(document)

    assert fallback.called is True

