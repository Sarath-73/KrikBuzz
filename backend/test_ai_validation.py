import asyncio
import json

import httpx

import ai
from ai import (
    generate_ball_commentary,
    generate_verified_answer,
    moderate_chat,
    validate_ball_commentary,
    validate_verified_answer,
)


BALL = {
    "runs": 4,
    "is_wicket": False,
    "is_wide": False,
    "is_no_ball": False,
    "batsman": "Rohit Sharma",
    "bowler": "Mitchell Starc",
}


def test_valid_generated_ball_commentary(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    async def valid(*args, **kwargs):
        return "Four runs timed into the gap."
    monkeypatch.setattr(ai, "call_gemini", valid)
    assert asyncio.run(generate_ball_commentary(BALL)).startswith("Four")


def test_empty_ball_commentary_uses_fallback(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    async def empty(*args, **kwargs):
        return ""
    monkeypatch.setattr(ai, "call_gemini", empty)
    assert asyncio.run(generate_ball_commentary(BALL)) == "4 runs scored."


def test_hallucinated_ball_commentary_rejected():
    assert validate_ball_commentary(
        "Rohit Sharma scored a century.",
        BALL,
    ) is False


def test_malformed_moderation_response_is_rejected(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    async def malformed(*args, **kwargs):
        return "SAFE AND ABUSIVE"
    monkeypatch.setattr(ai, "call_gemini", malformed)
    assert asyncio.run(moderate_chat("hello")) is False


def test_safe_moderation_response(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    async def safe(*args, **kwargs):
        return "SAFE"
    monkeypatch.setattr(ai, "call_gemini", safe)
    assert asyncio.run(moderate_chat("Great shot")) is True


def test_abusive_moderation_response(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    async def abusive(*args, **kwargs):
        return "ABUSIVE"
    monkeypatch.setattr(ai, "call_gemini", abusive)
    assert asyncio.run(moderate_chat("abusive text")) is False


def test_missing_api_key_uses_safe_commentary_and_closed_moderation(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert asyncio.run(generate_ball_commentary(BALL)) == "4 runs scored."
    assert asyncio.run(moderate_chat("hello")) is False


def test_hallucinated_verified_answer_rejected():
    exact = "The current score is 146/6."
    assert validate_verified_answer(
        "The score is 999/6 after a century.",
        exact,
    ) is False
    assert validate_verified_answer(
        "Virat Kohli says the score is 146/6.",
        exact,
    ) is False
    assert validate_verified_answer(
        "India are currently 146/6.",
        exact,
    ) is True


def test_missing_information_answer_is_unavailable():
    exact = "The top scorer is unavailable because no batting data is stored."
    assert validate_verified_answer(
        "The top scorer is unavailable because no batting data is stored.",
        exact,
    ) is True
    assert validate_verified_answer(
        "Rohit Sharma scored 99.",
        exact,
    ) is False


def test_missing_api_key_preserves_exact_answer(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    exact = "The current run rate is 12.88."
    assert asyncio.run(generate_verified_answer(exact)) == exact


class FakeResponse:
    def __init__(self, payload=None, invalid_json=False, status_error=False):
        self.payload = payload
        self.invalid_json = invalid_json
        self.status_error = status_error

    def raise_for_status(self):
        if self.status_error:
            request = httpx.Request("POST", "https://example.test")
            response = httpx.Response(429, request=request)
            raise httpx.HTTPStatusError("rate limited", request=request, response=response)

    def json(self):
        if self.invalid_json:
            raise ValueError("invalid JSON")
        return self.payload


class FakeAsyncClient:
    response = None
    error = None

    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def post(self, *args, **kwargs):
        if isinstance(self.error, Exception):
            raise self.error
        return self.response


def test_invalid_json_and_empty_gemini_responses(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    FakeAsyncClient.response = FakeResponse(invalid_json=True)
    FakeAsyncClient.error = None
    monkeypatch.setattr(ai.httpx, "AsyncClient", FakeAsyncClient)
    assert asyncio.run(ai.call_gemini("test")) is None

    FakeAsyncClient.response = FakeResponse(
        {"candidates": [{"content": {"parts": [{"text": "   "}]}}]}
    )
    assert asyncio.run(ai.call_gemini("test")) is None


def test_gemini_timeout_api_failure_and_rate_limit(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(ai.httpx, "AsyncClient", FakeAsyncClient)

    FakeAsyncClient.response = None
    FakeAsyncClient.error = httpx.TimeoutException("timeout")
    assert asyncio.run(ai.call_gemini("test")) is None

    FakeAsyncClient.error = httpx.RequestError("service unavailable")
    assert asyncio.run(ai.call_gemini("test")) is None

    FakeAsyncClient.error = None
    FakeAsyncClient.response = FakeResponse(status_error=True)
    assert asyncio.run(ai.call_gemini("test")) is None


def test_valid_gemini_json_response(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    FakeAsyncClient.error = None
    FakeAsyncClient.response = FakeResponse(
        {
            "candidates": [
                {
                    "content": {
                        "parts": [{"text": "Four runs timed into the gap."}]
                    }
                }
            ]
        }
    )
    monkeypatch.setattr(ai.httpx, "AsyncClient", FakeAsyncClient)
    assert asyncio.run(ai.call_gemini("test")) == "Four runs timed into the gap."


def test_missing_match_ask_contract():
    from fastapi.testclient import TestClient
    from main import app

    with TestClient(app) as client:
        response = client.post(
            "/api/matches/not-a-match/ask",
            json={"question": "What is the score?"},
        )

    assert response.status_code == 404
    assert response.json() == {"detail": "Match not found"}


def test_ai_commentary_exception_does_not_escape(monkeypatch):
    import simulator

    async def failing_commentary(*args, **kwargs):
        raise RuntimeError("Gemini unavailable")

    monkeypatch.setattr(
        simulator,
        "generate_ball_commentary",
        failing_commentary,
    )

    asyncio.run(
        simulator.enrich_ball_commentary(
            "missing-match",
            999999,
            {
                "runs": 1,
                "is_wicket": False,
                "is_wide": False,
                "is_no_ball": False,
                "batsman": "Rohit Sharma",
                "bowler": "Mitchell Starc",
            },
        )
    )
