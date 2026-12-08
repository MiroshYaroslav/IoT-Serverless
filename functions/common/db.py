from __future__ import annotations

import json
import os
from typing import Any

import pg8000.dbapi

_connection: Any | None = None


def get_connection() -> Any:
    global _connection
    if _connection is not None:
        try:
            cursor = _connection.cursor()
            try:
                cursor.execute("SELECT 1")
            finally:
                cursor.close()
            return _connection
        except Exception:
            try:
                _connection.close()
            except Exception:
                pass
            _connection = None
    connection = pg8000.dbapi.connect(
        host=os.environ["DB_HOST"],
        port=int(os.getenv("DB_PORT", "5432")),
        database=os.environ["DB_NAME"],
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        ssl_context=True,
        timeout=5,
    )
    try:
        initialize_schema(connection)
    except Exception:
        connection.close()
        raise
    _connection = connection
    return _connection


def initialize_schema(connection: Any) -> None:
    cursor = connection.cursor()
    try:
        cursor.execute(
            "CREATE TABLE IF NOT EXISTS sensor_measurements ("
            "message_id UUID PRIMARY KEY, sensor_id TEXT NOT NULL, sensor_type TEXT NOT NULL, "
            "value DOUBLE PRECISION NOT NULL, unit TEXT NOT NULL, value_secondary DOUBLE PRECISION, "
            "secondary_unit TEXT, location JSONB NOT NULL, measured_at TIMESTAMPTZ NOT NULL, "
            "is_anomaly BOOLEAN NOT NULL DEFAULT FALSE, details JSONB NOT NULL DEFAULT '{}'::jsonb, "
            "image_key TEXT, raw_payload JSONB NOT NULL)"
        )
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_sensor_measured_at ON sensor_measurements (sensor_id, measured_at DESC)")
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()


def insert_measurement(payload: dict[str, Any], processed: dict[str, Any]) -> bool:
    connection = get_connection()
    cursor = connection.cursor()
    try:
        cursor.execute(
            "INSERT INTO sensor_measurements "
            "(message_id, sensor_id, sensor_type, value, unit, value_secondary, secondary_unit, location, measured_at, is_anomaly, details, image_key, raw_payload) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::timestamptz, %s, %s::jsonb, %s, %s::jsonb) "
            "ON CONFLICT (message_id) DO NOTHING RETURNING message_id",
            (
                payload["message_id"], payload["sensor_id"], payload["sensor_type"], payload["value"], payload["unit"],
                processed.get("value_secondary"), processed.get("secondary_unit"), json.dumps(payload["location"]),
                payload["measured_at"], processed["is_anomaly"], json.dumps(processed.get("details", {})),
                payload.get("image_key"), json.dumps(payload),
            ),
        )
        inserted = cursor.fetchone() is not None
        connection.commit()
        return inserted
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
