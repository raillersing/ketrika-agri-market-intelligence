"""Real isolated PostgreSQL quota checks across independent limiter instances."""

import os
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from sqlalchemy import text

from ketrika.api.shared_rate_limit import PostgresRateLimiter
from ketrika.core.db import get_session
from ketrika.core.qualification import validate_environment


@pytest.mark.integration
def test_shared_quota_concurrent_admission() -> None:
    validate_environment(os.environ)
    key = f"test:{uuid4().hex}"

    def attempt(_: int) -> bool:
        return PostgresRateLimiter().check(key, limit=8)[0]

    with ThreadPoolExecutor(max_workers=4) as executor:
        results = list(executor.map(attempt, range(16)))
    assert sum(results) == 8
    assert PostgresRateLimiter().check(key, limit=8)[0] is False


@pytest.mark.integration
def test_expired_shared_quota_is_released() -> None:
    validate_environment(os.environ)
    import hashlib

    key = f"test:{uuid4().hex}"
    limiter = PostgresRateLimiter()
    assert limiter.check(key, limit=1)[0]
    assert not limiter.check(key, limit=1)[0]
    digest = hashlib.sha256(key.encode()).hexdigest()
    with get_session() as session:
        session.execute(
            text("""
                UPDATE auth.request_quota
                SET last_accepted = 0, accepted_at = ARRAY[0::double precision]
                WHERE client_digest = :digest
            """),
            {"digest": digest},
        )
    assert limiter.check(key, limit=1)[0]
