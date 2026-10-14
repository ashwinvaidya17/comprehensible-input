import httpx
from app.adapters.gemini import gloss_word


def test_gloss_word_parses_gemini_response():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("x-goog-api-key") == "test-key"
        assert "gemini-3.8-flash" in str(request.url)
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"content": {"parts": [{"text": "sits / is sitting"}]}}
                ]
            },
        )

    transport = httpx.MockTransport(handler)
    with httpx.Client(
        transport=transport, base_url="https://generativelanguage.googleapis.com/v1beta"
    ) as client:
        g = gloss_word(
            "zit",
            "De kat zit op de mat.",
            api_key="test-key",
            client=client,
            model="gemini-3.8-flash",
        )
    assert "sit" in g.lower()
