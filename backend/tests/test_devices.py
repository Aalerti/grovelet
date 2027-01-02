from fastapi.testclient import TestClient

URL = "/api/v1/devices"
BOT = {"id": 1, "name": "Telegram", "kind": "telegram", "enabled": True}


def test_bot_is_built_in_and_can_be_switched_off(client: TestClient) -> None:
    assert client.get(URL).json() == [BOT]

    changed = client.put(f"{URL}/1", json={"name": "Бот", "enabled": False})

    assert changed.json() == {**BOT, "name": "Бот", "enabled": False}
    assert client.delete(f"{URL}/1").status_code == 404
    assert client.get(URL).json() == [changed.json()]


def test_client_device_lifecycle(client: TestClient) -> None:
    phone = client.post(URL, json={"name": " Pixel ", "kind": "android"})
    assert phone.status_code == 201
    assert phone.json()["name"] == "Pixel"
    assert phone.json()["enabled"] is True

    url = f"{URL}/{phone.json()['id']}"
    assert client.delete(url).status_code == 204
    assert client.put(url, json={"name": "x", "enabled": True}).status_code == 404
    assert client.get(URL).json() == [BOT]


def test_clients_cannot_register_a_second_bot(client: TestClient) -> None:
    for body in (
        {"name": "x", "kind": "telegram"},
        {"name": "x", "kind": "toaster"},
        {"name": " ", "kind": "android"},
    ):
        assert client.post(URL, json=body).status_code == 422
