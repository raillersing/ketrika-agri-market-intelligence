"""PostgreSQL-backed request quotas shared across API worker processes."""

from __future__ import annotations

import hashlib
from math import ceil

from sqlalchemy import text

from ketrika.core.db import get_session


class PostgresRateLimiter:
    """Serialized sliding window, with bounded cardinality and no local fallback."""

    default_limit = 60
    window_seconds = 60.0
    max_clients = 10000

    def check(self, key: str, limit: int | None = None) -> tuple[bool, int, int]:
        max_requests = min(limit or self.default_limit, self.default_limit)
        if max_requests < 1:
            raise ValueError("Rate limit must be positive")
        digest = hashlib.sha256(key.encode()).hexdigest()
        with get_session() as session:
            session.execute(text("SET LOCAL lock_timeout = '2s'"))
            session.execute(text("SET LOCAL statement_timeout = '5s'"))
            # Global admission lock ensures capacity cannot be exceeded by concurrent workers.
            session.execute(text("SELECT pg_advisory_xact_lock(701, 3)"))
            now = float(
                session.execute(text("SELECT extract(epoch FROM clock_timestamp())")).scalar_one()
            )
            cutoff = now - self.window_seconds
            session.execute(
                text("DELETE FROM auth.request_quota WHERE last_accepted <= :cutoff"),
                {"cutoff": cutoff},
            )
            row = session.execute(
                text("SELECT accepted_at FROM auth.request_quota WHERE client_digest = :digest"),
                {"digest": digest},
            ).first()
            if row is None:
                count = session.execute(
                    text("SELECT count(*) FROM auth.request_quota")
                ).scalar_one()
                if count >= self.max_clients:
                    oldest = session.execute(
                        text("SELECT min(last_accepted) FROM auth.request_quota")
                    ).scalar_one()
                    return False, 0, max(1, ceil(float(oldest) + self.window_seconds - now))
            timestamps = [float(ts) for ts in row[0] if ts > cutoff] if row else []
            if len(timestamps) >= max_requests:
                return False, 0, max(1, ceil(timestamps[0] + self.window_seconds - now))
            timestamps.append(now)
            session.execute(
                text("""
                    INSERT INTO auth.request_quota (client_digest, accepted_at, last_accepted)
                    VALUES (:digest, CAST(:timestamps AS double precision[]), :now)
                    ON CONFLICT (client_digest) DO UPDATE
                    SET accepted_at = EXCLUDED.accepted_at,
                        last_accepted = EXCLUDED.last_accepted
                """),
                {"digest": digest, "timestamps": timestamps, "now": now},
            )
            return True, max_requests - len(timestamps), 0
