import httpx
from app.adapters.ollama import gloss_word


def test_gloss_word_parses_response():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"message": {"content": "sits / is sitting"}})

    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport, base_url="http://ollama.test") as client:
        g = gloss_word("zit", "De kat zit op de mat.", client=client, model="llama3.2")
    assert "sit" in g.lower()
