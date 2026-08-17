"""Small, reproducible evaluation harness for event extraction."""

import json
from decimal import Decimal
from pathlib import Path

from pydantic import BaseModel, Field

from reverse_crypto.domain import EventType, SourceDocument
from reverse_crypto.parsing.base import EventParser


class EventLabel(BaseModel):
    document_id: str
    event_type: EventType
    old_asset: str
    new_asset: str
    conversion_factor: Decimal


class EvaluationReport(BaseModel):
    parser: str
    examples: int
    event_detection_accuracy: float = Field(ge=0, le=1)
    event_type_accuracy: float = Field(ge=0, le=1)
    asset_pair_accuracy: float = Field(ge=0, le=1)
    conversion_factor_accuracy: float = Field(ge=0, le=1)
    exact_match_accuracy: float = Field(ge=0, le=1)


class EventExtractionEvaluator:
    async def evaluate(
        self,
        parser: EventParser,
        documents: list[SourceDocument],
        labels: list[EventLabel],
    ) -> EvaluationReport:
        labels_by_id = {label.document_id: label for label in labels}
        counts = {"detected": 0, "type": 0, "pair": 0, "factor": 0, "exact": 0}
        evaluated = 0
        for document in documents:
            label = labels_by_id.get(str(document.id))
            if label is None:
                continue
            evaluated += 1
            result = await parser.parse(document)
            if result.event is None:
                continue
            counts["detected"] += 1
            type_match = result.event.event_type == label.event_type
            pair_match = (
                result.event.terms.old_asset == label.old_asset
                and result.event.terms.new_asset == label.new_asset
            )
            factor_match = result.event.terms.conversion_factor == label.conversion_factor
            counts["type"] += type_match
            counts["pair"] += pair_match
            counts["factor"] += factor_match
            counts["exact"] += type_match and pair_match and factor_match

        if evaluated == 0:
            raise ValueError("no labeled documents were available for evaluation")
        return EvaluationReport(
            parser=parser.name,
            examples=evaluated,
            event_detection_accuracy=counts["detected"] / evaluated,
            event_type_accuracy=counts["type"] / evaluated,
            asset_pair_accuracy=counts["pair"] / evaluated,
            conversion_factor_accuracy=counts["factor"] / evaluated,
            exact_match_accuracy=counts["exact"] / evaluated,
        )


def load_evaluation_data(
    documents_path: Path, labels_path: Path
) -> tuple[list[SourceDocument], list[EventLabel]]:
    documents = [
        SourceDocument.model_validate(json.loads(line))
        for line in documents_path.read_text().splitlines()
        if line.strip()
    ]
    labels = [
        EventLabel.model_validate(json.loads(line))
        for line in labels_path.read_text().splitlines()
        if line.strip()
    ]
    return documents, labels

