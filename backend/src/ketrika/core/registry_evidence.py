"""Offline inventory of declared source evidence; never authorizes collection."""

from __future__ import annotations

import argparse
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from ketrika.core.models.source import SourceDefinition
from ketrika.core.registry import load_sources


def _dated(value: datetime | str | None) -> bool:
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value)
        except ValueError:
            return False
    return value is not None and value.utcoffset() is not None


def _http_url(value: str | None) -> bool:
    if not value:
        return False
    try:
        parts = urlsplit(value)
        return (
            parts.scheme in {"http", "https"}
            and bool(parts.hostname)
            and parts.username is None
            and parts.password is None
        )
    except ValueError:
        return False


def evidence_gaps(source: SourceDefinition) -> list[str]:
    """Report declaration gaps without inspecting remote evidence or granting rights."""
    gaps: list[str] = []
    for index, entry in enumerate(source.entrypoints):
        if not _http_url(entry.url) or not entry.verified or not _dated(entry.verified_at):
            gaps.append(f"entrypoint_{index}_unverified")
    if not _http_url(source.tos_url):
        gaps.append("terms_url_missing_or_invalid")
    if not _dated(source.tos_checked_at):
        gaps.append("terms_date_missing_or_invalid")
    if not re.fullmatch(r"[0-9a-fA-F]{64}", source.tos_sha256 or ""):
        gaps.append("terms_hash_missing_or_invalid")
    if not _dated(source.robots_checked_at):
        gaps.append("robots_date_missing_or_invalid")
    if source.licence.strip().casefold() in {"", "à vérifier", "unknown", "inconnue"}:
        gaps.append("licence_unspecified")
    if source.redistribution_allowed == "unknown":
        gaps.append("redistribution_unknown")
    if source.legal_review_status in {"pending", "rejected"}:
        gaps.append("legal_review_unresolved")
    if source.crawl_permission == "forbidden":
        gaps.append("collection_forbidden")
    for field in ("collection_cadence", "observation_cadence", "publication_cadence"):
        if getattr(source, field) is None:
            gaps.append(f"{field}_missing")
    return gaps


def build_report(sources: list[SourceDefinition]) -> dict[str, Any]:
    """Return a deterministic inventory, not a certificate of legal or live readiness."""
    rows = []
    for source in sorted(sources, key=lambda item: item.source_id):
        gaps = evidence_gaps(source)
        rows.append(
            {
                "source_id": source.source_id,
                "declared_status": source.status,
                "declared_legal_review": source.legal_review_status,
                "declaration_gaps": gaps,
                "primary_evidence_verified": False,
                "operational_qualification_confirmed": False,
            }
        )
    return {
        "scope": "declarations_only",
        "source_count": len(rows),
        "sources_with_gaps": sum(bool(row["declaration_gaps"]) for row in rows),
        "sources": rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", type=Path, default=None)
    args = parser.parse_args()
    print(json.dumps(build_report(load_sources(args.registry)), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
