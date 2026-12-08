from __future__ import annotations

import json
import os
import uuid
from typing import Any

import boto3

from functions.common.config import aws_region
from functions.common.http import authenticated, response
from functions.common.validators import validate_telemetry

_sqs: Any | None = None


def _client() -> Any:
    global _sqs
    if _sqs is None:
        _sqs = boto3.client("sqs", region_name=aws_region())
    return _sqs


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    if not authenticated(event.get("headers"), os.getenv("API_KEY", "")):
        return response(401, {"error": "Unauthorized"})
    try:
        body = event.get("body") or "{}"
        payload = json.loads(body) if isinstance(body, str) else body
    except (json.JSONDecodeError, TypeError):
        return response(400, {"error": "Request body must contain valid JSON"})
    errors = validate_telemetry(payload)
    if errors:
        return response(400, {"error": "Validation failed", "details": errors})
    message_id = str(uuid.uuid4())
    message = {**payload, "message_id": message_id}
    _client().send_message(QueueUrl=os.environ["SQS_QUEUE_URL"], MessageBody=json.dumps(message))
    return response(202, {"message_id": message_id, "status": "queued"})
