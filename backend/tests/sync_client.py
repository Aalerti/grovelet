"""A reference offline-first client: section 6 of ADR-0002 as code.

It is written for tests, and it is also the model for the Flutter client.
"""

from dataclasses import dataclass, replace
from random import Random
from typing import Any
from uuid import UUID

import httpx
from fastapi.testclient import TestClient

Key = tuple[str, str]  # entity and its ID
Data = dict[str, Any]


class ConnectionLost(Exception):
    pass


@dataclass(frozen=True)
class Edit:
    op_id: str
    data: Data | None  # None deletes the entity
    base_seq: int | None


class OfflineClient:
    def __init__(self, http: TestClient, random: Random) -> None:
        self._http = http
        self._random = random
        self.loss = 0.0  # probability that the network fails
        self.cache: dict[Key, Data] = {}
        self._seqs: dict[Key, int | None] = {}
        self._queue: dict[Key, Edit] = {}
        self._in_flight: dict[Key, Edit] = {}
        self._cursor = 0
        self._epoch: str | None = None

    @property
    def pending(self) -> bool:
        return bool(self._queue or self._in_flight)

    def edit(self, key: Key, data: Data | None) -> None:
        """Change the cache and the queue together; works without a network."""
        if data is None:
            self.cache.pop(key, None)
        else:
            self.cache[key] = data
        if key in self._queue:
            self._queue[key] = replace(self._queue[key], data=data)
        else:
            op_id = str(UUID(int=self._random.getrandbits(128)))
            # While an earlier edit is in flight this base is a placeholder:
            # the answer to that edit brings the real one.
            self._queue[key] = Edit(op_id, data, self._seqs.get(key))

    def sync(self) -> None:
        self._push()
        self._pull()

    def _push(self) -> None:
        if self._epoch is None:
            self._pull()
        if not self._in_flight:
            self._in_flight, self._queue = self._queue, {}
        if not self._in_flight:
            return
        operations = [
            {
                "op_id": edit.op_id,
                "entity": entity,
                "id": id_,
                "action": "delete" if edit.data is None else "put",
                "base_seq": edit.base_seq,
                "data": edit.data,
            }
            for (entity, id_), edit in self._in_flight.items()
        ]
        body = {"epoch": self._epoch, "operations": operations}
        response = self._request("POST", "operations", json=body)
        for key, result in zip(self._in_flight, response.json(), strict=True):
            assert result["status"] != "rejected", result
            # A kept note has a text this client has not seen, so the next edit
            # must not claim to be based on it.
            seq = None if result["status"] == "kept" else result["seq"]
            self._seqs[key] = seq
            if key in self._queue:
                self._queue[key] = replace(self._queue[key], base_seq=seq)
        self._in_flight = {}

    def _pull(self) -> None:
        has_more = True
        while has_more:
            params: dict[str, Any] = {"cursor": self._cursor, "limit": 3}
            if self._epoch is not None:
                params["epoch"] = self._epoch
            page = self._request("GET", "changes", params=params).json()
            for change in page["changes"]:
                key = (change["entity"], change["id"])
                if key in self._queue or key in self._in_flight:
                    continue  # the local edit will meet this change on the server
                self._seqs[key] = change["seq"]
                if change["deleted"]:
                    self.cache.pop(key, None)
                else:
                    self.cache[key] = change["data"]
            self._epoch, self._cursor = page["epoch"], page["cursor"]
            has_more = page["has_more"]

    def _request(self, method: str, path: str, **options: Any) -> httpx.Response:
        if self._random.random() < self.loss / 2:
            raise ConnectionLost("the request did not reach the server")
        response: httpx.Response = self._http.request(
            method, f"/api/v1/sync/{path}", **options
        )
        assert response.status_code == 200, response.text
        if self._random.random() < self.loss / 2:
            raise ConnectionLost("the server did its work, but the answer was lost")
        return response
