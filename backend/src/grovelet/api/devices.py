"""Notification settings per device."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, StringConstraints

from grovelet.api.deps import ConnDep, ServicesDep
from grovelet.db import transaction
from grovelet.devices import (
    ClientKind,
    Device,
    delete_device,
    list_devices,
    register_device,
    update_device,
)

router = APIRouter(tags=["devices"])

Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]


class DeviceIn(BaseModel):
    name: Name
    kind: ClientKind


class DeviceChange(BaseModel):
    name: Name
    enabled: bool


class DeviceOut(BaseModel):
    id: int
    name: str
    kind: str
    enabled: bool

    @classmethod
    def of(cls, device: Device) -> "DeviceOut":
        return cls(**vars(device))


@router.get("/devices")
def read_list(conn: ConnDep) -> list[DeviceOut]:
    return [DeviceOut.of(device) for device in list_devices(conn)]


@router.post("/devices", status_code=status.HTTP_201_CREATED)
def register(body: DeviceIn, services: ServicesDep, conn: ConnDep) -> DeviceOut:
    with transaction(conn):
        device = register_device(conn, body.name, body.kind, services.clock())
    return DeviceOut.of(device)


@router.put("/devices/{device_id}")
def change(device_id: int, body: DeviceChange, conn: ConnDep) -> DeviceOut:
    with transaction(conn):
        device = update_device(conn, device_id, body.name, body.enabled)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "device not found")
    return DeviceOut.of(device)


@router.delete("/devices/{device_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove(device_id: int, conn: ConnDep) -> None:
    with transaction(conn):
        if not delete_device(conn, device_id):
            raise HTTPException(
                status.HTTP_404_NOT_FOUND, "no such device, or it is built in"
            )
