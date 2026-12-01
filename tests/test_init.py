"""Tests of setup, entities, config flow and local push."""

from __future__ import annotations

import base64
from unittest.mock import patch

import aiohttp

from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr, entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.blumartin_freeair.const import DOMAIN
from custom_components.blumartin_freeair.server import DATA_SERVER
from custom_components.blumartin_freeair.freeair import (
    FreeAirAuthError,
    FreeAirClient,
    FreeAirConnectionError,
)

from .conftest import PASSWORD, SERIAL, cloud_entry, encrypt, make_plain


async def _setup_cloud(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=SERIAL,
        title=f"freeAir {SERIAL}",
        data={"serial_no": SERIAL, "password": PASSWORD, "local": False, "port": 80},
    )
    entry.add_to_hass(hass)
    original = FreeAirClient.fetch

    def fetch(self):
        from unittest.mock import MagicMock

        login = MagicMock()
        login.json.return_value = {"showLogout": True}
        values = MagicMock()
        values.json.return_value = [cloud_entry(True)]
        self._session = MagicMock()
        self._session.post.return_value = login
        self._session.get.return_value = values
        return original(self)

    with patch.object(FreeAirClient, "fetch", fetch):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    return entry


async def test_cloud_setup_creates_entities(hass: HomeAssistant) -> None:
    entry = await _setup_cloud(hass)
    assert entry.state is ConfigEntryState.LOADED

    ent_reg = er.async_get(hass)
    unique_ids = {
        e.unique_id: e.entity_id
        for e in er.async_entries_for_config_entry(ent_reg, entry.entry_id)
    }
    temp = hass.states.get(unique_ids[f"{SERIAL}_temp_extract"])
    assert temp is not None and float(temp.state) == 21.0
    level = hass.states.get(unique_ids[f"{SERIAL}_comfort_level"])
    assert level is not None and float(level.state) == 3

    device = dr.async_get(hass).async_get_device(identifiers={(DOMAIN, SERIAL)})
    assert device is not None
    assert device.hw_version == "7"  # string, as HA 2026.12 requires

    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_cloud_down_marks_unavailable(hass: HomeAssistant) -> None:
    entry = await _setup_cloud(hass)
    coordinator = entry.runtime_data
    with patch.object(
        FreeAirClient, "fetch", side_effect=FreeAirConnectionError("down")
    ):
        await coordinator.async_refresh()
        await hass.async_block_till_done()
    ent_reg = er.async_get(hass)
    entity_id = ent_reg.async_get_entity_id("sensor", DOMAIN, f"{SERIAL}_temp_extract")
    assert hass.states.get(entity_id).state == "unavailable"


async def test_config_flow_cloud(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM

    with patch.object(FreeAirClient, "fetch", side_effect=FreeAirAuthError("bad")):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {"serial_no": SERIAL, "password": "wrong", "local": False, "port": 80},
        )
    assert result["errors"] == {"base": "invalid_auth"}

    with (
        patch.object(FreeAirClient, "fetch", return_value=None),
        patch(
            "custom_components.blumartin_freeair.async_setup_entry", return_value=True
        ),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {"serial_no": SERIAL, "password": PASSWORD, "local": False, "port": 80},
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == f"freeAir {SERIAL}"


async def test_local_push(hass: HomeAssistant, socket_enabled) -> None:
    """The device pushes telegrams to our HTTP server."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=SERIAL,
        data={"serial_no": SERIAL, "password": PASSWORD, "local": True, "port": 0},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    ent_reg = er.async_get(hass)
    entity_id = ent_reg.async_get_entity_id("sensor", DOMAIN, f"{SERIAL}_temp_extract")
    # nothing pushed yet
    assert hass.states.get(entity_id).state == "unavailable"

    server = hass.data[DATA_SERVER]
    # port 0 binds a random port per interface; use the IPv4 one
    port = next(a[1] for a in server._runner.addresses if len(a) == 2)
    # id format of the device: <x>x<x>x<serial>y<firmware>
    device_id = f"1x2x{SERIAL}y2x22x0"
    payload = (
        base64.b64encode(encrypt(make_plain(), False), altchars=b"-_")
        .decode()
        .replace("=", ";")
    )
    async with aiohttp.ClientSession() as session:
        async with session.get(
            f"http://127.0.0.1:{port}/apps/data/blucontrol/",
            params={"s": device_id, "b": payload},
        ) as resp:
            assert resp.status == 200
        await hass.async_block_till_done()
        assert float(hass.states.get(entity_id).state) == 21.0

        # the device asks which comfort level / mode it should use
        async with session.get(
            f"http://127.0.0.1:{port}/apps/data/blucontrol/control/",
            params={"s": device_id},
        ) as resp:
            assert await resp.text() == "heart__beat1131\n"
    assert float(hass.states.get(entity_id).state) == 21.0

    # setting a value in local mode works without any network
    await hass.services.async_call(
        "number",
        "set_value",
        {
            "entity_id": ent_reg.async_get_entity_id(
                "number", DOMAIN, f"{SERIAL}_comfort_level"
            ),
            "value": 5,
        },
        blocking=True,
    )
    assert entry.runtime_data.client.comfort_level == 5

    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_local_push_updates_device_versions(
    hass: HomeAssistant, socket_enabled
) -> None:
    """In local mode the versions are only known after the first telegram."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=SERIAL,
        data={"serial_no": SERIAL, "password": PASSWORD, "local": True, "port": 0},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    await entry.runtime_data.async_handle_push(encrypt(make_plain(), False), "2x22x0")
    await hass.async_block_till_done()
    device = dr.async_get(hass).async_get_device(identifiers={(DOMAIN, SERIAL)})
    assert device.sw_version == "2.22.0"
    assert device.hw_version == "7"
    assert await hass.config_entries.async_unload(entry.entry_id)
