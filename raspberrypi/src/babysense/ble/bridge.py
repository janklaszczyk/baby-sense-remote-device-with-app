import asyncio
import logging

import psycopg
from bleak import BleakClient, BleakScanner
from bleak.exc import BleakError

from babysense.config import Settings
from babysense.ble.decoder import decode_payload
from babysense.db.repository import (
    initialize_database,
    insert_reading,
    update_status,
)


async def store_readings(settings: Settings | None = None) -> None:
    settings = settings or Settings.from_env()
    if not settings.database_url:
        raise RuntimeError(
            "Set BABY_SENSE_DATABASE_URL before starting the bridge"
        )

    await initialize_database(settings.database_url)
    reconnect_delay = settings.reconnect_initial_seconds

    while True:
        try:
            device = await BleakScanner.find_device_by_name(
                settings.ble_name,
                timeout=settings.scan_timeout_seconds,
            )
            if device is None:
                await update_status(
                    settings.database_url,
                    False,
                    f"Device {settings.ble_name} not found",
                )
                logging.warning(
                    "BLE device %s not found; rescanning",
                    settings.ble_name,
                )
                await asyncio.sleep(reconnect_delay)
                reconnect_delay = min(
                    reconnect_delay * 2,
                    settings.reconnect_max_seconds,
                )
                continue

            async with BleakClient(device) as client:
                if (
                    client.services.get_characteristic(settings.ble_uuid)
                    is None
                ):
                    raise RuntimeError(
                        "Connected device is missing the telemetry characteristic"
                    )

                reconnect_delay = settings.reconnect_initial_seconds
                await update_status(settings.database_url, True)
                logging.info(
                    "Connected to BLE telemetry device %s",
                    settings.ble_name,
                )

                while client.is_connected:
                    data = await client.read_gatt_char(settings.ble_uuid)
                    payload = decode_payload(data)
                    await insert_reading(settings.database_url, payload)
                    logging.info("Stored telemetry: %s", payload)
                    await asyncio.sleep(settings.poll_interval_seconds)

        except (
            BleakError,
            EOFError,
            OSError,
            TimeoutError,
            psycopg.Error,
            RuntimeError,
            ValueError,
        ) as error:
            message = str(error)
            logging.error("BLE/PostgreSQL telemetry error: %s", message)
            await update_status(settings.database_url, False, message)
            await asyncio.sleep(reconnect_delay)
            reconnect_delay = min(
                reconnect_delay * 2,
                settings.reconnect_max_seconds,
            )

        except Exception as error:
            message = f"Unexpected bridge failure: {error}"
            logging.exception(message)
            await update_status(settings.database_url, False, message)
            await asyncio.sleep(reconnect_delay)


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    asyncio.run(store_readings())


if __name__ == "__main__":
    main()
