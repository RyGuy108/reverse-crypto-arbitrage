"""High-precision deterministic extraction for common conversion language."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation

from reverse_crypto.domain import (
    AssetEvent,
    ConversionTerms,
    EventEvidence,
    EventType,
    SourceDocument,
)
from reverse_crypto.parsing.base import IssueSeverity, ParseIssue, ParseResult

AMOUNT = r"(?P<{name}>\d[\d,]*(?:\.\d+)?)"
SYMBOL = r"(?P<{name}>[A-Z0-9](?:[A-Z0-9._-]{{0,18}}[A-Z0-9])?)"
RATIO_PATTERNS = (
    re.compile(
        rf"{AMOUNT.format(name='old_amount')}\s+{SYMBOL.format(name='old_asset')}\s+"
        rf"(?:will\s+be\s+)?(?:converted|migrated|swapped)\s+(?:into|to|for)\s+"
        rf"{AMOUNT.format(name='new_amount')}\s+{SYMBOL.format(name='new_asset')}",
        re.IGNORECASE,
    ),
    re.compile(
        rf"{AMOUNT.format(name='old_amount')}\s+{SYMBOL.format(name='old_asset')}\s*"
        rf"(?:=|:)\s*{AMOUNT.format(name='new_amount')}\s+"
        rf"{SYMBOL.format(name='new_asset')}",
        re.IGNORECASE,
    ),
    re.compile(
        rf"(?:receive|receives|credited(?:\s+with)?)\s+"
        rf"{AMOUNT.format(name='new_amount')}\s+{SYMBOL.format(name='new_asset')}\s+"
        rf"(?:for\s+each|per)\s+{AMOUNT.format(name='old_amount')}\s+"
        rf"{SYMBOL.format(name='old_asset')}",
        re.IGNORECASE,
    ),
    re.compile(
        rf"{AMOUNT.format(name='old_amount')}\s+{SYMBOL.format(name='old_asset')}\s+"
        rf"will\s+become\s+{AMOUNT.format(name='new_amount')}\s+"
        rf"{SYMBOL.format(name='new_asset')}",
        re.IGNORECASE,
    ),
)
DATE_TIME_PATTERN = re.compile(
    r"(?P<date>20\d{2}-\d{2}-\d{2})"
    r"(?:\s+(?:at\s+)?(?P<time>\d{1,2}:\d{2})(?::\d{2})?\s*(?P<zone>UTC|Z)?)?",
    re.IGNORECASE,
)
SENTENCE_PATTERN = re.compile(r"[^.!?]+[.!?]?")

EVENT_TYPE_TERMS: tuple[tuple[EventType, tuple[str, ...]], ...] = (
    (EventType.REDENOMINATION, ("redenomination", "redenominate")),
    (EventType.REVERSE_SPLIT, ("reverse split", "token consolidation")),
    (EventType.DELISTING_CONVERSION, ("delisting conversion", "automatically convert")),
    (EventType.TOKEN_MIGRATION, ("token migration", "contract migration", "migrate")),
    (EventType.TOKEN_SWAP, ("token swap", "swap")),
)


class RuleBasedEventParser:
    """Extract only fields supported by explicit announcement language."""

    name = "rules-v1"

    async def parse(self, document: SourceDocument) -> ParseResult:
        text = f"{document.title}. {document.raw_text}"
        event_type = self._event_type(text)
        ratio_match = None
        for pattern in RATIO_PATTERNS:
            ratio_match = pattern.search(text)
            if ratio_match:
                break
        issues: list[ParseIssue] = []
        if ratio_match is None:
            issues.append(
                ParseIssue(
                    code="ratio_not_found",
                    message="No explicit conversion ratio was found.",
                    severity=IssueSeverity.ERROR,
                )
            )
            return ParseResult(document_id=str(document.id), parser=self.name, issues=issues)

        try:
            values = ratio_match.groupdict()
            old_amount = self._decimal(values["old_amount"])
            new_amount = self._decimal(values["new_amount"])
        except (InvalidOperation, KeyError) as error:
            issues.append(
                ParseIssue(
                    code="invalid_ratio",
                    message=f"The stated conversion ratio could not be normalized: {error}",
                    severity=IssueSeverity.ERROR,
                )
            )
            return ParseResult(document_id=str(document.id), parser=self.name, issues=issues)

        timeline, date_evidence = self._extract_timeline(document.raw_text)
        evidence = [
            EventEvidence(
                quote=self._bounded_quote(text, ratio_match.start(), ratio_match.end()),
                supports={"terms.old_asset", "terms.new_asset", "terms.ratio"},
                locator="conversion ratio",
            ),
            *date_evidence,
        ]
        confidence = min(0.99, 0.72 + (0.12 if event_type else 0) + (0.08 if timeline else 0))
        if event_type is None:
            event_type = EventType.TOKEN_SWAP
            issues.append(
                ParseIssue(
                    code="event_type_inferred",
                    message="Used token_swap because no more specific event term was found.",
                    severity=IssueSeverity.WARNING,
                )
            )

        terms = ConversionTerms(
            old_asset=values["old_asset"],
            new_asset=values["new_asset"],
            old_amount=old_amount,
            new_amount=new_amount,
            **timeline,
        )
        event = AssetEvent(
            event_type=event_type,
            terms=terms,
            source_document_ids={document.id},
            evidence=evidence,
            confidence=confidence,
            parser_version=self.name,
        )
        return ParseResult(
            document_id=str(document.id), parser=self.name, event=event, issues=issues
        )

    @staticmethod
    def _event_type(text: str) -> EventType | None:
        lowered = text.lower()
        for event_type, terms in EVENT_TYPE_TERMS:
            if any(term in lowered for term in terms):
                return event_type
        return None

    def _extract_timeline(
        self, text: str
    ) -> tuple[dict[str, datetime], list[EventEvidence]]:
        timeline: dict[str, datetime] = {}
        evidence: list[EventEvidence] = []
        for sentence_match in SENTENCE_PATTERN.finditer(text):
            sentence = sentence_match.group().strip()
            date_match = DATE_TIME_PATTERN.search(sentence)
            if not date_match:
                continue
            target = self._timeline_field(sentence.lower())
            if target is None or target in timeline:
                continue
            parsed = self._date(date_match)
            timeline[target] = parsed
            evidence.append(
                EventEvidence(
                    quote=sentence[:1_000], supports={f"terms.{target}"}, locator="timeline"
                )
            )
        return timeline, evidence

    @staticmethod
    def _timeline_field(sentence: str) -> str | None:
        if "deposit" in sentence and ("suspend" in sentence or "close" in sentence):
            return "deposits_suspended_at"
        if "withdraw" in sentence and ("suspend" in sentence or "close" in sentence):
            return "withdrawals_suspended_at"
        if "snapshot" in sentence:
            return "snapshot_at"
        if "deadline" in sentence or "conversion period ends" in sentence:
            return "conversion_deadline_at"
        if any(
            term in sentence
            for term in ("effective", "completed", "trading", "will open", "becomes")
        ):
            return "effective_at"
        return None

    @staticmethod
    def _date(match: re.Match[str]) -> datetime:
        time = match.group("time") or "00:00"
        return datetime.strptime(f"{match.group('date')} {time}", "%Y-%m-%d %H:%M").replace(
            tzinfo=UTC
        )

    @staticmethod
    def _decimal(value: str) -> Decimal:
        return Decimal(value.replace(",", ""))

    @staticmethod
    def _bounded_quote(text: str, start: int, end: int) -> str:
        left = max(0, start - 100)
        right = min(len(text), end + 100)
        return " ".join(text[left:right].split())[:1_000]
