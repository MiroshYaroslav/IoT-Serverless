from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any

SENSOR_TYPES = {"temperature", "humidity", "illuminance", "camera"}


def validate_telemetry(payload: Any) -> list[str]:
    if not isinstance(payload, dict):
        return ["Request body must be a JSON object"]
    errors: list[str] = []
    for field in ("sensor_id", "sensor_type", "unit", "measured_at"):
        if not isinstance(payload.get(field), str) or not payload[field].strip():
            errors.append(f"{field} must be a non-empty string")
    sensor_type = payload.get("sensor_type")
    if not isinstance(sensor_type, str) or sensor_type not in SENSOR_TYPES:
        errors.append(f"sensor_type must be one of {sorted(SENSOR_TYPES)}")
    expected_units = {"temperature": "C", "humidity": "%", "illuminance": "lux", "camera": "bytes"}
    if isinstance(sensor_type, str) and sensor_type in expected_units and payload.get("unit") != expected_units[sensor_type]:
        errors.append(f"unit must be {expected_units[sensor_type]} for {sensor_type}")
    value = payload.get("value")
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        errors.append("value must be a number")
    location = payload.get("location")
    if not isinstance(location, dict):
        errors.append("location must be an object containing lat and lon")
    else:
        for coordinate in ("lat", "lon"):
            coordinate_value = location.get(coordinate)
            if (
                isinstance(coordinate_value, bool)
                or not isinstance(coordinate_value, (int, float))
                or not math.isfinite(coordinate_value)
            ):
                errors.append(f"location.{coordinate} must be a number")
            elif coordinate == "lat" and not -90 <= coordinate_value <= 90:
                errors.append("location.lat must be between -90 and 90")
            elif coordinate == "lon" and not -180 <= coordinate_value <= 180:
                errors.append("location.lon must be between -180 and 180")
    measured = payload.get("measured_at")
    if isinstance(measured, str):
        try:
            parsed = datetime.fromisoformat(measured.replace("Z", "+00:00"))
            if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
                raise ValueError
        except ValueError:
            errors.append("measured_at must be an ISO 8601 UTC datetime")
    if sensor_type == "camera" and (not isinstance(payload.get("image_key"), str) or not payload["image_key"].strip()):
        errors.append("image_key is required for camera telemetry")
    return errors
