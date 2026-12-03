"""Offline R1.1 evidence inventory regression tests."""

from ketrika.core.registry import get_source, load_sources
from ketrika.core.registry_evidence import build_report, evidence_gaps


def test_missing_terms_hash_is_reported() -> None:
    source = get_source("wb_rtfp_mdg").model_copy(update={"tos_sha256": None})
    assert "terms_hash_missing_or_invalid" in evidence_gaps(source)


def test_complete_declarations_do_not_prove_operational_readiness() -> None:
    source = get_source("wb_rtfp_mdg").model_copy(
        update={
            "tos_sha256": "a" * 64,
            "tos_url": "https://example.org/terms",
            "tos_checked_at": "2026-12-03T00:00:00Z",
            "robots_checked_at": "2026-12-03T00:00:00Z",
        }
    )
    report = build_report([source])
    assert report["scope"] == "declarations_only"
    row = report["sources"][0]
    assert row["primary_evidence_verified"] is False
    assert row["operational_qualification_confirmed"] is False


def test_invalid_date_hash_and_permission_are_reported() -> None:
    source = get_source("wb_rtfp_mdg").model_copy(
        update={
            "tos_sha256": "not-a-hash",
            "tos_checked_at": "2026-12-03",
            "crawl_permission": "forbidden",
            "redistribution_allowed": "unknown",
            "legal_review_status": "pending",
            "publication_cadence": None,
        }
    )
    assert {
        "terms_hash_missing_or_invalid",
        "terms_date_missing_or_invalid",
        "collection_forbidden",
        "redistribution_unknown",
        "legal_review_unresolved",
        "publication_cadence_missing",
    }.issubset(evidence_gaps(source))


def test_report_is_deterministic_and_preserves_registry() -> None:
    sources = load_sources()
    before = [source.model_dump() for source in sources]
    report = build_report(sources)
    assert report == build_report(list(reversed(sources)))
    assert report["source_count"] == len(sources)
    assert report["sources_with_gaps"] == sum(bool(evidence_gaps(s)) for s in sources)
    assert before == [source.model_dump() for source in sources]
