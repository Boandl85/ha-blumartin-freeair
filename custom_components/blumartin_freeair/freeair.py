"""Protocol library for bluMartin freeAir 100 ventilation units.

Decodes the encrypted status telegram of a freeAir 100, either fetched from
the freeair-connect.de cloud or pushed by the device to a local server.

Based on the FreeAir library of mampfes/ha_freeair_connect
(MIT License, Copyright (c) 2023 Steffen Zimmermann), which in turn was
derived from the freeair-connect.de web frontend and the FHEM module
60_freeairconnect.pm. Changes in this fork:
- errors are raised instead of logged, so Home Assistant can mark the
  entities unavailable
- request timeouts
- the RSSI byte position follows the encryption actually used for a payload
  (idea from the open upstream pull request #30)
- setting comfort level / operation mode before the first data arrived no
  longer crashes
"""

from __future__ import annotations

import base64
import binascii
from datetime import datetime
from typing import Any

import requests
from py3rijndael import RijndaelCbc, ZeroPadding

BASE_URL = "https://freeair-connect.de/api"
REQUEST_TIMEOUT = 20  # seconds

_DEFAULT_HEADERS = {"Accept-Encoding": "gzip, deflate"}


class FreeAirError(Exception):
    """Base error of this library."""


class FreeAirAuthError(FreeAirError):
    """The cloud rejected serial number or password."""


class FreeAirConnectionError(FreeAirError):
    """The cloud could not be reached or sent no data."""


class _BitSlice:
    def __init__(self, bytepos: int, bitoffset: int, length: int) -> None:
        self._bytepos = bytepos
        self._bitoffset = bitoffset
        self._length = length  # in bits

    def get_bit_string(self, data: bytes) -> str:
        bits = "{:0{}b}".format(data[self._bytepos], 8)
        offset = 8 - self._bitoffset - self._length
        return bits[offset : offset + self._length]


OPERATION_MODES = {
    0: "comfort",
    1: "comfort",
    2: "sleep",
    3: "turbo",
    4: "turbo_cool",
    5: "service",
    6: "test",
    7: "manufacturer",
}

CONTROL_AUTO_MODES = {
    0: "min_ventilation",
    1: "humidity_reduction_rel",
    2: "humidity_reduction_abs",
    3: "active_cooling",
    4: "co2_reduction",
    5: "water_insertion",
    6: "outdoor_temp_lt_22_degc",
    7: "humidity_input",
}

# Fan speed [%] -> (rpm clean filter, rpm full filter)
_FILTER_RPMS_SUPPLY = [
    [20, 870, 1510],
    [30, 1000, 1640],
    [40, 1230, 1870],
    [50, 1460, 2100],
    [60, 1690, 2410],
    [70, 1910, 2630],
    [85, 2230, 2950],
    [100, 2540, 3260],
    [0, 0, 0],
]
_FILTER_RPMS_EXTRACT = [
    [20, 920, 1560],
    [30, 1040, 1680],
    [40, 1260, 1900],
    [50, 1480, 2200],
    [60, 1700, 2420],
    [70, 1910, 2710],
    [85, 2210, 2930],
    [100, 2480, 3200],
    [0, 0, 0],
]


def _is_aes128_firmware(version: str) -> bool:
    parts = version.split("x")
    major = int(parts[0])
    minor = int(parts[1])
    return major == 2 and (minor <= 13 or minor in (20, 21))


class Data:
    """One decoded status telegram."""

    def __init__(
        self,
        rawdata: bytes,
        timestamp: datetime,
        version: str,
        version_fa100: str,
        crypt256: bool | None = None,
    ) -> None:
        self._data = rawdata
        self._timestamp = timestamp
        self._version = version
        self._version_fa100 = version_fa100
        # Encryption actually used for this payload; None = derive from firmware.
        self._crypt256 = crypt256
        self._assumed_states: dict[str, int] = {}

    # --- assumed states (value was just set, device has not confirmed yet) ---

    def set_comfort_level(self, value: int) -> None:
        self._assumed_states["comfort_level"] = value

    def set_operation_mode(self, value: int) -> None:
        self._assumed_states["operation_mode"] = value

    @property
    def is_comfort_level_assumed(self) -> bool:
        return "comfort_level" in self._assumed_states

    @property
    def is_operation_mode_assumed(self) -> bool:
        return "operation_mode" in self._assumed_states

    # --- meta ---

    @property
    def timestamp(self) -> datetime:
        return self._timestamp

    @property
    def version(self) -> str:
        return self._version.replace("x", ".")

    @property
    def version_fa100(self) -> str:
        return self._version_fa100.replace("x", ".")

    @property
    def board_version(self) -> int:
        return self._data[22]

    # --- climate ---

    @property
    def humidity_outdoor_rel(self) -> int:
        return self._data[0]

    @property
    def humidity_extract_rel(self) -> int:
        return self._data[1]

    @property
    def temp_supply(self) -> float:
        return self._temp(29, 2)

    @property
    def temp_outdoor(self) -> float:
        return self._temp(32, 3)

    @property
    def temp_exhaust(self) -> float:
        return self._temp(31, 4)

    @property
    def temp_extract(self) -> float:
        return self._temp(30, 5)

    @property
    def temp_virt_sup_exit(self) -> float:
        return self._temp(33, 6)

    @property
    def co2_extract(self) -> int:
        return self._extract([_BitSlice(36, 5, 1), _BitSlice(13, 0, 7)]) * 16

    @property
    def air_pressure(self) -> int:
        return self._extract([_BitSlice(39, 0, 5), _BitSlice(34, 0, 4)]) + 700

    # --- control ---

    @property
    def comfort_level(self) -> int:
        return self._assumed_states.get(
            "comfort_level", self._extract([_BitSlice(29, 4, 3)]) + 1
        )

    @property
    def operation_mode(self) -> int:
        return self._assumed_states.get(
            "operation_mode", self._extract([_BitSlice(30, 4, 3)])
        )

    @property
    def operation_mode_str(self) -> str | None:
        return OPERATION_MODES.get(self.operation_mode)

    @property
    def control_auto(self) -> int:
        return self._extract([_BitSlice(31, 4, 3)])

    @property
    def control_auto_str(self) -> str | None:
        return CONTROL_AUTO_MODES.get(self.control_auto)

    @property
    def humidity_reduction_mode(self) -> bool:
        return bool(self._extract([_BitSlice(37, 5, 1)]))

    @property
    def fan_lim_2nd_room(self) -> bool:
        return bool(self._extract([_BitSlice(35, 6, 1)]))

    @property
    def b_2nd_room_only_20(self) -> bool:
        return bool(self._extract([_BitSlice(35, 5, 1)]))

    @property
    def summer_cooling(self) -> bool:
        return bool(self._extract([_BitSlice(37, 6, 1)]))

    @property
    def deicing(self) -> bool:
        return bool(self._extract([_BitSlice(23, 6, 1)]))

    # --- fans, air flow, filters ---

    @property
    def fan_speed(self) -> int:
        return self._extract([_BitSlice(38, 0, 4)])

    @property
    def fan_speed_supply(self) -> int:
        return self._extract([_BitSlice(37, 0, 5), _BitSlice(9, 0, 7)])

    @property
    def fan_speed_extract(self) -> int:
        return self._extract([_BitSlice(36, 0, 5), _BitSlice(7, 0, 7)])

    @property
    def air_flow_avg(self) -> int:
        return self._extract([_BitSlice(35, 0, 5)])

    @property
    def air_flow(self) -> int:
        return self.fan_speed * 10 if self.fan_speed > 2 else self.air_flow_avg

    @property
    def filter_supply_full(self) -> bool:
        return bool(self._extract([_BitSlice(34, 5, 1)]))

    @property
    def filter_extract_full(self) -> bool:
        return bool(self._extract([_BitSlice(34, 6, 1)]))

    @property
    def filter_status_supply(self) -> int | None:
        return self._filter_status(self.fan_speed_supply, _FILTER_RPMS_SUPPLY)

    @property
    def filter_status_extract(self) -> int | None:
        return self._filter_status(self.fan_speed_extract, _FILTER_RPMS_EXTRACT)

    @property
    def filter_hours(self) -> int:
        return self._extract(
            [_BitSlice(40, 4, 2), _BitSlice(17, 0, 7), _BitSlice(16, 0, 7)]
        )

    @property
    def operating_hours(self) -> int:
        return self._extract(
            [_BitSlice(40, 0, 4), _BitSlice(15, 0, 7), _BitSlice(14, 0, 7)]
        )

    # --- derived values ---

    @property
    def energy_savings(self) -> float:
        if self.temp_extract - self.temp_outdoor < 2:
            return 0
        return round(
            (self.air_flow * (self.temp_supply - self.temp_outdoor)) / 3 + 0.5, 1
        )

    @property
    def heat_recovery(self) -> float:
        if self.air_flow == 0 or self.temp_extract - self.temp_outdoor < 2:
            return 100
        return round(
            100
            * (
                1
                - (self.temp_extract - self.temp_supply)
                / (self.temp_extract - self.temp_outdoor)
            )
            + 0.5,
            1,
        )

    # --- diagnostics ---

    @property
    def rssi(self) -> int:
        # AES-256 payloads store RSSI at byte 43, AES-128 payloads at byte 47
        byte_pos = 43 if self._is_crypt256 else 47
        return self._as_signed(self._data[byte_pos], 8)

    @property
    def error_state(self) -> int:
        return self._extract([_BitSlice(24, 0, 5)])

    @property
    def has_error(self) -> bool:
        # 0 = no error, 22 = informational only
        return self.error_state not in (0, 22)

    # --- helpers ---

    @property
    def _is_crypt256(self) -> bool:
        if self._crypt256 is not None:
            return self._crypt256
        return not _is_aes128_firmware(self._version)

    def _temp(self, high_byte: int, low_byte: int) -> float:
        val = self._extract([_BitSlice(high_byte, 0, 4), _BitSlice(low_byte, 0, 7)])
        return self._as_signed(val, 11) / 8

    @staticmethod
    def _as_signed(value: int, bits: int) -> int:
        max_unsigned = 2**bits
        if value >= max_unsigned / 2:
            value -= max_unsigned
        return value

    def _extract(self, slices: list[_BitSlice]) -> int:
        return int("".join(s.get_bit_string(self._data) for s in slices), 2)

    def _filter_status(self, fan_rpm: int, filter_rpms: list[list[float]]) -> int | None:
        fan_speed = self.fan_speed * 10
        for speed, rpm_clean, rpm_full in filter_rpms:
            if speed < fan_speed:
                continue
            diff = rpm_full - rpm_clean
            if fan_rpm < rpm_clean - diff / 2:
                return 0
            if fan_rpm < rpm_clean + diff * 0.4:
                return 1
            if fan_rpm < rpm_clean + diff * 0.7:
                return 2
            if fan_rpm < rpm_clean + diff * 0.95:
                return 3
            return 4
        return None


def _decrypt(password: str, encrypted: bytes, aes256: bool) -> bytes:
    if aes256:
        iv = binascii.unhexlify("30313233343536373839303132333435")
        key = password.ljust(32, "0")
    else:
        iv = binascii.unhexlify("000102030405060708090a0b0c0d0e0f")
        key = password.ljust(16, "0")
    rijndael = RijndaelCbc(key=key, iv=iv, padding=ZeroPadding(16), block_size=16)
    return rijndael.decrypt(encrypted)


class FreeAirClient:
    """One freeAir unit, reached via the cloud or by local push.

    All network methods are blocking; call them from an executor.
    """

    def __init__(self, serial_no: str, password: str, local: bool = False) -> None:
        self.serial_no = serial_no
        self._password = password
        self._local = local
        self._session = requests.Session()
        self._session.headers.update(_DEFAULT_HEADERS)
        self.data: Data | None = None
        self.error_text: dict[str, str] = {}
        # Last values set by the user. The device does not report them back in
        # local mode, so they are kept here and re-applied to new telegrams.
        self._comfort_level: int | None = None
        self._operation_mode: int | None = None

    # --- cloud ---

    def login(self) -> None:
        """Log in to the cloud. Raises FreeAirAuthError / FreeAirConnectionError."""
        try:
            r = self._session.post(
                f"{BASE_URL}/login.php",
                data={"serialnumber": self.serial_no, "serial_password": self._password},
                timeout=REQUEST_TIMEOUT,
            )
            r.raise_for_status()
            response = r.json()
        except (requests.RequestException, ValueError) as err:
            raise FreeAirConnectionError(f"Login request failed: {err}") from err
        if not response.get("showLogout"):
            raise FreeAirAuthError(
                f"Login failed: {response.get('serverMessage', 'unknown error')}"
            )

    def fetch(self) -> Data:
        """Fetch and decode the newest telegram from the cloud."""
        self.login()
        try:
            r = self._session.get(
                f"{BASE_URL}/values.php",
                params={"serialnumber": self.serial_no},
                timeout=REQUEST_TIMEOUT,
            )
            r.raise_for_status()
            entries = r.json()
        except (requests.RequestException, ValueError) as err:
            raise FreeAirConnectionError(f"Fetching values failed: {err}") from err

        entry = next((e for e in entries if e.get("type") == 1), None)
        if entry is None:
            raise FreeAirConnectionError("The cloud sent no data for this unit")

        version = entry["versionCC3200"]
        aes256 = not _is_aes128_firmware(version)
        data = Data(
            _decrypt(self._password, base64.b64decode(entry["log"]), aes256),
            datetime.strptime(entry["timestamp"], "%Y-%m-%d %H:%M:%S"),
            version,
            entry["versionMain"],
            crypt256=aes256,
        )
        self._apply_assumed(data, local=False)
        self.data = data
        self._update_error_text()
        return data

    # --- local push ---

    def parse_local(
        self, encrypted: bytes, timestamp: datetime, version: str
    ) -> Data:
        """Decode a telegram pushed by the device. Local push is always AES-128."""
        data = Data(
            _decrypt(self._password, encrypted, aes256=False),
            timestamp,
            version,
            version,
            crypt256=False,
        )
        self._apply_assumed(data, local=True)
        self.data = data
        return data

    def update_error_text(self) -> None:
        """Look up the error text in the cloud (best effort, blocking)."""
        self._update_error_text()

    # --- control ---

    @property
    def comfort_level(self) -> int | None:
        return self._comfort_level

    @property
    def operation_mode(self) -> int | None:
        return self._operation_mode

    def set_comfort_level(self, value: int) -> None:
        if not 1 <= value <= 5:
            raise ValueError("Comfort level must be between 1 and 5")
        self._set(value, self._operation_mode or self._current("operation_mode") or 1)

    def set_operation_mode(self, value: int) -> None:
        if not 1 <= value <= 4:
            raise ValueError("Operation mode must be between 1 and 4")
        self._set(self._comfort_level or self._current("comfort_level") or 3, value)

    def _current(self, attr: str) -> int | None:
        return getattr(self.data, attr, None) if self.data else None

    def _set(self, comfort_level: int, operation_mode: int) -> None:
        if operation_mode == 0:
            operation_mode = 1
        self._comfort_level = comfort_level
        self._operation_mode = operation_mode
        if self.data:
            self.data.set_comfort_level(comfort_level)
            self.data.set_operation_mode(operation_mode)
        if self._local:
            # The device asks for these values on its next control request.
            return
        try:
            r = self._session.post(
                f"{BASE_URL}/button.php",
                data={
                    "serialnumber": self.serial_no,
                    "CL": comfort_level,
                    "OM": operation_mode,
                },
                timeout=REQUEST_TIMEOUT,
            )
            r.raise_for_status()
        except requests.RequestException as err:
            raise FreeAirConnectionError(f"Sending the new values failed: {err}") from err

    # --- internals ---

    def _apply_assumed(self, data: Data, local: bool) -> None:
        if not local:
            # The cloud reports the real values; forget what we set.
            self._comfort_level = None
            self._operation_mode = None
            return
        if self._comfort_level is None:
            self._comfort_level = data.comfort_level
        if self._operation_mode is None:
            self._operation_mode = data.operation_mode
        data.set_comfort_level(self._comfort_level)
        data.set_operation_mode(self._operation_mode)

    def _update_error_text(self) -> None:
        if not self.data or not self.data.has_error:
            self.error_text = {}
            return
        try:
            r = self._session.get(
                f"{BASE_URL}/error.php",
                params={"errId": self.data.error_state},
                timeout=REQUEST_TIMEOUT,
            )
            r.raise_for_status()
            err: Any = r.json()
            self.error_text = {"en": err["en"]["long"], "de": err["de"]["long"]}
        except (requests.RequestException, ValueError, KeyError, TypeError):
            self.error_text = {}
