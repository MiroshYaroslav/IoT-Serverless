# Приймання телеметрії

`POST /telemetry` приймає JSON через HTTP API payload format 2.0. Заголовок `x-api-key` перевіряється ingest Lambda. Після перевірки форми Lambda додає UUID `message_id`, надсилає подію в SQS і одразу відповідає `202 Accepted`; робота з базами відбувається асинхронно.

## Формат повідомлення

Обов'язкові поля: `sensor_id`, `sensor_type`, числове `value`, `unit`, `location` з числовими `lat`/`lon`, `measured_at` у ISO 8601 з часовим поясом. Типи сенсорів: `temperature`, `humidity`, `illuminance`, `camera`. Для `camera` також потрібен `image_key` із S3.

```json
{
  "sensor_id": "temp-001",
  "sensor_type": "temperature",
  "value": 22.4,
  "unit": "C",
  "location": {"lat": 50.45, "lon": 30.52},
  "measured_at": "2026-12-06T10:00:00Z"
}
```

```bash
curl -i -X POST "$API_BASE_URL/telemetry" \
  -H "x-api-key: $API_KEY" -H "Content-Type: application/json" \
  -d '{"sensor_id":"temp-001","sensor_type":"temperature","value":22.4,"unit":"C","location":{"lat":50.45,"lon":30.52},"measured_at":"2026-12-06T10:00:00Z"}'
```

Успіх має статус `202` і тіло на кшталт `{"message_id":"<UUID>","status":"queued"}`. Невірний JSON або поля повертають `400`, невірний ключ — `401`. UUID у відповіді створюється для кожного запиту.

Черга корисна, бо клієнт не чекає на RDS/DynamoDB, короткі піки не перевантажують базу, а тимчасові помилки можна повторити незалежно від HTTP-запиту.

## Зафіксований прогін

У попередньому розгортанні в `eu-central-1` емулятор працював 6 хвилин: `Finished: 7786 accepted, 0 errors`. Це історичний результат; endpoint видалений разом з AWS-ресурсами. Поточну адресу після розгортання повертає Terraform output `api_base_url`.
