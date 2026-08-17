from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from reverse_crypto.domain import AssetEvent, ConversionTerms, EventType


def test_conversion_factor_normalizes_ratio() -> None:
    terms = ConversionTerms(
        old_asset="mkr",
        new_asset="sky",
        old_amount=1,
        new_amount=24_000,
    )

    assert terms.old_asset == "MKR"
    assert terms.conversion_factor == Decimal("24000")


def test_event_fingerprint_is_stable_across_source_documents() -> None:
    terms = ConversionTerms(old_asset="MKR", new_asset="SKY", old_amount=1, new_amount=24_000)
    first = AssetEvent(
        event_type=EventType.TOKEN_MIGRATION,
        terms=terms,
        source_document_ids={uuid4()},
        confidence=0.9,
        parser_version="rules-v1",
    )
    second = first.model_copy(update={"id": uuid4(), "source_document_ids": {uuid4()}})

    assert first.fingerprint == second.fingerprint


def test_conversion_deadline_must_follow_effective_time() -> None:
    with pytest.raises(ValidationError):
        ConversionTerms(
            old_asset="AAA",
            new_asset="BBB",
            old_amount=100,
            new_amount=1,
            effective_at=datetime(2026, 5, 2, tzinfo=UTC),
            conversion_deadline_at=datetime(2026, 5, 1, tzinfo=UTC),
        )

