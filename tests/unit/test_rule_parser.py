import json
from pathlib import Path

import pytest

from reverse_crypto.domain import EventType, SourceDocument
from reverse_crypto.parsing import RuleBasedEventParser


def sample_documents() -> list[SourceDocument]:
    return [
        SourceDocument.model_validate(json.loads(line))
        for line in Path("data/samples/announcements.jsonl").read_text().splitlines()
        if line.strip()
    ]


@pytest.mark.parametrize(
    ("index", "old_asset", "new_asset", "factor", "event_type"),
    [
        (0, "MKR", "SKY", 24_000, EventType.TOKEN_MIGRATION),
        (1, "RNDR", "RENDER", 1, EventType.TOKEN_SWAP),
        (2, "MATIC", "POL", 1, EventType.TOKEN_MIGRATION),
    ],
)
async def test_rules_parse_sample_conversion_events(
    index: int, old_asset: str, new_asset: str, factor: int, event_type: EventType
) -> None:
    result = await RuleBasedEventParser().parse(sample_documents()[index])

    assert result.succeeded
    assert result.event is not None
    assert result.event.terms.old_asset == old_asset
    assert result.event.terms.new_asset == new_asset
    assert result.event.terms.conversion_factor == factor
    assert result.event.event_type == event_type
    assert result.event.evidence


async def test_rules_reject_announcement_without_explicit_ratio() -> None:
    document = sample_documents()[0].model_copy(
        update={"raw_text": "The exchange will support a future token migration."}
    )

    result = await RuleBasedEventParser().parse(document)

    assert not result.succeeded
    assert result.event is None
    assert result.issues[0].code == "ratio_not_found"

