from __future__ import annotations

import os
import uuid
from typing import Any

from fastapi import FastAPI, Header, Request
from fastapi.responses import JSONResponse

from functions.common.validators import validate_telemetry

app = FastAPI(title="Local IoT receiver")
api_key = os.getenv("API_KEY", "local-development-key")
accepted: list[dict[str, Any]] = []
uploads: dict[str, bytes] = {}


@app.post("/telemetry", status_code=202)
async def receive_telemetry(request: Request, x_api_key: str | None = Header(default=None)) -> JSONResponse:
    if x_api_key != api_key:
        return JSONResponse(status_code=401, content={"error": "Unauthorized"})
    try:
        payload = await request.json()
    except ValueError:
        return JSONResponse(status_code=400, content={"error": "Request body must contain valid JSON"})
    errors = validate_telemetry(payload)
    if errors:
        return JSONResponse(status_code=400, content={"error": "Validation failed", "details": errors})
    message_id = str(uuid.uuid4())
    accepted.append({**payload, "message_id": message_id})
    return JSONResponse(status_code=202, content={"message_id": message_id, "status": "queued"})


@app.post("/sensors/{sensor_id}/upload-url")
async def create_upload_url(sensor_id: str, x_api_key: str | None = Header(default=None)) -> JSONResponse:
    if x_api_key != api_key:
        return JSONResponse(status_code=401, content={"error": "Unauthorized"})
    object_key = f"cameras/{sensor_id}/{uuid.uuid4()}.jpg"
    upload_url = f"http://127.0.0.1:8000/local-s3/{object_key}"
    return JSONResponse(status_code=200, content={"upload_url": upload_url, "object_key": object_key, "expires_in": 300})


@app.put("/local-s3/{object_key:path}")
async def put_local_image(object_key: str, body: bytes) -> dict[str, bool]:
    uploads[object_key] = body
    return {"stored": True}
