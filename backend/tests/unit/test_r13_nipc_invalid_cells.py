"""Invalid cells must not poison or silently disappear from valid CPI series."""

from unittest.mock import Mock

from ketrika.connectors.base import RawArtifact, RunContext
from ketrika.connectors.instat_nipc import InstatNipcConnector
from ketrika.connectors.records import CpiRecord


def test_partial_nipc_document_preserves_valid_records_and_reports_invalid_cells() -> None:
    bronze = Mock()
    bronze.get.return_value = (
        b"Base 2016 = 100\n"
        b"Mois,Indice General\n"
        b"2024-01,123.4\n"
        b"2024-13,125\n"
        b"2024-02,NaN\n"
        b"2024-03,inf\n"
        b"2024-04,0\n"
        b"2024-05,ND\n"
        b"2024-06,126.5\n"
    )
    result = InstatNipcConnector().parse(
        RawArtifact(
            source_record_id="test",
            object_key="fixture",
            content_sha256="a" * 64,
            mime_type="text/csv",
            url="https://example.org/nipc.csv",
            is_new=True,
        ),
        RunContext(source_id="instat_nipc", bronze_store=bronze),
    )
    assert len(result.records) == 2
    records = [record for record in result.records if isinstance(record, CpiRecord)]
    assert [record.index_value for record in records] == [123.4, 126.5]
    assert [issue["kind"] for issue in result.issues] == [
        "invalid_period",
        "invalid_index_value",
        "invalid_index_value",
        "invalid_index_value",
    ]
