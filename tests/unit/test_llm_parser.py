import json
from pathlib import Path

import httpx
import respx

from reverse_crypto.domain import SourceDocument
from reverse_crypto.parsing import OpenAIEventParser


def sample_document() -> SourceDocument:
    first_line = Path("data/samples/announcements.jsonl").read_text().splitlines()[0]
    return SourceDocument.model_validate(json.loads(first_line))


@respx.mock
async def test_llm_parser_uses_responses_structured_output() -> None:
    endpoint = "https://api.openai.test/v1/responses"
    route = respx.post(endpoint).mock(
        return_value=httpx.Response(
            200,
            json={
                "output": [
                    {
                        "type": "message",
                        "content": [
                            {
                                "type": "output_text",
                                "text": json.dumps(
                                    {
                                        "is_event": True,
                                        "event_type": "token_migration",
                                        "old_asset": "MKR",
                                        "new_asset": "SKY",
                                        "old_amount": "1",
                                        "new_amount": "24000",
                                        "effective_at": "2025-09-17T08:00:00Z",
                                        "snapshot_at": None,
                                        "conversion_deadline_at": None,
                                        "deposits_suspended_at": "2025-09-15T03:00:00Z",
                                        "withdrawals_suspended_at": "2025-09-15T03:00:00Z",
                                        "evidence": [
                                            {
                                                "quote": (
                                                    "Each 1 MKR will be converted into "
                                                    "24,000 SKY."
                                                ),
                                                "supports": [
                                                    "old_asset",
                                                    "new_asset",
                                                    "old_amount",
                                                    "new_amount",
                                                ],
                                            }
                                        ],
                                        "confidence": 0.97,
                                    }
                                ),
                            }
                        ],
                    }
                ]
            },
        )
    )
    parser = OpenAIEventParser(
        api_key="test-key", model="test-model", base_url="https://api.openai.test/v1"
    )

    result = await parser.parse(sample_document())

    assert result.succeeded
    assert result.event is not None
    assert result.event.terms.conversion_factor == 24_000
    request = route.calls[0].request
    payload = json.loads(request.content)
    assert payload["text"]["format"]["type"] == "json_schema"
    assert payload["text"]["format"]["strict"] is True
    assert request.headers["Authorization"] == "Bearer test-key"


@respx.mock
async def test_llm_parser_rejects_incomplete_event() -> None:
    respx.post("https://api.openai.test/v1/responses").mock(
        return_value=httpx.Response(
            200,
            json={
                "output": [
                    {
                        "type": "message",
                        "content": [
                            {
                                "type": "output_text",
                                "text": json.dumps(
                                    {
                                        "is_event": True,
                                        "event_type": "token_swap",
                                        "old_asset": "ABC",
                                        "new_asset": "XYZ",
                                        "old_amount": None,
                                        "new_amount": None,
                                        "effective_at": None,
                                        "snapshot_at": None,
                                        "conversion_deadline_at": None,
                                        "deposits_suspended_at": None,
                                        "withdrawals_suspended_at": None,
                                        "evidence": [],
                                        "confidence": 0.5,
                                    }
                                ),
                            }
                        ],
                    }
                ]
            },
        )
    )
    parser = OpenAIEventParser(api_key="test", base_url="https://api.openai.test/v1")

    result = await parser.parse(sample_document())

    assert not result.succeeded
    assert result.issues[0].code == "missing_required_fields"
