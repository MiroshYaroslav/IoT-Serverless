# PostgreSQL та історія вимірювань

Таблиця створюється при першому підключенні processor Lambda:

```sql
CREATE TABLE sensor_measurements (
  message_id UUID PRIMARY KEY,
  sensor_id TEXT NOT NULL,
  sensor_type TEXT NOT NULL,
  value DOUBLE PRECISION NOT NULL,
  unit TEXT NOT NULL,
  value_secondary DOUBLE PRECISION,
  secondary_unit TEXT,
  location JSONB NOT NULL,
  measured_at TIMESTAMPTZ NOT NULL,
  is_anomaly BOOLEAN NOT NULL DEFAULT FALSE,
  details JSONB NOT NULL DEFAULT '{}'::jsonb,
  image_key TEXT,
  raw_payload JSONB NOT NULL
);
CREATE INDEX idx_sensor_measured_at
  ON sensor_measurements (sensor_id, measured_at DESC);
```

Одна таблиця з `sensor_type` об'єднує часовий ряд та спрощує запит історії кількох типів, зберігаючи спільні поля й специфічні атрибути в `details`/`raw_payload`. Окремі таблиці ускладнили б запити й міграції без користі для цього невеликого набору даних. Індекс `(sensor_id, measured_at DESC)` прискорює вибірку нових значень конкретного сенсора.

```bash
curl -sS -H "x-api-key: $API_KEY" \
  "$API_BASE_URL/sensors/temp-001/history?from=2026-12-01T00:00:00Z&limit=2"
```

Відповідь є JSON-масивом нових записів першими. Для звичайного прикладу `value: 22.4` °C має `value_secondary: 72.32`, `secondary_unit: "F"`. Тестове значення `-2.72` °C поверталося з `is_anomaly: true` (конвертація `27.1` °F). Фактичні записи містять UUID і час вимірювання; їхні повні значення не були збережені в локальному журналі.

Санітизований фрагмент фактичної відповіді для `temp-001` (показані лише поля, важливі для перетворення):

```json
[
  {
    "sensor_id": "temp-001",
    "sensor_type": "temperature",
    "value": -2.72,
    "unit": "C",
    "value_secondary": 27.1,
    "secondary_unit": "F",
    "is_anomaly": true
  }
]
```

History Lambda створює TLS-підключення через `pg8000`, бере параметри з environment, використовує параметризовані запити та повторно використовує живе з'єднання в теплому Lambda runtime. Cursor закривається після кожної операції, помилки викликають rollback, зламане з'єднання закривається. Повторне використання зменшує handshake overhead, але багато одночасних Lambda все одно можуть вичерпати ліміт з'єднань RDS. Для production слід застосувати RDS Proxy або пулер, ліміти concurrency та приватну мережу.

Попередній тестовий RDS уже знищений. Поточний endpoint після розгортання повертає команда `terraform -chdir=terraform output -raw rds_endpoint`.
