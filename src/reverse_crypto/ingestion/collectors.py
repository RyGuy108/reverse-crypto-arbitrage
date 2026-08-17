"""Public announcement collectors for supported exchanges."""

from __future__ import annotations

import html
import logging
import re
import xml.etree.ElementTree as ElementTree
from abc import ABC, abstractmethod
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from typing import Any

import httpx
from pydantic import BaseModel, HttpUrl

from reverse_crypto.domain import AnnouncementSource, SourceDocument

logger = logging.getLogger(__name__)
EVENT_KEYWORDS = re.compile(
    r"\b(token migration|token swap|redenomination|reverse split|token conversion|"
    r"contract migration|network migration)\b",
    re.IGNORECASE,
)


class AnnouncementCandidate(BaseModel):
    source: AnnouncementSource
    url: HttpUrl
    title: str
    published_at: datetime | None = None
    summary: str = ""


class AnnouncementCollector(ABC):
    source: AnnouncementSource

    @abstractmethod
    async def collect(self, *, limit: int = 50) -> list[SourceDocument]:
        """Return relevant announcements as immutable source documents."""


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        cleaned = " ".join(data.split())
        if cleaned:
            self.parts.append(cleaned)

    def text(self) -> str:
        return " ".join(self.parts)


def strip_html(value: str) -> str:
    parser = _TextExtractor()
    parser.feed(html.unescape(value))
    return parser.text()


class RssAnnouncementCollector(AnnouncementCollector):
    """Collect event-related entries from an official RSS or Atom feed."""

    def __init__(
        self,
        *,
        source: AnnouncementSource,
        feed_url: str,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.source = source
        self.feed_url = feed_url
        self._client = client

    async def collect(self, *, limit: int = 50) -> list[SourceDocument]:
        owns_client = self._client is None
        client = self._client or httpx.AsyncClient(timeout=20, follow_redirects=True)
        try:
            response = await client.get(self.feed_url)
            response.raise_for_status()
            candidates = self._parse_feed(response.text)
            relevant = [item for item in candidates if EVENT_KEYWORDS.search(item.title)]
            documents: list[SourceDocument] = []
            for candidate in relevant[:limit]:
                body = await self._fetch_article(client, str(candidate.url), candidate.summary)
                documents.append(
                    SourceDocument.from_text(
                        source=self.source,
                        url=str(candidate.url),
                        title=candidate.title,
                        published_at=candidate.published_at,
                        raw_text=body,
                    )
                )
            return documents
        finally:
            if owns_client:
                await client.aclose()

    def _parse_feed(self, content: str) -> list[AnnouncementCandidate]:
        root = ElementTree.fromstring(content)
        candidates: list[AnnouncementCandidate] = []
        for item in root.findall(".//item"):
            title = item.findtext("title", default="").strip()
            link = item.findtext("link", default="").strip()
            summary = item.findtext("description", default="")
            published_at = self._parse_rss_date(item.findtext("pubDate"))
            if title and link:
                candidates.append(
                    AnnouncementCandidate.model_validate(
                        {
                            "source": self.source,
                            "url": link,
                            "title": title,
                            "summary": strip_html(summary),
                            "published_at": published_at,
                        }
                    )
                )

        atom = "{http://www.w3.org/2005/Atom}"
        for entry in root.findall(f".//{atom}entry"):
            title = entry.findtext(f"{atom}title", default="").strip()
            link_element = entry.find(f"{atom}link")
            link = link_element.attrib.get("href", "") if link_element is not None else ""
            summary = entry.findtext(f"{atom}summary", default="")
            published_at = self._parse_iso_date(entry.findtext(f"{atom}published"))
            if title and link:
                candidates.append(
                    AnnouncementCandidate.model_validate(
                        {
                            "source": self.source,
                            "url": link,
                            "title": title,
                            "summary": strip_html(summary),
                            "published_at": published_at,
                        }
                    )
                )
        return candidates

    @staticmethod
    async def _fetch_article(
        client: httpx.AsyncClient, url: str, fallback: str
    ) -> str:
        try:
            response = await client.get(url)
            response.raise_for_status()
            text = strip_html(response.text)
            return text if len(text) >= 20 else fallback
        except httpx.HTTPError:
            logger.warning("article_fetch_failed", extra={"url": url})
            return fallback or "Article body unavailable; title retained for manual review."

    @staticmethod
    def _parse_rss_date(value: str | None) -> datetime | None:
        if not value:
            return None
        parsed = parsedate_to_datetime(value)
        return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)

    @staticmethod
    def _parse_iso_date(value: str | None) -> datetime | None:
        if not value:
            return None
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)


class CoinbaseBlogCollector(RssAnnouncementCollector):
    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        super().__init__(
            source=AnnouncementSource.COINBASE,
            feed_url="https://www.coinbase.com/blog/rss.xml",
            client=client,
        )


class KrakenBlogCollector(RssAnnouncementCollector):
    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        super().__init__(
            source=AnnouncementSource.KRAKEN,
            feed_url="https://blog.kraken.com/feed",
            client=client,
        )


class BinanceAnnouncementCollector(AnnouncementCollector):
    """Collect Binance asset-update announcements from its public CMS endpoints."""

    source = AnnouncementSource.BINANCE
    catalog_url = (
        "https://www.binance.com/bapi/composite/v1/public/cms/article/catalog/list/query"
    )
    detail_url = "https://www.binance.com/bapi/composite/v1/public/cms/article/detail/query"

    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        self._client = client

    async def collect(self, *, limit: int = 50) -> list[SourceDocument]:
        owns_client = self._client is None
        client = self._client or httpx.AsyncClient(timeout=20, follow_redirects=True)
        try:
            response = await client.get(
                self.catalog_url,
                params={"type": 1, "pageNo": 1, "pageSize": max(limit * 4, 50), "catalogId": 48},
            )
            response.raise_for_status()
            articles = self._articles_from_payload(response.json())
            relevant = [
                item
                for item in articles
                if EVENT_KEYWORDS.search(str(item.get("title", "")))
            ]
            documents: list[SourceDocument] = []
            for article in relevant[:limit]:
                code = str(article["code"])
                detail = await client.get(self.detail_url, params={"articleCode": code})
                detail.raise_for_status()
                data = detail.json().get("data", {})
                raw_text = strip_html(
                    str(data.get("body") or article.get("summary") or article["title"])
                )
                documents.append(
                    SourceDocument.from_text(
                        source=self.source,
                        url=f"https://www.binance.com/en/support/announcement/detail/{code}",
                        title=str(article["title"]),
                        published_at=self._from_epoch(article.get("releaseDate")),
                        raw_text=raw_text,
                    )
                )
            return documents
        finally:
            if owns_client:
                await client.aclose()

    @staticmethod
    def _articles_from_payload(payload: dict[str, Any]) -> list[dict[str, Any]]:
        catalogs = payload.get("data", {}).get("catalogs", [])
        return [article for catalog in catalogs for article in catalog.get("articles", [])]

    @staticmethod
    def _from_epoch(value: object) -> datetime | None:
        if not isinstance(value, int | float):
            return None
        timestamp = value / 1_000 if value > 10_000_000_000 else value
        return datetime.fromtimestamp(timestamp, tz=UTC)
