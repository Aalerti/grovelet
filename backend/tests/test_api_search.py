import pytest
from fastapi.testclient import TestClient


@pytest.fixture(autouse=True)
def notes(client: TestClient) -> None:
    texts = {
        "projects/grovelet.md": "# Grovelet\n\nПосадить рощу #dev/python",
        "log.md": "# Журнал\n\n[[grovelet]] и [[projects/grovelet#План|план]] #dev",
        "other.md": "# Другое\n\n[[projects/grovelet.md]] [[#Раздел]] #dev",
    }
    for path, content in texts.items():
        client.put(f"/api/v1/notes/{path}", json={"content": content})


def test_search_returns_title_and_snippet(client: TestClient) -> None:
    response = client.get("/api/v1/search", params={"q": "рощ"})

    assert [hit["path"] for hit in response.json()] == ["projects/grovelet.md"]
    assert response.json()[0]["title"] == "Grovelet"
    assert "Посадить рощу" in response.json()[0]["snippet"]


def test_search_input_is_never_fts_syntax(client: TestClient) -> None:
    for query in ('"', "AND", "a* OR b", "title:x", "(", "  ", "\0"):
        response = client.get("/api/v1/search", params={"q": query})
        assert response.status_code == 200, query


def test_search_limit(client: TestClient) -> None:
    response = client.get("/api/v1/search", params={"q": "dev", "limit": 2})
    assert len(response.json()) == 2


def test_backlinks_cover_every_spelling_of_the_target(client: TestClient) -> None:
    links = client.get("/api/v1/note-links/projects/grovelet.md").json()
    assert links == {
        "outgoing": [],
        "backlinks": ["log.md", "other.md"],
        "tags": ["dev/python"],
    }

    outgoing = client.get("/api/v1/note-links/log.md").json()["outgoing"]
    assert outgoing == ["grovelet", "projects/grovelet"]


def test_tags(client: TestClient) -> None:
    assert client.get("/api/v1/tags").json() == [
        {"tag": "dev", "notes": 2},
        {"tag": "dev/python", "notes": 1},
    ]
    assert client.get("/api/v1/tags/dev/python").json() == ["projects/grovelet.md"]
    assert client.get("/api/v1/tags/none").json() == []
