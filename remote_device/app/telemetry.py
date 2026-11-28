"""Vital-sign payloads and BLE GATT telemetry transport."""

try:
    import ustruct as struct
except ImportError:
    import struct

from app import config


_PAYLOAD_FIELDS = (
    "heart_rate",
    "spo2",
    "activity",
    "battery_voltage",
    "battery_percent",
)
_WIRE_FORMAT = "<5f"


def build_payload(heart_rate, spo2, activity, battery_voltage, battery_percent):
    return {
        "heart_rate": heart_rate,
        "spo2": spo2,
        "activity": activity,
        "battery_voltage": battery_voltage,
        "battery_percent": battery_percent,
    }


class TelemetryTransport:
    def publish(self, payload):
        raise NotImplementedError("Implement a telemetry transport")


class BLETelemetryTransport(TelemetryTransport):
    """Expose a five-float telemetry record through ubluepy GATT."""

    def __init__(self):
        try:
            import ubluepy
        except ImportError:
            raise ImportError("This MicroPython firmware has no ubluepy module")

        service = ubluepy.Service(
            ubluepy.UUID(config.BLE_TELEMETRY_SERVICE_UUID)
        )
        self._characteristic = ubluepy.Characteristic(
            ubluepy.UUID(config.BLE_TELEMETRY_CHARACTERISTIC_UUID),
            props=ubluepy.Characteristic.PROP_READ,
        )
        service.addCharacteristic(self._characteristic)

        self._peripheral = ubluepy.Peripheral()
        self._peripheral.addService(service)
        self._disconnect_event = ubluepy.constants.EVT_GAP_DISCONNECTED
        self._peripheral.setConnectionHandler(self._connection_event)
        self._peripheral.advertise(device_name=config.BLE_DEVICE_NAME)

        self.publish(build_payload(None, None, None, None, None))

    def _connection_event(self, event, handle, data):
        if event == self._disconnect_event:
            self._peripheral.advertise(device_name=config.BLE_DEVICE_NAME)

    @staticmethod
    def _encode_payload(payload):
        if set(payload) != set(_PAYLOAD_FIELDS):
            raise ValueError("BLE payload must contain exactly the five telemetry fields")

        values = []
        for field in _PAYLOAD_FIELDS:
            value = payload[field]
            if field == "activity" and value is not None:
                if (
                    isinstance(value, bool)
                    or not isinstance(value, int)
                    or not 0 <= value <= 3
                ):
                    raise ValueError("BLE activity must be null or an integer from 0 to 3")
            elif value is not None and (
                isinstance(value, bool) or not isinstance(value, (int, float))
            ):
                raise ValueError("BLE field {} must be a number or null".format(field))

            values.append(float("nan") if value is None else float(value))

        return struct.pack(_WIRE_FORMAT, *values)

    def publish(self, payload):
        self._characteristic.write(self._encode_payload(payload))
