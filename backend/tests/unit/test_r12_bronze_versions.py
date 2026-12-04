"""Regression coverage for immutable artifact revisions and duplicate batch members."""

from datetime import UTC, datetime
from unittest.mock import Mock
from uuid import uuid4

from ketrika.connectors.base import DiscoveredItem, RawArtifact, RunContext
from ketrika.connectors.runner import record_bronze_artifact
from ketrika.connectors.stages import collect_connector_bronze


def _artifact(digest: str) -> RawArtifact:
    return RawArtifact(
        source_record_id=str(uuid4()),
        object_key=f"bronze/test/{digest}",
        content_sha256=digest,
        mime_type="text/csv",
        url="https://example.org/edition.csv",
        is_new=True,
        http_etag='"revision"',
        http_last_modified="Tue, 01 Dec 2026 00:00:00 GMT",
    )


def test_new_content_same_url_creates_separate_reference() -> None:
    session = Mock()
    session.execute.return_value.scalar_one_or_none.return_value = None
    first = _artifact("a" * 64)
    second = _artifact("b" * 64)
    old, old_new = record_bronze_artifact(session, "test", first, "1.0.0")
    new, new_new = record_bronze_artifact(session, "test", second, "1.0.0")
    assert old_new and new_new
    assert old.source_url == new.source_url
    assert old.source_record_id != new.source_record_id
    assert old.content_sha256 != new.content_sha256
    assert new.http_etag == second.http_etag
    assert new.http_last_modified == second.http_last_modified
    session.execute.return_value.scalar_one_or_none.return_value = old
    existing, is_new = record_bronze_artifact(session, "test", first, "1.0.0")
    assert existing is old and not is_new
    assert session.add.call_count == 2


def test_duplicate_content_is_counted_but_not_repeated_in_batch(monkeypatch) -> None:
    raw = _artifact("a" * 64)
    reference = Mock(
        source_record_id=uuid4(),
        object_key=raw.object_key,
        content_sha256=raw.content_sha256,
        mime_type=raw.mime_type,
        source_url=raw.url,
        published_at=datetime.now(UTC),
    )
    run = Mock(run_id=uuid4(), n_fetched=0, n_new_artifacts=0)
    connector = Mock(source_id="test", parser_version="1.0.0")
    connector.discover.return_value = [
        DiscoveredItem(raw.url),
        DiscoveredItem("https://example.org/copy.csv"),
    ]
    connector.fetch.return_value = raw
    monkeypatch.setattr("ketrika.connectors.stages.authorize_collection", Mock())
    monkeypatch.setattr(
        "ketrika.connectors.runner.ensure_ingestion_run_started", Mock(return_value=run)
    )
    monkeypatch.setattr(
        "ketrika.connectors.runner.record_bronze_artifact",
        Mock(side_effect=[(reference, True), (reference, False)]),
    )
    batch = collect_connector_bronze(connector, RunContext(source_id="test"), Mock())
    assert run.n_fetched == 2
    assert run.n_new_artifacts == 1
    assert len(batch.artifacts) == 1
    assert batch.artifacts[0].source_record_id == str(reference.source_record_id)
