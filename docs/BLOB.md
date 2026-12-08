# Фото камер у приватному S3

```mermaid
sequenceDiagram
    participant C as Камера / клієнт
    participant U as API Gateway + upload_url Lambda
    participant S as Приватний S3
    participant I as ingest Lambda + SQS
    participant P as processor Lambda
    participant H as history Lambda
    C->>U: POST /sensors/{id}/upload-url (x-api-key)
    U-->>C: presigned PUT URL + object_key (300 s)
    C->>S: PUT JPEG напряму (image/jpeg)
    S-->>C: 200 OK
    C->>I: POST /telemetry з image_key і розміром
    I->>P: повідомлення через SQS
    P->>P: зберігає метадані й image_key
    C->>H: GET /sensors/{id}/history
    H->>S: підписує GetObject на 900 s
    H-->>C: історія + тимчасовий image_url
    C->>S: GET за presigned URL
    S-->>C: JPEG
```

Клієнт отримує URL:

```bash
curl -sS -X POST -H "x-api-key: $API_KEY" \
  "$API_BASE_URL/sensors/camera-001/upload-url"
```

Відповідь має `upload_url`, `object_key` та `expires_in: 300`. Завантаження виконується прямим PUT із потрібним типом контенту:

```bash
curl -i -X PUT "$UPLOAD_URL" -H "Content-Type: image/jpeg" --data-binary @photo.jpg
```

Після успішного PUT telemetry JSON передає `image_key`, розмір у байтах і час вимірювання. History повертає `image_key` та підписаний GET URL, чинний 15 хвилин. Presigned URL — bearer-доступ: кожен, хто його отримав, може виконати підписану дію до закінчення строку. Тому реальні URL і їхні `X-Amz-Security-Token`/`X-Amz-Signature` не публікуються.

Бінарні дані не проходять через SQS чи PostgreSQL: це збільшило б повідомлення, витрати, затримки й навантаження на базу. У них передаються лише ключ і метадані. S3 блокує публічний доступ; лабораторний CORS дозволяв PUT для будь-якого origin і в production має бути обмежений доменом клієнта.

У тесті `/sensors/camera-001/history` повертав `image_key` та тимчасовий `image_url`. Відповідь і URL були доступні лише під час розгортання; бакет із об'єктами очищено, AWS-ресурси знищено.

Санітизований фрагмент відповіді (UUID ключа та всі підписані параметри прибрані):

```json
[
  {
    "sensor_id": "camera-001",
    "sensor_type": "camera",
    "image_key": "cameras/camera-001/<uuid>.jpg",
    "image_url": "<presigned URL redacted>"
  }
]
```
