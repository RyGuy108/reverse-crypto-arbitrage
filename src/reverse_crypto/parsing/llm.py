"""Optional schema-constrained LLM extraction through the Responses API."""

from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from reverse_crypto.domain import (
    AssetEvent,
    ConversionTerms,
    EventEvidence,
    EventType,
    SourceDocument,
)
from reverse_crypto.parsing.base import IssueSeverity, ParseIssue, ParseResult


class LLMProviderError(RuntimeError):
    """Raised when the configured model provider cannot return a usable response."""


class ExtractedEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quote: str
    supports: list[str]


class LLMEventExtraction(BaseModel):
    """All fields are required so the schema can be used in strict mode."""

    model_config = ConfigDict(extra="forbid")

    is_event: bool
    event_type: EventType | None
    old_asset: str | None
    new_asset: str | None
    old_amount: str | None
    new_amount: str | None
    effective_at: datetime | None
    snapshot_at: datetime | None
    conversion_deadline_at: datetime | None
    deposits_suspended_at: datetime | None
    withdrawals_suspended_at: datetime | None
    evidence: list[ExtractedEvidence]
    confidence: float = Field(ge=0, le=1)


SYSTEM_INSTRUCTIONS = """You extract crypto asset-conversion events from exchange announcements.
Only extract facts explicitly supported by the supplied announcement. Do not use outside knowledge.
Return is_event=false when the text does not state a conversion, migration, swap, redenomination,
reverse split, fork allocation, airdrop allocation, or delisting conversion. Amount strings must
contain plain decimal numbers without commas or units. Evidence quotes must be exact excerpts and
each supports item must name the output field it supports. Use null for unknown scalar fields."""


class OpenAIEventParser:
    """Call an OpenAI-compatible Responses endpoint with strict JSON Schema output."""

    name = "openai-responses-v1"

    def __init__(
        self,
        *,
        api_key: str,
        model: str = "gpt-5.6-luna",
        base_url: str = "https://api.openai.com/v1",
        client: httpx.AsyncClient | None = None,
    ) -> None:
        if not api_key:
            raise ValueError("api_key is required for the LLM parser")
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self._client = client

    async def parse(self, document: SourceDocument) -> ParseResult:
        owns_client = self._client is None
        client = self._client or httpx.AsyncClient(timeout=45)
        try:
            response = await client.post(
                f"{self.base_url}/responses",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json=self._request_payload(document),
            )
            response.raise_for_status()
            extraction = LLMEventExtraction.model_validate_json(
                self._output_text(response.json())
            )
            return self._to_result(document, extraction)
        except (httpx.HTTPError, KeyError, json.JSONDecodeError, ValidationError) as error:
            raise LLMProviderError("LLM extraction failed validation or transport") from error
        finally:
            if owns_client:
                await client.aclose()

    def _request_payload(self, document: SourceDocument) -> dict[str, Any]:
        return {
            "model": self.model,
            "input": [
                {"role": "system", "content": SYSTEM_INSTRUCTIONS},
                {
                    "role": "user",
                    "content": (
                        f"Title: {document.title}\n"
                        f"Published: {document.published_at}\n\n{document.raw_text}"
                    ),
                },
            ],
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": "crypto_asset_event",
                    "strict": True,
                    "schema": LLMEventExtraction.model_json_schema(),
                }
            },
        }

    def _to_result(
        self, document: SourceDocument, extraction: LLMEventExtraction
    ) -> ParseResult:
        if not extraction.is_event:
            return ParseResult(
                document_id=str(document.id),
                parser=self.name,
                issues=[
                    ParseIssue(
                        code="not_conversion_event",
                        message="The model found no supported asset-conversion event.",
                        severity=IssueSeverity.INFO,
                    )
                ],
            )

        event_type = extraction.event_type
        old_asset = extraction.old_asset
        new_asset = extraction.new_asset
        old_amount = extraction.old_amount
        new_amount = extraction.new_amount
        required = {
            "event_type": event_type,
            "old_asset": old_asset,
            "new_asset": new_asset,
            "old_amount": old_amount,
            "new_amount": new_amount,
        }
        missing = [name for name, value in required.items() if value is None]
        if missing:
            return ParseResult(
                document_id=str(document.id),
                parser=self.name,
                issues=[
                    ParseIssue(
                        code="missing_required_fields",
                        message=f"Model extraction omitted: {', '.join(missing)}",
                        severity=IssueSeverity.ERROR,
                    )
                ],
            )

        assert event_type is not None
        assert old_asset is not None
        assert new_asset is not None
        assert old_amount is not None
        assert new_amount is not None
        try:
            terms = ConversionTerms(
                old_asset=old_asset,
                new_asset=new_asset,
                old_amount=Decimal(old_amount),
                new_amount=Decimal(new_amount),
                effective_at=extraction.effective_at,
                snapshot_at=extraction.snapshot_at,
                conversion_deadline_at=extraction.conversion_deadline_at,
                deposits_suspended_at=extraction.deposits_suspended_at,
                withdrawals_suspended_at=extraction.withdrawals_suspended_at,
            )
        except (InvalidOperation, ValidationError) as error:
            return ParseResult(
                document_id=str(document.id),
                parser=self.name,
                issues=[
                    ParseIssue(
                        code="invalid_extracted_terms",
                        message=str(error)[:500],
                        severity=IssueSeverity.ERROR,
                    )
                ],
            )

        event = AssetEvent(
            event_type=event_type,
            terms=terms,
            source_document_ids={document.id},
            evidence=[
                EventEvidence(quote=item.quote, supports=set(item.supports), locator="llm_quote")
                for item in extraction.evidence
            ],
            confidence=extraction.confidence,
            parser_version=f"{self.name}:{self.model}",
        )
        return ParseResult(document_id=str(document.id), parser=self.name, event=event)

    @staticmethod
    def _output_text(payload: dict[str, Any]) -> str:
        for output in payload.get("output", []):
            if output.get("type") != "message":
                continue
            for content in output.get("content", []):
                if content.get("type") == "refusal":
                    raise LLMProviderError("Model refused event extraction")
                if content.get("type") == "output_text":
                    return str(content["text"])
        raise LLMProviderError("Responses payload did not include output text")
