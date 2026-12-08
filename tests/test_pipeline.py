from __future__ import annotations

import json
import pytest

from functions.history import handler as history
from functions.ingest import handler as ingest
from functions.processor import handler as processor

VALID = {
    "sensor_id": "temp-1",
    "sensor_type": "temperature",
    "value": 22.5,
    "unit": "C",
    "location": {"lat": 50.45, "lon": 30.52},
    "measured_at": "2026-01-01T12:00:00Z",
}


@pytest.fixture(autouse=True)
def api_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("API_KEY", "test-key")


def test_ingest_validation_and_queue(monkeypatch: pytest.MonkeyPatch) -> None:
    class SQS:
        def send_message(self, **kwargs: str) -> None:
            self.body = kwargs["MessageBody"]

    sqs = SQS()
    monkeypatch.setattr(ingest, "_sqs", sqs)
    monkeypatch.setenv("SQS_QUEUE_URL", "queue-url")
    event = {"headers": {"x-api-key": "test-key"}, "body": json.dumps(VALID)}
    response = ingest.handler(event, None)
    assert response["statusCode"] == 202
    assert json.loads(sqs.body)["message_id"] == json.loads(response["body"])["message_id"]
    assert ingest.handler({"headers": {"x-api-key": "test-key"}, "body": "{}"}, None)["statusCode"] == 400
    assert ingest.handler({"headers": {"x-api-key": "bad"}, "body": "{}"}, None)["statusCode"] == 401


@pytest.mark.parametrize("sensor_type", [[], {}])
def test_ingest_rejects_unhashable_sensor_type(sensor_type: object) -> None:
    payload = {**VALID, "sensor_type": sensor_type}
    result = ingest.handler({"headers": {"x-api-key": "test-key"}, "body": json.dumps(payload)}, None)
    assert result["statusCode"] == 400


def test_ingest_rejects_invalid_unit_and_non_utc_time() -> None:
    for payload in (
        {**VALID, "unit": "F"},
        {**VALID, "measured_at": "2026-01-01T12:00:00+02:00"},
    ):
        result = ingest.handler({"headers": {"x-api-key": "test-key"}, "body": json.dumps(payload)}, None)
        assert result["statusCode"] == 400


@pytest.mark.parametrize(
    ("sensor_type", "value", "expected"),
    [
        ("temperature", 40, True),
        ("humidity", 90, True),
        ("illuminance", 12000, True),
        ("camera", 900001, True),
    ],
)
def test_processor_types_and_anomalies(sensor_type: str, value: float, expected: bool) -> None:
    payload = {**VALID, "sensor_type": sensor_type, "value": value, "image_key": "cameras/id/image.jpg"}
    assert processor.process_measurement(payload)["is_anomaly"] is expected


def test_processor_conversions_and_validation() -> None:
    assert processor.process_measurement(VALID)["value_secondary"] == 72.5
    assert processor.process_measurement({**VALID, "sensor_type": "humidity", "value": 40})["details"]["deviation_from_50"] == -10
    assert processor.process_measurement({**VALID, "sensor_type": "illuminance", "value": 50})["details"]["light_level"] == "low"
    with pytest.raises(ValueError):
        processor.process_measurement({**VALID, "value": 101})
    with pytest.raises(ValueError):
        processor.process_measurement({**VALID, "sensor_type": "camera", "value": 0, "image_key": "x"})


def test_processor_batch_failures() -> None:
    class DBFailure(Exception):
        pass

    original = processor.insert_measurement
    processor.insert_measurement = lambda payload, processed: (_ for _ in ()).throw(DBFailure())
    try:
        result = processor.handler({"Records": [{"messageId": "bad-id", "body": json.dumps({**VALID, "value": 101})}]}, None)
        assert result == {"batchItemFailures": [{"itemIdentifier": "bad-id"}]}
    finally:
        processor.insert_measurement = original


def test_idempotent_insert_result(monkeypatch: pytest.MonkeyPatch) -> None:
    class Cursor:
        description = []
        query = ""

        def execute(self, query: str, parameters: tuple[object, ...]) -> None:
            self.query = query

        def close(self) -> None:
            return None

        def fetchone(self) -> None:
            return None

    class Connection:
        def __init__(self) -> None:
            self.cursor_instance = Cursor()

        def cursor(self) -> Cursor:
            return self.cursor_instance

        def commit(self) -> None:
            return None

    connection = Connection()
    monkeypatch.setattr("functions.common.db.get_connection", lambda: connection)
    from functions.common.db import insert_measurement

    assert insert_measurement({**VALID, "message_id": "9e818e8e-1435-4c36-9fd3-e36ac7288a44"}, {"is_anomaly": False}) is False
    assert "ON CONFLICT (message_id) DO NOTHING" in connection.cursor_instance.query


def test_history_filter_sort_and_camera_url(monkeypatch: pytest.MonkeyPatch) -> None:
    records = [
        {"sensor_id": "temp-1", "measured_at": "2026-01-02T00:00:00Z", "sensor_type": "camera", "image_key": "x.jpg"},
        {"sensor_id": "temp-1", "measured_at": "2026-01-01T00:00:00Z", "sensor_type": "temperature"},
        {"sensor_id": "other", "measured_at": "2026-01-03T00:00:00Z", "sensor_type": "temperature"},
    ]
    selected = history.query_history("temp-1", records, "2026-01-01T00:00:00Z", None, 10)
    assert [row["measured_at"] for row in selected] == ["2026-01-02T00:00:00Z", "2026-01-01T00:00:00Z"]

    class S3:
        def generate_presigned_url(self, operation: str, Params: dict[str, str], ExpiresIn: int) -> str:
            assert operation == "get_object" and ExpiresIn == 900
            return f"https://example/{Params['Key']}"

    monkeypatch.setattr(history, "_rds_history", lambda *args: records[:1])
    monkeypatch.setattr(history, "_clients", lambda: (S3(), object()))
    monkeypatch.setenv("S3_BUCKET", "private-bucket")
    response = history.handler({"pathParameters": {"sensor_id": "temp-1"}}, None)
    body = json.loads(response["body"])
    assert body[0]["image_url"] == "https://example/x.jpg"


def test_history_normalizes_offsets_and_rejects_reversed_range() -> None:
    rows = [
        {"sensor_id": "temp-1", "measured_at": "2026-01-02T00:00:00Z"},
        {"sensor_id": "temp-1", "measured_at": "2026-01-01T20:00:00-04:00"},
    ]
    selected = history.query_history("temp-1", rows, "2026-01-01T19:00:00-05:00", None, 10)
    assert [row["measured_at"] for row in selected] == ["2026-01-02T00:00:00Z", "2026-01-01T20:00:00-04:00"]
    result = history.handler({"pathParameters": {"sensor_id": "temp-1"}, "queryStringParameters": {
        "from": "2026-01-02T00:00:00Z", "to": "2026-01-01T00:00:00Z"
    }}, None)
    assert result["statusCode"] == 400
