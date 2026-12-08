from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
import random
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

CONFIG_PATH = Path(__file__).with_name("config.json")
LOGGER = logging.getLogger("iot-emulator")


def load_config() -> dict[str, Any]:
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    config["base_url"] = os.getenv("API_BASE_URL", config["base_url"]).rstrip("/")
    config["api_key"] = os.getenv("API_KEY", config["api_key"])
    config["duration_seconds"] = int(os.getenv("DURATION_SECONDS", config["duration_seconds"]))
    config["temp_interval_ms"] = min(100, max(20, int(os.getenv("TEMP_INTERVAL_MS", config["temp_interval_ms"]))))
    config["hum_interval_ms"] = min(100, max(20, int(os.getenv("HUM_INTERVAL_MS", config["hum_interval_ms"]))))
    config["lux_interval_ms"] = min(100, max(20, int(os.getenv("LUX_INTERVAL_MS", config["lux_interval_ms"]))))
    config["enable_camera"] = os.getenv("ENABLE_CAMERA", str(config["enable_camera"])).lower() in {"1", "true", "yes"}
    config["camera_interval_seconds"] = min(30, max(10, int(os.getenv("CAMERA_INTERVAL_SECONDS", config["camera_interval_seconds"]))))
    return config


def measured_at() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def sensor_value(sensor_type: str) -> tuple[float, str]:
    ranges = {
        "temperature": (-5.0, 35.0, "C"),
        "humidity": (25.0, 75.0, "%"),
        "illuminance": (100.0, 12000.0, "lux"),
    }
    low, high, unit = ranges[sensor_type]
    value = random.uniform(low, high)
    if random.random() < 0.05:
        anomalies = {"temperature": (-60.0, 110.0), "humidity": (-10.0, 110.0), "illuminance": (110000.0, 150000.0)}
        value = random.uniform(*anomalies[sensor_type])
    return round(value, 2), unit


def telemetry_payload(config: dict[str, Any], sensor_type: str) -> dict[str, Any]:
    value, unit = sensor_value(sensor_type)
    return {
        "sensor_id": config["sensor_ids"][sensor_type],
        "sensor_type": sensor_type,
        "value": value,
        "unit": unit,
        "location": config["location"],
        "measured_at": measured_at(),
    }


def jpeg_bytes() -> bytes:
    return base64.b64decode("/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAP//////////////////////////////////////////////////////////////////////////////////////2wBDAf//////////////////////////////////////////////////////////////////////////////////////wAARCAABAAEDASIAAhEBAxEB/8QAFQABAQAAAAAAAAAAAAAAAAAAAAX/xAAUEAEAAAAAAAAAAAAAAAAAAAAA/9oADAMBAAIQAxAAAAF//8QAFBABAAAAAAAAAAAAAAAAAAAAAP/aAAgBAQABBQJ//8QAFBEBAAAAAAAAAAAAAAAAAAAAAP/aAAgBAwEBPwF//8QAFBEBAAAAAAAAAAAAAAAAAAAAAP/aAAgBAgEBPwF//8QAFBABAAAAAAAAAAAAAAAAAAAAAP/aAAgBAQAGPwJ//8QAFBABAAAAAAAAAAAAAAAAAAAAAP/aAAgBAQABPyF//9oADAMBAAIAAwAAABAf/8QAFBEBAAAAAAAAAAAAAAAAAAAAAP/aAAgBAwEBPxB//8QAFBEBAAAAAAAAAAAAAAAAAAAAAP/aAAgBAgEBPxB//8QAFBABAAAAAAAAAAAAAAAAAAAAAP/aAAgBAQABPxB//9k=")


async def send_sensor(client: httpx.AsyncClient, config: dict[str, Any], sensor_type: str, interval_ms: int, stats: dict[str, int], stop_at: float) -> None:
    while time.monotonic() < stop_at:
        payload = telemetry_payload(config, sensor_type)
        try:
            response = await client.post("/telemetry", json=payload)
            if response.status_code == 202:
                stats["sent"] += 1
            else:
                stats["errors"] += 1
                LOGGER.warning("%s rejected: %s %s", sensor_type, response.status_code, response.text)
        except httpx.HTTPError as error:
            stats["errors"] += 1
            LOGGER.warning("%s request failed: %s", sensor_type, error)
        await asyncio.sleep(interval_ms / 1000)


async def send_camera(client: httpx.AsyncClient, config: dict[str, Any], stats: dict[str, int], stop_at: float) -> None:
    sensor_id = config["sensor_ids"]["camera"]
    while time.monotonic() < stop_at:
        try:
            upload = await client.post(f"/sensors/{sensor_id}/upload-url")
            upload.raise_for_status()
            details = upload.json()
            image = jpeg_bytes()
            async with httpx.AsyncClient(timeout=30) as s3_client:
                put_response = await s3_client.put(details["upload_url"], content=image, headers={"Content-Type": "image/jpeg"})
            put_response.raise_for_status()
            payload = {
                "sensor_id": sensor_id,
                "sensor_type": "camera",
                "value": len(image),
                "unit": "bytes",
                "location": config["location"],
                "measured_at": measured_at(),
                "image_key": details["object_key"],
            }
            response = await client.post("/telemetry", json=payload)
            if response.status_code == 202:
                stats["sent"] += 1
            else:
                stats["errors"] += 1
                LOGGER.warning("camera telemetry rejected: %s %s", response.status_code, response.text)
        except (httpx.HTTPError, KeyError, ValueError) as error:
            stats["errors"] += 1
            LOGGER.warning("camera upload failed: %s", error)
        await asyncio.sleep(config["camera_interval_seconds"])


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    config = load_config()
    headers = {"x-api-key": config["api_key"]}
    stats = {"sent": 0, "errors": 0}
    stop_at = time.monotonic() + config["duration_seconds"]
    async with httpx.AsyncClient(base_url=config["base_url"], headers=headers, timeout=10) as client:
        jobs = [
            asyncio.create_task(send_sensor(client, config, "temperature", config["temp_interval_ms"], stats, stop_at)),
            asyncio.create_task(send_sensor(client, config, "humidity", config["hum_interval_ms"], stats, stop_at)),
            asyncio.create_task(send_sensor(client, config, "illuminance", config["lux_interval_ms"], stats, stop_at)),
        ]
        if config["enable_camera"]:
            jobs.append(asyncio.create_task(send_camera(client, config, stats, stop_at)))
        await asyncio.gather(*jobs)
    LOGGER.info("Finished: %d accepted, %d errors", stats["sent"], stats["errors"])


if __name__ == "__main__":
    asyncio.run(main())
