import struct

import pytest

from babysense.ble.decoder import decode_payload


def test_decode_payload():
    data = struct.pack("<5f", 72.5, 98.0, 1.0, 10.7, 82.0)
    payload = decode_payload(data)
    assert payload == {
        "heart_rate": 72.5,
        "spo2": 98.0,
        "activity": 1,
        "battery_voltage": pytest.approx(10.7),
        "battery_percent": 82.0,
    }


def test_decode_payload_null_and_wrong_size():
    nan = float("nan")
    data = struct.pack("<5f", nan, nan, 0.0, 10.8, 100.0)
    payload = decode_payload(data)
    assert payload["heart_rate"] is None
    assert payload["spo2"] is None

    with pytest.raises(ValueError, match="exactly 20 bytes"):
        decode_payload(b"short")
