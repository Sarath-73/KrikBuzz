import asyncio

from ai import moderate_chat


def test_chat_moderation_has_safe_default_without_api_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert asyncio.run(moderate_chat("Great shot!")) is False
