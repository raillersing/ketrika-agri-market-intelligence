"""ODR discovery and period guard regression tests (no external requests)."""

from datetime import UTC, date, datetime
from unittest.mock import Mock

import pytest

from ketrika.connectors.base import RawArtifact, RunContext
from ketrika.connectors.discovery import CatalogDiscoveryEngine, DiscoveryResult, DiscoveryStatus
from ketrika.connectors.miasa_odr import MiasaOdrConnector, _parse_bulletin_metadata
from ketrika.core.policy import PolicyStop


@pytest.mark.parametrize("period", ["Inconnu 2024", "Janvier 0000", ""])
def test_unknown_observation_period_is_not_invented(period: str) -> None:
    assert _parse_bulletin_metadata(f"BULLETIN N° 1 Période : {period}") == (
        1,
        None,
        None,
    )


def test_document_period_preserves_leap_year() -> None:
    assert _parse_bulletin_metadata("BULLETIN N° 1 Période : Février 2024") == (
        1,
        date(2024, 2, 1),
        date(2024, 2, 29),
    )


@pytest.mark.parametrize(
    "status,reason",
    [
        (DiscoveryStatus.DISCOVERY_FAILED, "odr_catalog_discovery_failed"),
        (DiscoveryStatus.NO_NEW_EDITION, "odr_catalog_no_verified_editions"),
    ],
)
def test_catalog_never_falls_back_to_fixed_editions(
    monkeypatch: pytest.MonkeyPatch, status: DiscoveryStatus, reason: str
) -> None:
    monkeypatch.setattr(
        CatalogDiscoveryEngine,
        "discover_html_editions",
        Mock(return_value=DiscoveryResult(status, "miasa_odr", "https://example.org", 1)),
    )
    ctx = RunContext(source_id="miasa_odr", http_client=Mock())
    with pytest.raises(PolicyStop, match=reason):
        list(MiasaOdrConnector().discover(ctx))


def test_publication_date_is_not_observation_period(monkeypatch: pytest.MonkeyPatch) -> None:
    page = Mock(page_num=1, text="BULLETIN N° 7")
    monkeypatch.setattr(
        "ketrika.connectors.miasa_odr.extract_pdf_pages", Mock(return_value=[page])
    )
    monkeypatch.setattr("ketrika.connectors.miasa_odr.is_scanned_pdf", Mock(return_value=False))
    pdf = Mock()
    pdf.pages = [Mock()]
    pdf.pages[0].extract_tables.return_value = [
        [["Producteur", "Paddy"], ["Antananarivo", "1500"]]
    ]
    manager = Mock()
    manager.__enter__ = Mock(return_value=pdf)
    manager.__exit__ = Mock(return_value=False)
    monkeypatch.setattr("ketrika.connectors.miasa_odr.pdfplumber.open", Mock(return_value=manager))
    store = Mock()
    store.get.return_value = b"test-only"
    ctx = RunContext(source_id="miasa_odr", bronze_store=store)
    artifact = RawArtifact(
        "test",
        "test.pdf",
        "a" * 64,
        "application/pdf",
        "https://example.org/bulletin.pdf",
        True,
        datetime(2024, 3, 1, tzinfo=UTC),
    )
    result = MiasaOdrConnector(dual_extraction=False).parse(artifact, ctx)
    assert not result.records
    assert result.issues == [{"kind": "observation_period_unverified"}]
