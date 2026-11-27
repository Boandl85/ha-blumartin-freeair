"""Tests of the protocol library."""

from __future__ import annotations

from datetime import datetime
from unittest.mock import MagicMock

import pytest

from custom_components.blumartin_freeair.freeair import (
    FreeAirAuthError,
    FreeAirClient,
    FreeAirConnectionError,
)

from .conftest import PASSWORD, SERIAL, cloud_entry, encrypt, make_plain


def _client_with(responses) -> FreeAirClient:
    client = FreeAirClient(SERIAL, PASSWORD)
    client._session = MagicMock()
    client._session.post.return_value = responses["login"]
    client._session.get.return_value = responses["values"]
    return client


def _response(json_data):
    r = MagicMock()
    r.json.return_value = json_data
    r.raise_for_status.return_value = None
    return r


@pytest.mark.parametrize("aes256", [True, False])
def test_fetch_decodes(aes256: bool) -> None:
    client = _client_with(
        {
            "login": _response({"showLogout": True}),
            "values": _response([cloud_entry(aes256)]),
        }
    )
    data = client.fetch()
    assert data.humidity_outdoor_rel == 55
    assert data.humidity_extract_rel == 45
    assert data.temp_outdoor == 5.0
    assert data.temp_extract == 21.0
    assert data.temp_supply == 18.0
    assert data.comfort_level == 3
    assert data.co2_extract == 640
    assert data.board_version == 7
    assert data.fan_speed == 4
    assert data.air_flow == 40
    assert data.version == ("2.22.0" if aes256 else "2.9.0")
    assert data.timestamp == datetime(2026, 11, 27, 10, 0, 0)


def test_login_rejected() -> None:
    client = _client_with(
        {
            "login": _response({"showLogout": False, "serverMessage": "nope"}),
            "values": _response([]),
        }
    )
    with pytest.raises(FreeAirAuthError):
        client.fetch()


def test_no_data() -> None:
    client = _client_with(
        {"login": _response({"showLogout": True}), "values": _response([])}
    )
    with pytest.raises(FreeAirConnectionError):
        client.fetch()


def test_local_push_and_assumed_values() -> None:
    client = FreeAirClient(SERIAL, PASSWORD, local=True)
    data = client.parse_local(encrypt(make_plain(), False), datetime.now(), "2x22x0")
    # Local telegrams are AES-128 even on new firmware: RSSI at byte 47
    assert data.rssi == -56
    assert client.comfort_level == 3

    client.set_comfort_level(5)  # local: no network call
    assert client.data.comfort_level == 5
    assert client.data.is_comfort_level_assumed
    # the next telegram keeps the user's value until the device follows
    data = client.parse_local(encrypt(make_plain(), False), datetime.now(), "2x22x0")
    assert data.comfort_level == 5


def test_set_before_first_data_does_not_crash() -> None:
    client = FreeAirClient(SERIAL, PASSWORD, local=True)
    client.set_operation_mode(2)
    assert client.operation_mode == 2
