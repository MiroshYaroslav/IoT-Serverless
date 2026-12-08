from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Any

import boto3

from functions.common.db import get_connection
from functions.common.http import response

_s3: Any | None = None
_dynamodb: Any | None = None


def _clients() -> tuple[Any, Any]:
    global _s3, _dynamodb
    if _s3 is None:
        _s3 = boto3.client("s3")
    if _dynamodb is None:
        _dynamodb = boto3.resource("dynamodb")
    return _s3, _dynamodb


def _date(value: Any, name: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"{name} must be ISO 8601")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            raise ValueError
        return parsed.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    except ValueError as error:
        raise ValueError(f"{name} must be ISO 8601") from error


def query_history(sensor_id: str, rows: list[dict[str, Any]], start: str | None, end: str | None, limit: int) -> list[dict[str, Any]]:
    start_date = _date(start, "from")
    end_date = _date(end, "to")
    selected = []
    for row in rows:
        measured = datetime.fromisoformat(str(row["measured_at"]).replace("Z", "+00:00")).astimezone(timezone.utc)
        if row.get("sensor_id") != sensor_id:
            continue
        if start_date and measured < datetime.fromisoformat(start_date):
            continue
        if end_date and measured > datetime.fromisoformat(end_date):
            continue
        selected.append(row)
    selected.sort(
        key=lambda row: datetime.fromisoformat(str(row["measured_at"]).replace("Z", "+00:00")).astimezone(timezone.utc),
        reverse=True,
    )
    return selected[:limit]


def _rds_history(sensor_id: str, start: str | None, end: str | None, limit: int) -> list[dict[str, Any]]:
    clauses = ["sensor_id = %s"]
    params: list[Any] = [sensor_id]
    if start:
        clauses.append("measured_at >= %s::timestamptz")
        params.append(_date(start, "from"))
    if end:
        clauses.append("measured_at <= %s::timestamptz")
        params.append(_date(end, "to"))
    params.append(limit)
    cursor = get_connection().cursor()
    try:
        cursor.execute(
            "SELECT message_id::text, sensor_id, sensor_type, value, unit, value_secondary, secondary_unit, location, measured_at, is_anomaly, details, image_key "
            f"FROM sensor_measurements WHERE {' AND '.join(clauses)} ORDER BY measured_at DESC LIMIT %s",
            tuple(params),
        )
        names = [column[0] for column in cursor.description]
        output = []
        for values in cursor.fetchall():
            row = dict(zip(names, values))
            for field in ("location", "details"):
                if isinstance(row[field], str):
                    row[field] = json.loads(row[field])
            row["measured_at"] = row["measured_at"].astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
            output.append(row)
        return output
    finally:
        cursor.close()


def _dynamo_history(sensor_id: str, start: str | None, end: str | None, limit: int) -> list[dict[str, Any]]:
    from boto3.dynamodb.conditions import Key

    _, dynamodb = _clients()
    condition = Key("sensor_id").eq(sensor_id)
    if start and end:
        condition = condition & Key("measured_at").between(start, end)
    elif start:
        condition = condition & Key("measured_at").gte(start)
    elif end:
        condition = condition & Key("measured_at").lte(end)
    result = dynamodb.Table(os.environ["DYNAMODB_TABLE"]).query(KeyConditionExpression=condition, ScanIndexForward=False, Limit=limit)
    return [item.get("payload", item) for item in result.get("Items", [])]


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    params = event.get("queryStringParameters") or {}
    try:
        limit = max(1, min(500, int(params.get("limit", "50"))))
        start = params.get("from")
        end = params.get("to")
        start_utc = _date(start, "from")
        end_utc = _date(end, "to")
        if start_utc and end_utc and start_utc > end_utc:
            raise ValueError("from must be earlier than or equal to to")
        source = params.get("source", "rds")
        sensor_id = (event.get("pathParameters") or {})["sensor_id"]
        if source == "rds":
            records = _rds_history(sensor_id, start_utc, end_utc, limit)
        elif source == "dynamodb":
            records = _dynamo_history(sensor_id, start_utc, end_utc, limit)
        else:
            raise ValueError("source must be rds or dynamodb")
        bucket = os.getenv("S3_BUCKET")
        if bucket:
            s3, _ = _clients()
            for record in records:
                if record.get("image_key"):
                    record["image_url"] = s3.generate_presigned_url("get_object", Params={"Bucket": bucket, "Key": record["image_key"]}, ExpiresIn=900)
        return response(200, records)
    except (ValueError, KeyError) as error:
        return response(400, {"error": str(error)})
