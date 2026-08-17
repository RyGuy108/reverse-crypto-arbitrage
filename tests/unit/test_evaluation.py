from pathlib import Path

from reverse_crypto.parsing import EventExtractionEvaluator, RuleBasedEventParser
from reverse_crypto.parsing.evaluation import load_evaluation_data


async def test_rule_parser_scores_exactly_on_labeled_fixtures() -> None:
    documents, labels = load_evaluation_data(
        Path("data/samples/announcements.jsonl"),
        Path("data/samples/event_labels.jsonl"),
    )

    report = await EventExtractionEvaluator().evaluate(
        RuleBasedEventParser(), documents, labels
    )

    assert report.examples == 3
    assert report.exact_match_accuracy == 1.0
    assert report.event_detection_accuracy == 1.0

