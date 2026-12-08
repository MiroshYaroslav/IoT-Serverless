# Лабораторна робота №3: serverless-обробка IoT-телеметрії

Проєкт приймає JSON-телеметрію через HTTP API, ставить її в SQS і асинхронно записує оброблені вимірювання в PostgreSQL та оригінальні події в DynamoDB. Фото камера завантажує напряму до приватного S3 через короткоживучий presigned URL.

```text
Датчики ─POST /telemetry→ API Gateway → ingest Lambda → SQS → processor Lambda → PostgreSQL
                                                                    ├──────────────→ DynamoDB
                                                                    └─ після 3 помилок → DLQ
Камера ─POST upload-url→ Lambda ─presigned PUT→ приватний S3
Клієнт ─GET history→ history Lambda → PostgreSQL / DynamoDB + presigned GET для фото
```

## Локальна розробка

Потрібні Python 3.12, `uv` та Terraform CLI.

```bash
uv python install 3.12
uv sync
uv run uvicorn emulator.local_receiver:app --host 0.0.0.0 --port 8000
```

В іншому терміналі:

```bash
DURATION_SECONDS=300 uv run python emulator/emulator.py
```

Налаштування за замовчуванням — у `emulator/config.json`; змінні `API_BASE_URL`, `API_KEY`, `DURATION_SECONDS`, `TEMP_INTERVAL_MS`, `HUM_INTERVAL_MS`, `LUX_INTERVAL_MS`, `ENABLE_CAMERA` та `CAMERA_INTERVAL_SECONDS` мають перевагу. Інтервали трьох звичайних датчиків обмежуються 20–100 мс, інтервал камери — 10–30 секунд. `emulator/Dockerfile` збирається з кореня репозиторію: `docker build -f emulator/Dockerfile -t iot-emulator .`.

Для запуску контейнера проти розгорнутого API:

```bash
docker run --rm -e API_BASE_URL="$API_BASE_URL" -e API_KEY="$API_KEY" \
  -e DURATION_SECONDS=300 iot-emulator
```

## Розгортання AWS

```bash
uv run python scripts/build_lambdas.py
cp terraform/terraform.tfvars.example terraform/terraform.tfvars
```

Вкажіть випадкові секрети `api_key` і `db_password` у `terraform/terraform.tfvars`, потім:

```bash
terraform -chdir=terraform init
terraform -chdir=terraform fmt -recursive
terraform -chdir=terraform validate
terraform -chdir=terraform plan
terraform -chdir=terraform apply
```

Інфраструктура лабораторії використовує default VPC, публічний RDS та відкритий для клієнтів TCP/5432. Це спрощення навчального стенда. Обмежте CIDR і видаліть ресурси після перевірки.

## Перевірка API

```bash
export API_BASE_URL="$(terraform -chdir=terraform output -raw api_base_url)"
export API_KEY="значення api_key із terraform.tfvars"
API_BASE_URL="$API_BASE_URL" API_KEY="$API_KEY" DURATION_SECONDS=360 \
  uv run python emulator/emulator.py
```

Приклад історії:

```bash
curl -sS -H "x-api-key: $API_KEY" \
  "$API_BASE_URL/sensors/temp-001/history?limit=5"
```

Повний опис компонентів, API та перевірки: [архітектура](docs/ARCHITECTURE.md), [приймання](docs/INGEST.md), [обробка](docs/PROCESSING.md), [сховище](docs/DATA.md), [DLQ](docs/DLQ.md), [DynamoDB](docs/NOSQL.md), [зображення](docs/BLOB.md).

## Зафіксовані результати розгортання і тестового прогону

Terraform успішно створив **38 ресурсів у `eu-central-1`**. Після перевірок середовище очищене, тому API наразі недоступне. Після нового розгортання адресу можна отримати командою `terraform -chdir=terraform output -raw api_base_url`.

```text
api_base_url        = (створюється Terraform)
dynamodb_table_name = "iot-raw-telemetry"
rds_endpoint        = (створюється Terraform)
s3_bucket_name      = (унікальне ім'я створюється Terraform)
sqs_dlq_url         = (створюється Terraform)
sqs_queue_url       = (створюється Terraform)
```

Емулятор працював 6 хвилин: `Finished: 7786 accepted, 0 errors`. RDS history містила конвертацію температури (`22.4 °C` → `72.32 °F`); тестове аномальне вимірювання `-2.72 °C` поверталося з `value_secondary: 27.1`, `secondary_unit: "F"` і `is_anomaly: true`. DynamoDB endpoint повертав сирий payload, а історія камери містила `image_key` та тимчасовий `image_url` (підписані параметри URL у документації не публікуються).

Перевірка DLQ показала `ApproximateNumberOfMessages: "192"`; серед повідомлень було відхилене значення `lux-001`, `115823.93 lux`, з `ApproximateReceiveCount: "4"`. CloudWatch `/aws/lambda/iot-serverless-lab-processor` зафіксував `ValueError` для значень поза допустимими межами. Секретний `api_key`, `X-Amz-Security-Token` і `X-Amz-Signature` не включені.

## Видалення AWS-ресурсів

Після локального збереження потрібних результатів видаліть об'єкти та інфраструктуру:

```bash
aws s3 rm "s3://$(terraform -chdir=terraform output -raw s3_bucket_name)" --recursive
terraform -chdir=terraform destroy
```

Для попереднього стенда ці команди вже виконані: об'єкти S3 видалено, Terraform знищив ресурси.
