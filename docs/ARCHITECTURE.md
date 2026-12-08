# Архітектура системи

```text
Датчик ─HTTPS JSON→ API Gateway → ingest Lambda → SQS standard → processor Lambda
                                                           ├→ PostgreSQL: перевірена й збагачена історія
                                                           ├→ DynamoDB: первинна подія
                                                           └→ після 3 невдалих доставок: DLQ
Камера → upload_url Lambda → presigned PUT → приватний S3
Клієнт → GET history → history Lambda → PostgreSQL або DynamoDB + presigned GET
```

| Компонент | Призначення |
|---|---|
| API Gateway HTTP API | Маршрути `POST /telemetry`, `GET /sensors/{sensor_id}/history` і `POST /sensors/{sensor_id}/upload-url`, throttling |
| `ingest` Lambda | Перевіряє `x-api-key` та схему JSON, надає UUID і ставить подію в чергу |
| SQS і DLQ | Буферизують потік, ізолюють повторювані помилки після трьох спроб |
| `processor` Lambda | Перевіряє фізичні діапазони, обчислює похідні поля, зберігає дані у двох сховищах |
| PostgreSQL | Нормалізована історія для SQL-запитів та аномалій |
| DynamoDB | Сирий payload із ключами `sensor_id` та `measured_at` для швидкого запису й повторного аналізу |
| `history` Lambda | Вибирає джерело, фільтрує історію та підписує URL для камерних об'єктів |
| `upload_url` Lambda та S3 | Видають URL для прямого завантаження у приватний бакет |

Черга відокремлює швидкий HTTP прийом від повільнішого запису в сховища, дозволяє повтори та поглинає короткі піки. API key — спрощений навчальний захист, не повна ідентифікація користувачів. Lambda не розміщені у VPC; лабораторний PostgreSQL доступний публічно. У production потрібні приватна мережа, обмежені security group правила та контроль секретів.

## Результат розгортання

Terraform створив 38 ресурсів у `eu-central-1`. Це історичний результат: середовище після тестів знищено.

```text
api_base_url        = (створюється Terraform)
dynamodb_table_name = "iot-raw-telemetry"
rds_endpoint        = (створюється Terraform)
s3_bucket_name      = (унікальне ім'я створюється Terraform)
sqs_dlq_url         = (створюється Terraform)
sqs_queue_url       = (створюється Terraform)
```

Емулятор за 6 хвилин прийняв 7786 подій без помилок. Секретний API key і підписані URL не зберігаються в документації.
