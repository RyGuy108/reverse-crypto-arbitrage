import httpx
import respx

from reverse_crypto.ingestion.collectors import (
    BinanceAnnouncementCollector,
    KrakenBlogCollector,
)


@respx.mock
async def test_rss_collector_filters_and_hydrates_event_entries() -> None:
    feed_url = "https://blog.kraken.com/feed"
    article_url = "https://blog.kraken.com/product/example-token-swap"
    respx.get(feed_url).mock(
        return_value=httpx.Response(
            200,
            text=f"""<?xml version="1.0"?>
            <rss><channel><item>
              <title>Supporting the ABC token swap</title>
              <link>{article_url}</link>
              <pubDate>Wed, 04 Sep 2024 10:00:00 +0000</pubDate>
              <description>ABC becomes XYZ.</description>
            </item><item>
              <title>Quarterly company update</title>
              <link>https://blog.kraken.com/company/update</link>
            </item></channel></rss>""",
        )
    )
    respx.get(article_url).mock(
        return_value=httpx.Response(200, text="<article>1 ABC will convert to 10 XYZ.</article>")
    )

    documents = await KrakenBlogCollector().collect()

    assert len(documents) == 1
    assert documents[0].title == "Supporting the ABC token swap"
    assert "1 ABC will convert" in documents[0].raw_text


@respx.mock
async def test_binance_collector_uses_public_catalog_and_detail_endpoints() -> None:
    collector = BinanceAnnouncementCollector()
    respx.get(collector.catalog_url).mock(
        return_value=httpx.Response(
            200,
            json={
                "data": {
                    "catalogs": [
                        {
                            "articles": [
                                {
                                    "code": "abc123",
                                    "title": "Binance Will Support the ABC Token Migration",
                                    "releaseDate": 1_725_441_600_000,
                                }
                            ]
                        }
                    ]
                }
            },
        )
    )
    respx.get(collector.detail_url).mock(
        return_value=httpx.Response(
            200,
            json={"data": {"body": "<p>100 ABC will become 1 XYZ.</p>"}},
        )
    )

    documents = await collector.collect(limit=5)

    assert len(documents) == 1
    assert documents[0].source == "binance"
    assert documents[0].raw_text == "100 ABC will become 1 XYZ."

