"""Quota storage failures must never permit protected requests."""

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from ketrika.api.rate_limit import RateLimitMiddleware
from ketrika.api.shared_rate_limit import PostgresRateLimiter


class UnavailableLimiter(PostgresRateLimiter):
    def check(self, key: str, limit: int | None = None) -> tuple[bool, int, int]:
        raise OperationalError("private statement", {}, Exception("private database detail"))


def test_shared_store_failure_is_closed() -> None:
    app = FastAPI()
    app.add_middleware(RateLimitMiddleware, limiter=UnavailableLimiter())

    @app.get("/protected")
    def protected() -> dict[str, bool]:
        raise AssertionError("Protected handler must not execute")

    with TestClient(app) as client:
        response = client.get("/protected")
    assert response.status_code == 503
    assert response.headers["retry-after"] == "5"
    assert "private" not in response.text
