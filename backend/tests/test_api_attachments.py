import hashlib
import sqlite3

import pytest
from fastapi.testclient import TestClient

from grovelet.api import attachments

URL = "/api/v1/attachments"
PNG = b"\x89PNG\r\n\x1a\n\x00\xff"


def upload(
    client: TestClient, data: bytes, name: str, media_type: str
) -> dict[str, object]:
    response = client.post(
        URL, params={"name": name}, content=data, headers={"Content-Type": media_type}
    )
    assert response.status_code == 201
    result: dict[str, object] = response.json()
    return result


def test_upload_and_download(client: TestClient) -> None:
    saved = upload(client, PNG, "C:\\фото\\дуб.png", "image/png")
    assert saved == {
        "id": hashlib.sha256(PNG).hexdigest(),
        "name": "дуб.png",
        "media_type": "image/png",
        "size": len(PNG),
    }

    response = client.get(f"{URL}/{saved['id']}")
    assert response.content == PNG
    assert response.headers["content-type"] == "image/png"
    assert response.headers["content-disposition"].startswith("attachment;")
    assert response.headers["x-content-type-options"] == "nosniff"


def test_json_file_is_stored_as_bytes(client: TestClient) -> None:
    saved = upload(client, b"{not json", "a.json", "application/json")
    assert client.get(f"{URL}/{saved['id']}").content == b"{not json"


def test_same_bytes_keep_the_first_name(client: TestClient) -> None:
    first = upload(client, PNG, "a.png", "image/png")
    assert upload(client, PNG, "b.png", "image/png") == first


def test_strange_media_type_becomes_binary(client: TestClient) -> None:
    saved = upload(client, PNG, "a.png", "что-то".encode().hex() + " ?")
    assert saved["media_type"] == "application/octet-stream"


def test_file_without_description_is_still_served(
    client: TestClient, conn: sqlite3.Connection
) -> None:
    saved = upload(client, PNG, "a.png", "image/png")
    conn.execute("DELETE FROM attachments")
    conn.commit()

    response = client.get(f"{URL}/{saved['id']}")

    assert response.content == PNG
    assert response.headers["content-type"] == "application/octet-stream"


def test_unknown_and_malformed_ids(client: TestClient) -> None:
    assert client.get(f"{URL}/{'a' * 64}").status_code == 404
    assert client.get(f"{URL}/short").status_code == 422


def test_size_limits(client: TestClient) -> None:
    limit = attachments.MAX_ATTACHMENT_BYTES
    just_right = client.post(URL, params={"name": "a"}, content=b"x" * limit)
    too_big = client.post(URL, params={"name": "a"}, content=b"x" * (limit + 1))

    assert just_right.status_code == 201
    assert too_big.status_code == 413


@pytest.mark.parametrize("path", ["events", "notes/a.md"])
def test_other_routes_keep_the_small_limit(client: TestClient, path: str) -> None:
    method = "PUT" if path.startswith("notes") else "POST"
    response = client.request(
        method, f"/api/v1/{path}", content=b"x" * (11 * 1024 * 1024)
    )
    assert response.status_code == 413
