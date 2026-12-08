from __future__ import annotations

import os
import uuid
from typing import Any

import boto3
from functions.common.http import authenticated, response

_s3: Any | None = None


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    if not authenticated(event.get("headers"), os.getenv("API_KEY", "")):
        return response(401, {"error": "Unauthorized"})
    sensor_id = (event.get("pathParameters") or {}).get("sensor_id")
    if not sensor_id:
        return response(400, {"error": "sensor_id is required"})
    global _s3
    if _s3 is None:
        _s3 = boto3.client("s3")
    object_key = f"cameras/{sensor_id}/{uuid.uuid4()}.jpg"
    upload_url = _s3.generate_presigned_url(
        "put_object",
        Params={"Bucket": os.environ["S3_BUCKET"], "Key": object_key, "ContentType": "image/jpeg"},
        ExpiresIn=300,
    )
    return response(200, {"upload_url": upload_url, "object_key": object_key, "expires_in": 300})
