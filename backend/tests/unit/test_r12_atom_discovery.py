"""Regression tests for Atom catalogue discovery without network access."""

from datetime import UTC, datetime
from unittest.mock import Mock

from ketrika.connectors.discovery import CatalogDiscoveryEngine, DiscoveryStatus
from ketrika.core.http import FetchResult


def test_atom_alternate_links_dates_and_duplicate_editions(monkeypatch) -> None:
    feed = """<feed xmlns="http://www.w3.org/2005/Atom">
      <entry><title>First</title><link rel="self" href="/internal"/>
        <link rel="alternate" href="/edition.csv"/>
        <updated>2026-12-01T12:00:00Z</updated></entry>
      <entry><title>Duplicate</title><link href="/edition.csv"/></entry>
      <entry><title>Other</title><link href="/other.csv"/>
        <updated>2026-12-02T12:00:00</updated></entry>
    </feed>"""
    monkeypatch.setattr(
        "ketrika.connectors.discovery.validate_candidate_url",
        lambda url, **kwargs: url,
    )
    client = Mock()
    client.get.return_value = FetchResult(
        url="https://example.org/feed",
        status_code=200,
        content=feed.encode(),
        text=feed,
        headers={},
    )
    result = CatalogDiscoveryEngine("test", http_client=client).discover_rss_editions(
        "https://example.org/feed"
    )
    assert result.status == DiscoveryStatus.NEW_EDITIONS_AVAILABLE
    assert result.new_editions_count == 2
    assert [edition.url for edition in result.editions] == [
        "https://example.org/edition.csv",
        "https://example.org/other.csv",
    ]
    assert result.editions[0].title == "First"
    assert result.editions[0].published_at == datetime(2026, 12, 1, 12, tzinfo=UTC)
    assert result.editions[1].published_at is None
