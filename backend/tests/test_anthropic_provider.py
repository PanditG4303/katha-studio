from __future__ import annotations

from app.services import ai


def test_resolve_provider_prefers_a_configured_text_provider(client, monkeypatch):
    from app.database import SessionLocal

    def fake_secret(ref: str):
        return "anthropic-secret" if ref == "anthropic_api_key" else None

    monkeypatch.setattr(ai.credentials, "get_secret", fake_secret)
    with SessionLocal() as db:
        provider = ai.resolve_provider(db, None)
    assert provider.provider == "anthropic"
    assert provider.api_key == "anthropic-secret"


def test_anthropic_content_converts_data_urls_and_text():
    converted = ai._anthropic_content(
        [
            {"type": "text", "text": "Describe the palette."},
            {
                "type": "image_url",
                "image_url": {"url": "data:image/jpeg;base64,AAAA"},
            },
            {
                "type": "image_url",
                "image_url": {"url": "https://example.com/frame.png"},
            },
        ]
    )
    assert converted[0] == {"type": "text", "text": "Describe the palette."}
    assert converted[1]["source"] == {
        "type": "base64",
        "media_type": "image/jpeg",
        "data": "AAAA",
    }
    assert converted[2]["source"] == {"type": "url", "url": "https://example.com/frame.png"}


def test_anthropic_headers_use_x_api_key():
    provider = ai.ProviderSettings(
        provider="anthropic",
        label="Anthropic (Claude API)",
        base_url="https://api.anthropic.com/v1",
        models_url="https://api.anthropic.com/v1/models",
        default_model="",
        api_key="secret",
        config={},
    )
    headers = ai._provider_headers(provider, json_body=True)
    assert headers["x-api-key"] == "secret"
    assert headers["anthropic-version"]
    assert headers["Content-Type"] == "application/json"
    assert "Authorization" not in headers


def test_anthropic_chat_completion_uses_messages_api(monkeypatch):
    captured: dict = {}

    class FakeResponse:
        status_code = 200
        text = ""

        def json(self):
            return {
                "model": "claude-test",
                "content": [{"type": "text", "text": '{"summary": "warm"}'}],
                "usage": {"input_tokens": 12, "output_tokens": 4},
            }

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, headers=None, json=None):
            captured["url"] = url
            captured["headers"] = headers
            captured["body"] = json
            return FakeResponse()

    provider = ai.ProviderSettings(
        provider="anthropic",
        label="Anthropic (Claude API)",
        base_url="https://api.anthropic.com/v1",
        models_url="https://api.anthropic.com/v1/models",
        default_model="claude-test",
        api_key="secret",
        config={},
    )
    monkeypatch.setattr(ai, "resolve_provider", lambda db, name: provider)
    monkeypatch.setattr(ai.httpx, "Client", FakeClient)

    result = ai.chat_completion(
        None,
        "anthropic",
        "claude-test",
        [
            {"role": "system", "content": "Return JSON only."},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "Analyse this frame."},
                    {
                        "type": "image_url",
                        "image_url": {"url": "data:image/png;base64,BBBB"},
                    },
                ],
            },
        ],
        temperature=0.3,
        max_tokens=900,
        json_mode=True,
    )

    assert captured["url"] == "https://api.anthropic.com/v1/messages"
    assert captured["headers"]["x-api-key"] == "secret"
    assert captured["body"]["model"] == "claude-test"
    assert captured["body"]["max_tokens"] == 900
    assert "Return one valid JSON object" in captured["body"]["system"]
    assert captured["body"]["messages"][0]["role"] == "user"
    assert captured["body"]["messages"][0]["content"][1]["source"]["type"] == "base64"
    assert "response_format" not in captured["body"]
    assert result["provider"] == "anthropic"
    assert result["content"] == '{"summary": "warm"}'
    assert result["usage"]["input_tokens"] == 12
