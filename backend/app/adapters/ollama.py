import httpx

PROMPT = """You are a Dutch-English dictionary. Given a Dutch word and its sentence context,
reply with ONLY a short English gloss (a few words). No quotes, no explanation.

Word: {surface}
Context: {context}
Gloss:"""


def gloss_word(
    surface: str,
    context: str,
    *,
    client: httpx.Client | None = None,
    base_url: str = "http://127.0.0.1:11434",
    model: str = "llama3.2",
) -> str:
    own = client is None
    client = client or httpx.Client(base_url=base_url, timeout=60.0)
    try:
        r = client.post(
            "/api/chat",
            json={
                "model": model,
                "stream": False,
                "messages": [
                    {"role": "user", "content": PROMPT.format(surface=surface, context=context)}
                ],
            },
        )
        r.raise_for_status()
        return r.json()["message"]["content"].strip()
    finally:
        if own:
            client.close()
