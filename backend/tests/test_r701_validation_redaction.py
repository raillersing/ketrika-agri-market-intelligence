"""Regression tests for redaction of untrusted validation error metadata."""

import json
from asyncio import run

from starlette.requests import Request

from ketrika.api.errors import validation_exception_handler


class InvalidRequest:
    def errors(self) -> list[dict]:
        return [
            {
                "type": "value_error",
                "loc": ("body", "private-mapping-key"),
                "msg": "Rejected private-password",
                "input": "private-password",
                "ctx": {"error": ValueError("private-context")},
            }
        ]


def test_validation_response_does_not_echo_sensitive_metadata() -> None:
    request = Request({"type": "http", "path": "/v1/auth/login", "headers": []})
    response = run(validation_exception_handler(request, InvalidRequest()))
    assert response.status_code == 422
    assert response.media_type == "application/problem+json"
    payload = json.loads(bytes(response.body))
    assert payload["invalid_params"] == [
        {"type": "validation_error", "msg": "Invalid request value"}
    ]
    assert payload["detail"] == "Request validation failed"
    assert b"private-" not in bytes(response.body)
