"""Catalogue guards: no fabricated freshness or cross-domain redirects."""

from unittest.mock import Mock

import httpx
import pytest

from ketrika.connectors.base import RunContext
from ketrika.connectors.discovery import (
    CatalogDiscoveryEngine,
    DiscoveryResult,
    DiscoveryStatus,
    classify_ingestion_outcome,
)
from ketrika.connectors.instat_nipc import InstatNipcConnector
from ketrika.core.http import FetchResult, PoliteHttpClient
from ketrika.core.http_budget import MemoryBudgetBackend
from ketrika.core.policy import PolicyEngine, PolicyStop


def test_catalog_304_requires_existing_inventory(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "ketrika.connectors.discovery.validate_candidate_url", lambda url, **kwargs: url
    )
    client = Mock()
    client.get.return_value = FetchResult(
        url="https://example.org/feed",
        status_code=304,
        content=b"",
        text="",
        headers={},
        is_not_modified=True,
    )
    result = CatalogDiscoveryEngine("test", http_client=client).discover_rss_editions(
        "https://example.org/feed", etag='"old"'
    )
    assert client.get.call_count == 2
    assert client.get.call_args.kwargs["etag"] is None
    assert result.status == DiscoveryStatus.DISCOVERY_FAILED
    assert result.error == "http_304_without_catalog_snapshot"


def test_catalog_redirect_cannot_escape_allowlist(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HTTP_OFFLINE", "0")
    requests: list[str] = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(str(request.url))
        return httpx.Response(302, headers={"Location": "https://other.example.org/feed"})

    policy = PolicyEngine()
    policy.set_robots_txt("https://allowed.example.org", "User-agent: *\nDisallow:\n")
    with PoliteHttpClient(
        policy_engine=policy,
        budget_backend=MemoryBudgetBackend(),
        transport=httpx.MockTransport(respond),
        sleep=lambda _: None,
    ) as client:
        with pytest.raises(PolicyStop, match="http_domain_not_allowed"):
            client.get(
                "https://allowed.example.org/feed", allowed_domains=["allowed.example.org"]
            )
    assert requests == ["https://allowed.example.org/feed"]


def test_instat_empty_catalog_does_not_invent_sample(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        CatalogDiscoveryEngine,
        "discover_html_editions",
        lambda *args, **kwargs: DiscoveryResult(
            status=DiscoveryStatus.NO_NEW_EDITION,
            source_id="instat_nipc",
            catalog_url="https://example.org/catalog",
            pages_scanned=1,
        ),
    )
    context = RunContext(source_id="instat_nipc", http_client=Mock())
    with pytest.raises(PolicyStop, match="instat_catalog_no_verified_editions"):
        list(InstatNipcConnector().discover(context))


def test_empty_catalog_is_not_confirmed_unchanged(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "ketrika.connectors.discovery.validate_candidate_url", lambda url, **kwargs: url
    )
    client = Mock()
    client.get.return_value = FetchResult(
        url="https://example.org/catalog",
        status_code=200,
        content=b"<html></html>",
        text="<html></html>",
        headers={},
    )
    result = CatalogDiscoveryEngine("test", http_client=client).discover_html_editions(
        "https://example.org/catalog", r"\.csv$"
    )
    assert result.status == DiscoveryStatus.EMPTY_PARSING
    assert classify_ingestion_outcome(result) == "empty_parsing"
