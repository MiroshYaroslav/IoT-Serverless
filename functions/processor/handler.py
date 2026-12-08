from __future__ import annotations

import json
import logging
import os
from decimal import Decimal
from typing import Any

import boto3

from functions.common.db import insert_measurement

LOGGER = logging.getLogger(__name__)
_dynamodb: Any | None = None


def process_measurement(payload: dict[str, Any]) -> dict[str, Any]:
    sensor_type = payload.get("sensor_type")
    value = payload.get("value")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("value must be numeric")
    processed: dict[str, Any] = {"is_anomaly": False, "details": {}}
    if sensor_type == "temperature":
        if not -50.0 <= value <= 100.0:
            raise ValueError("temperature must be between -50 and 100 C")
        processed.update(value_secondary=round(value * 9 / 5 + 32, 2), secondary_unit="F", is_anomaly=value < 5.0 or value > 35.0)
    elif sensor_type == "humidity":
        if not 0.0 <= value <= 100.0:
            raise ValueError("humidity must be between 0 and 100 percent")
        processed.update(details={"deviation_from_50": round(value - 50.0, 2)}, is_anomaly=value < 20.0 or value > 80.0)
    elif sensor_type == "illuminance":
        if not 0.0 <= value <= 100000.0:
            raise ValueError("illuminance must be between 0 and 100000 lux")
        level = "low" if value < 100.0 else "normal" if value <= 10000.0 else "bright"
        processed.update(details={"light_level": level}, is_anomaly=value > 10000.0)
    elif sensor_type == "camera":
        size = value
        image_key = payload.get("image_key")
        if not isinstance(image_key, str) or not image_key.strip():
            raise ValueError("camera image_key must be a non-empty string")
        if isinstance(size, bool) or not isinstance(size, int) or not 0 < size <= 1048576:
            raise ValueError("camera image size must be between 1 and 1048576 bytes")
        processed.update(is_anomaly=size > 900000, details={"image_size_bytes": size})
    else:
        raise ValueError(f"Unsupported sensor_type: {sensor_type}")
    return processed


def store_raw(payload: dict[str, Any]) -> None:
    global _dynamodb
    table_name = os.getenv("DYNAMODB_TABLE")
    if not table_name:
        return
    if _dynamodb is None:
        _dynamodb = boto3.resource("dynamodb")
    decimal_payload = json.loads(json.dumps(payload), parse_float=Decimal)
    _dynamodb.Table(table_name).put_item(Item={"sensor_id": payload["sensor_id"], "measured_at": payload["measured_at"], "payload": decimal_payload})


def process_record(body: str | dict[str, Any]) -> bool:
    payload = json.loads(body) if isinstance(body, str) else body
    processed = process_measurement(payload)
    store_raw(payload)
    return insert_measurement(payload, processed)


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    failures = []
    for record in event.get("Records", []):
        message_id = record.get("messageId", "unknown")
        try:
            process_record(record["body"])
        except Exception:
            LOGGER.exception("Failed to process SQS message %s", message_id)
            if message_id != "unknown":
                failures.append({"itemIdentifier": message_id})
    return {"batchItemFailures": failures}
