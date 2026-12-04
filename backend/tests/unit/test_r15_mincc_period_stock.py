"""R1.5: explicit time and stock evidence, offline regression cases."""

from datetime import date
from unittest.mock import Mock

import pytest

from ketrika.connectors.base import DiscoveredItem, RawArtifact, RunContext
from ketrika.connectors.mincc_ppn import (
    MinccPpnConnector,
    _extract_metadata,
    _map_stock_status,
)
from ketrika.connectors.records import StockRecord
from ketrika.core.http import FetchResult
from ketrika.core.policy import PolicyStop


@pytest.mark.parametrize(
    "text",
    [
        "Date de publication : 2024-02-01",
        "du 2024-02-30 au 2024-03-01",
        "du 2024-03-01 au 2024-02-01",
        "Sans période",
    ],
)
def test_missing_or_invalid_period_is_not_invented(text: str) -> None:
    assert _extract_metadata(text)[1:] == (None, None)


def test_explicit_period_is_preserved() -> None:
    assert _extract_metadata("du 2024-02-01 au 2024-02-29")[1:] == (
        date(2024, 2, 1),
        date(2024, 2, 29),
    )


@pytest.mark.parametrize("text", ["tsy ampy", "insuffisant"])
def test_shortage_is_not_sufficient(text: str) -> None:
    assert _map_stock_status(text) == "shortage"


def test_volume_alone_does_not_establish_stock_adequacy() -> None:
    store = Mock()
    store.get.return_value = (
        "<html><body><p>Région : Analamanga</p>"
        "<p>du 2024-02-01 au 2024-02-07</p>"
        "<table><tr><th>Produit</th><th>Stock</th></tr>"
        "<tr><td>Riz</td><td>20 tonnes</td></tr></table></body></html>"
    ).encode()
    ctx = RunContext(source_id="mincc_ppn", bronze_store=store)
    artifact = RawArtifact(
        "test", "test.html", "a" * 64, "text/html", "https://example.org/test.html", True
    )
    result = MinccPpnConnector().parse(artifact, ctx)
    stocks = [record for record in result.records if isinstance(record, StockRecord)]
    assert len(stocks) == 1
    assert stocks[0].quantity_value == 20
    assert stocks[0].stock_status == "unknown"


def test_live_discovery_without_client_never_returns_fixture_inventory() -> None:
    with pytest.raises(PolicyStop, match="mincc_catalog_client_required"):
        list(MinccPpnConnector().discover(RunContext(source_id="mincc_ppn")))


@pytest.mark.parametrize("status", [304, 500])
def test_unusable_http_response_is_not_stored(status: int) -> None:
    store = Mock()
    client = Mock()
    url = "https://example.org/test.html"
    client.get.return_value = FetchResult(
        url=url,
        status_code=status,
        content=b"",
        text="",
        headers={},
        is_not_modified=status == 304,
    )
    ctx = RunContext(source_id="mincc_ppn", bronze_store=store, http_client=client)
    with pytest.raises(PolicyStop, match="mincc_document_response_unusable"):
        MinccPpnConnector().fetch(DiscoveredItem(url), ctx)
    store.put.assert_not_called()


def test_pdf_is_not_mislabelled_as_html() -> None:
    client, store = Mock(), Mock()
    ctx = RunContext(source_id="mincc_ppn", http_client=client, bronze_store=store)
    with pytest.raises(PolicyStop, match="mincc_pdf_requires_review"):
        MinccPpnConnector().fetch(DiscoveredItem("https://example.org/test.pdf"), ctx)
    client.get.assert_not_called()
    store.put.assert_not_called()
