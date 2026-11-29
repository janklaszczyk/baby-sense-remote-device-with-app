import math
import struct


WIRE_FORMAT = "<5f"


def decode_payload(data: bytes) -> dict:
    expected_size = struct.calcsize(WIRE_FORMAT)
    if len(data) != expected_size:
        raise ValueError(
            f"BLE telemetry characteristic must contain exactly {expected_size} bytes"
        )

    values = struct.unpack(WIRE_FORMAT, data)
    payload = {}
    for field, value in zip(
        ("heart_rate", "spo2", "activity", "battery_voltage", "battery_percent"),
        values,
    ):
        if math.isnan(value):
            payload[field] = None
        elif not math.isfinite(value):
            raise ValueError(f"BLE field {field} must be finite or null")
        else:
            payload[field] = value

    activity = payload["activity"]
    if activity is not None:
        if not activity.is_integer() or not 0 <= activity <= 3:
            raise ValueError("BLE activity must be null or an integer from 0 to 3")
        payload["activity"] = int(activity)
    return payload
