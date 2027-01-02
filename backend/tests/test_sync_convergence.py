"""Random offline work on several devices must end in one state without losses."""

from contextlib import suppress
from random import Random

import pytest
from fastapi.testclient import TestClient

from grovelet.vault import Vault
from tests.sync_client import ConnectionLost, Data, Key, OfflineClient

NOTES: list[Key] = [("note", f"{name}.md") for name in ("a", "b", "папка/c")]
EVENTS: list[Key] = [("event", f"event-{number}") for number in range(3)]
STEPS = 60


class World:
    """Devices plus a record of which note texts were given up on purpose."""

    def __init__(self, http: TestClient, seed: int) -> None:
        self.random = Random(seed)
        self.http = http
        self.devices = [OfflineClient(http, self.random) for _ in range(3)]
        self.written: set[str] = set()
        self.replaced: set[str] = set()

    def _new_text(self) -> str:
        text = f"text {len(self.written)}"
        self.written.add(text)
        return text

    def edit_note(self, device: OfflineClient) -> None:
        # Conflict copies are ordinary notes, so they are edited as well.
        known = [key for key in device.cache if key[0] == "note"]
        key = self.random.choice(NOTES + known)
        seen = device.cache.get(key)
        if seen is not None:
            self.replaced.add(seen["content"])
            if self.random.random() < 0.3:
                device.edit(key, None)
                return
        device.edit(key, {"content": self._new_text()})

    def edit_event(self, device: OfflineClient) -> None:
        key = self.random.choice(EVENTS)
        data: Data | None = None
        if key not in device.cache or self.random.random() < 0.7:
            data = {
                "title": f"title {self.random.random()}",
                "starts_at": "2026-12-06T12:00:00.000000+00:00",
                "ends_at": None,
                "remind_minutes": 15,
                "done": False,
            }
        device.edit(key, data)

    def edit_online(self) -> None:
        """A change that does not come from sync, like an answer to the bot."""
        _, path = self.random.choice(NOTES)
        url = f"/api/v1/notes/{path}"
        current = self.http.get(url)
        body = {"content": self._new_text()}
        if current.status_code == 200:
            self.replaced.add(current.json()["content"])
            body["base_hash"] = current.json()["content_hash"]
        assert self.http.put(url, json=body).status_code in (200, 201)

    def step(self) -> None:
        device = self.random.choice(self.devices)
        action = self.random.random()
        if action < 0.4:
            self.edit_note(device)
        elif action < 0.6:
            self.edit_event(device)
        elif action < 0.7:
            self.edit_online()
        else:
            with suppress(ConnectionLost):
                device.sync()


@pytest.mark.parametrize("seed", range(25))
def test_devices_converge_and_no_text_is_lost(
    client: TestClient, vault: Vault, seed: int
) -> None:
    world = World(client, seed)
    for device in world.devices:
        device.loss = 0.4
    for _ in range(STEPS):
        world.step()

    for device in world.devices:
        device.loss = 0
    for _ in range(2):  # an edit made while another was in flight needs two rounds
        for device in world.devices:
            device.sync()
    for device in world.devices:  # the last round of the others' changes
        device.sync()

    newcomer = OfflineClient(client, world.random)
    newcomer.sync()
    for device in world.devices:
        assert not device.pending
        assert device.cache == newcomer.cache

    texts = {path: vault.read_note(path) for path in vault.list_notes()}
    cached = {id_: data for (entity, id_), data in newcomer.cache.items()}
    assert {path: cached[path]["content"] for path in texts} == texts
    assert world.written - world.replaced <= set(texts.values())
