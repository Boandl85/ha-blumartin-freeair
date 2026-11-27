"""Fixtures for bluMartin freeAir tests."""

from __future__ import annotations

import base64
import binascii

import pytest
from py3rijndael import RijndaelCbc, ZeroPadding

pytest_plugins = ["pytest_homeassistant_custom_component"]

SERIAL = "36740"
PASSWORD = "geheim"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Allow loading the integration from custom_components."""
    return


def make_plain() -> bytearray:
    """A synthetic, plausible status telegram (48 bytes)."""
    raw = bytearray(48)
    raw[0] = 55  # humidity outdoor %
    raw[1] = 45  # humidity extract %
    raw[3] = 40  # temp outdoor low bits -> 40/8 = 5.0 °C
    raw[5] = 21 * 8 - 128  # temp extract 21.0 °C = 168 -> high nibble 1, low 7 bits 40
    raw[30] = 0b0001  # high nibble of temp extract
    raw[2] = 18 * 8 - 128  # temp supply 18.0 °C = 144 -> high 1, low 16
    raw[29] = 0b0010_0001  # comfort level bits (29,4,3) = 2 -> level 3; temp high = 1
    raw[13] = 40  # co2 low bits -> 40*16 = 640 ppm
    raw[22] = 7  # board version
    raw[38] = 4  # fan speed stage 4
    raw[47] = 0xC8  # rssi (aes128 position) = -56 dBm
    return raw


def encrypt(plain: bytes, aes256: bool) -> bytes:
    if aes256:
        iv = binascii.unhexlify("30313233343536373839303132333435")
        key = PASSWORD.ljust(32, "0")
    else:
        iv = binascii.unhexlify("000102030405060708090a0b0c0d0e0f")
        key = PASSWORD.ljust(16, "0")
    return RijndaelCbc(key=key, iv=iv, padding=ZeroPadding(16), block_size=16).encrypt(
        bytes(plain)
    )


def cloud_entry(aes256: bool = True) -> dict:
    return {
        "type": 1,
        "log": base64.b64encode(encrypt(make_plain(), aes256)).decode(),
        "timestamp": "2026-11-27 10:00:00",
        "versionCC3200": "2x22x0" if aes256 else "2x9x0",
        "versionMain": "1x5",
    }
