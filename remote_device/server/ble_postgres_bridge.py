"""Poll XIAO BLE telemetry and store readings in PostgreSQL."""

import asyncio
import logging
import math
import os
import struct

import psycopg
from bleak import BleakClient, BleakScanner
from bleak.exc import BleakError


DEVICE_NAME = os.getenv("BABY_SENSE_BLE_NAME", "BabySense")
CHARACTERISTIC_UUID = "7f510002-1b15-4f4b-9f35-7e7d6a5a0001"
DATABASE_URL = os.getenv("BABY_SENSE_DATABASE_URL")
POLL_INTERVAL_SECONDS = 1.0
SCAN_TIMEOUT_SECONDS = 5.0

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS baby_sense_readings (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    received_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    heart_rate DOUBLE PRECISION,
    spo2 DOUBLE PRECISION,
    activity SMALLINT,
    battery_voltage DOUBLE PRECISION,
    battery_percent DOUBLE PRECISION
)
"""

MIGRATE_ACTIVITY_SQL = """
DO $$
DECLARE
    activity_type TEXT;
BEGIN
    SELECT data_type INTO activity_type
    FROM information_schema.columns
    WHERE table_schema = current_schema()
      AND table_name = 'baby_sense_readings'
      AND column_name = 'activity';

    IF activity_type = 'text' THEN
        ALTER TABLE baby_sense_readings
        ALTER COLUMN activity TYPE SMALLINT
        USING CASE activity
            WHEN 'NEG' THEN 0
            WHEN 'POS' THEN 1
            ELSE NULL
        END;
    END IF;
END;
$$
"""

_SCHEMA_SQL = (
    CREATE_TABLE_SQL,
    "ALTER TABLE baby_sense_readings "
    "DROP CONSTRAINT IF EXISTS baby_sense_readings_activity_check",
    "ALTER TABLE baby_sense_readings ALTER COLUMN activity DROP NOT NULL",
    MIGRATE_ACTIVITY_SQL,
    "ALTER TABLE baby_sense_readings "
    "ADD CONSTRAINT baby_sense_readings_activity_check "
    "CHECK (activity IS NULL OR activity BETWEEN 0 AND 3)",
)

INSERT_READING_SQL = """
INSERT INTO baby_sense_readings (
    heart_rate,
    spo2,
    activity,
    battery_voltage,
    battery_percent
) VALUES (%s, %s, %s, %s, %s)
"""

_WIRE_FORMAT = "<5f"


def decode_payload(data):
    if len(data) != struct.calcsize(_WIRE_FORMAT):
        raise ValueError("BLE telemetry characteristic must contain exactly 20 bytes")

    values = struct.unpack(_WIRE_FORMAT, data)
    payload = {}
    for field, value in zip(
        ("heart_rate", "spo2", "activity", "battery_voltage", "battery_percent"),
        values,
    ):
        if math.isnan(value):
            payload[field] = None
        elif not math.isfinite(value):
            raise ValueError("BLE field {} must be finite or null".format(field))
        else:
            payload[field] = value

    activity = payload["activity"]
    if activity is not None and (
        not activity.is_integer() or not 0 <= activity <= 3
    ):
        raise ValueError("BLE activity must be null or an integer from 0 to 3")
    if activity is not None:
        payload["activity"] = int(activity)
    return payload


async def store_readings():
    if not DATABASE_URL:
        raise RuntimeError("Set BABY_SENSE_DATABASE_URL before starting the bridge")

    while True:
        try:
            device = await BleakScanner.find_device_by_name(
                DEVICE_NAME,
                timeout=SCAN_TIMEOUT_SECONDS,
            )
            if device is None:
                logging.warning("BLE device %s not found; rescanning", DEVICE_NAME)
                await asyncio.sleep(1)
                continue

            async with await psycopg.AsyncConnection.connect(DATABASE_URL) as connection:
                for statement in _SCHEMA_SQL:
                    await connection.execute(statement)
                await connection.commit()

                async with BleakClient(device) as client:
                    if client.services.get_characteristic(CHARACTERISTIC_UUID) is None:
                        raise RuntimeError(
                            "Connected device is missing the telemetry characteristic"
                        )
                    logging.info("Connected to BLE telemetry device %s", DEVICE_NAME)

                    while client.is_connected:
                        data = await client.read_gatt_char(CHARACTERISTIC_UUID)
                        payload = decode_payload(data)
                        await connection.execute(
                            INSERT_READING_SQL,
                            (
                                payload["heart_rate"],
                                payload["spo2"],
                                payload["activity"],
                                payload["battery_voltage"],
                                payload["battery_percent"],
                            ),
                        )
                        await connection.commit()
                        logging.info("Stored telemetry: %s", payload)
                        await asyncio.sleep(POLL_INTERVAL_SECONDS)
        except (BleakError, OSError, psycopg.Error, ValueError) as error:
            logging.error("BLE/PostgreSQL telemetry error: %s", error)
            await asyncio.sleep(2)


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    asyncio.run(store_readings())


if __name__ == "__main__":
    main()
