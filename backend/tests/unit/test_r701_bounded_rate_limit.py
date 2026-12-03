"""Regression tests for bounded, peer-based request quotas."""

from starlette.requests import Request

from ketrika.api.rate_limit import InMemoryRateLimiter, RateLimitMiddleware


def test_capacity_does_not_evict_active_clients() -> None:
    limiter = InMemoryRateLimiter(default_limit=2, max_clients=2)
    assert limiter.check("a")[0]
    assert limiter.check("b")[0]
    assert not limiter.check("c")[0]
    assert limiter.check("a")[0]
    assert not limiter.check("a")[0]
    assert not limiter.check("c")[0]


def test_expired_clients_release_capacity(monkeypatch) -> None:
    monkeypatch.setattr("ketrika.api.rate_limit.time.monotonic", lambda: 100.0)
    limiter = InMemoryRateLimiter(window_seconds=10, max_clients=1)
    assert limiter.check("a")[0]
    assert not limiter.check("b")[0]
    monkeypatch.setattr("ketrika.api.rate_limit.time.monotonic", lambda: 110.0)
    assert limiter.check("b")[0]
    assert not limiter.check("a")[0]


def test_unverified_headers_do_not_change_peer_quota() -> None:
    middleware = RateLimitMiddleware(app=lambda scope, receive, send: None)
    first = Request({"type": "http", "client": ("192.0.2.1", 1000), "headers": []})
    second = Request(
        {
            "type": "http",
            "client": ("192.0.2.1", 2000),
            "headers": [(b"x-api-key", b"unverified"), (b"authorization", b"Bearer invalid")],
        }
    )
    assert middleware._extract_client_key(first) == middleware._extract_client_key(second)
