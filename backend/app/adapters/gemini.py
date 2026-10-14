import httpx

from app.adapters.ollama import PROMPT

BASE_URL = "https://generativelanguage.googleapis.com/v1beta"


def gloss_word(
    surface: str,
    context: str,
    *,
    api_key: str,
    client: httpx.Client | None = None,
    model: str = "gemini-3.8-flash",
) -> str:
    own = client is None
    client = client or httpx.Client(base_url=BASE_URL, timeout=60.0)
    try:
        r = client.post(
            f"/models/{model}:generateContent",
            headers={"x-goog-api-key": api_key},
            json={
                "contents": [
                    {
                        "parts": [
                            {"text": PROMPT.format(surface=surface, context=context)}
                        ]
                    }
                ],
                "generationConfig": {"temperature": 0.2, "maxOutputTokens": 64},
            },
        )
        r.raise_for_status()
        parts = r.json()["candidates"][0]["content"]["parts"]
        return "".join(p.get("text", "") for p in parts).strip()
    finally:
        if own:
            client.close()
