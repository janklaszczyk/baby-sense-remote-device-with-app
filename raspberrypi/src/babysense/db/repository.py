from datetime import datetime
from typing import Iterable

import psycopg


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

CREATE_STATUS_SQL = """
CREATE TABLE IF NOT EXISTS baby_sense_bridge_status (
    id SMALLINT PRIMARY KEY DEFAULT 1,
    ble_connected BOOLEAN NOT NULL DEFAULT FALSE,
    last_successful_read TIMESTAMPTZ,
    last_error TEXT,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CHECK (id = 1)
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

SCHEMA_SQL = (
    CREATE_TABLE_SQL,
    CREATE_STATUS_SQL,
    "ALTER TABLE baby_sense_readings "
    "DROP CONSTRAINT IF EXISTS baby_sense_readings_activity_check",
    "ALTER TABLE baby_sense_readings ALTER COLUMN activity DROP NOT NULL",
    MIGRATE_ACTIVITY_SQL,
    "ALTER TABLE baby_sense_readings "
    "ADD CONSTRAINT baby_sense_readings_activity_check "
    "CHECK (activity IS NULL OR activity BETWEEN 0 AND 3)",
    "CREATE INDEX IF NOT EXISTS baby_sense_readings_received_at_idx "
    "ON baby_sense_readings (received_at DESC)",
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

UPSERT_STATUS_SQL = """
INSERT INTO baby_sense_bridge_status (
    id, ble_connected, last_successful_read, last_error, updated_at
) VALUES (1, %s, %s, %s, clock_timestamp())
ON CONFLICT (id) DO UPDATE SET
    ble_connected = EXCLUDED.ble_connected,
    last_successful_read = COALESCE(
        EXCLUDED.last_successful_read,
        baby_sense_bridge_status.last_successful_read
    ),
    last_error = EXCLUDED.last_error,
    updated_at = EXCLUDED.updated_at
"""


async def initialize_database(database_url: str) -> None:
    async with await psycopg.AsyncConnection.connect(database_url) as connection:
        for statement in SCHEMA_SQL:
            await connection.execute(statement)
        await connection.commit()


async def insert_reading(database_url: str, payload: dict) -> None:
    async with await psycopg.AsyncConnection.connect(database_url) as connection:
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
        await connection.execute(
            UPSERT_STATUS_SQL,
            (True, datetime.now().astimezone(), None),
        )
        await connection.commit()


async def update_status(database_url: str, connected: bool, error: str = None) -> None:
    try:
        async with await psycopg.AsyncConnection.connect(database_url) as connection:
            await connection.execute(
                UPSERT_STATUS_SQL,
                (connected, None, error),
            )
            await connection.commit()
    except psycopg.Error:
        return


async def latest_reading(database_url: str) -> dict | None:
    async with await psycopg.AsyncConnection.connect(database_url) as connection:
        async with connection.cursor() as cursor:
            await cursor.execute(
                """
                SELECT received_at, heart_rate, spo2, activity,
                       battery_voltage, battery_percent
                FROM baby_sense_readings
                ORDER BY received_at DESC
                LIMIT 1
                """
            )
            row = await cursor.fetchone()
    if row is None:
        return None
    return dict(
        zip(
            (
                "received_at",
                "heart_rate",
                "spo2",
                "activity",
                "battery_voltage",
                "battery_percent",
            ),
            row,
        )
    )


async def readings_between(
    database_url: str,
    start: datetime,
    end: datetime,
    limit: int = 5000,
) -> Iterable[dict]:
    async with await psycopg.AsyncConnection.connect(database_url) as connection:
        async with connection.cursor() as cursor:
            await cursor.execute(
                """
                SELECT received_at, heart_rate, spo2, activity,
                       battery_voltage, battery_percent
                FROM baby_sense_readings
                WHERE received_at >= %s AND received_at <= %s
                ORDER BY received_at ASC
                LIMIT %s
                """,
                (start, end, limit),
            )
            rows = await cursor.fetchall()
    names = (
        "received_at",
        "heart_rate",
        "spo2",
        "activity",
        "battery_voltage",
        "battery_percent",
    )
    return [dict(zip(names, row)) for row in rows]


async def bridge_status(database_url: str) -> dict | None:
    async with await psycopg.AsyncConnection.connect(database_url) as connection:
        async with connection.cursor() as cursor:
            await cursor.execute(
                """
                SELECT ble_connected, last_successful_read, last_error, updated_at
                FROM baby_sense_bridge_status
                WHERE id = 1
                """
            )
            row = await cursor.fetchone()
    if row is None:
        return None
    return dict(
        zip(
            ("ble_connected", "last_successful_read", "last_error", "updated_at"),
            row,
        )
    )
