# Dead-letter queue

Основна SQS черга має `visibility_timeout_seconds = 360` (шість таймаутів processor Lambda по 60 секунд) і redrive policy з `maxReceiveCount = 3`. Event source mapping передає `ReportBatchItemFailures`: processor повертає ідентифікатори невдалих записів, а успішні записи SQS підтверджує. Після трьох невдалих отримань SQS переміщує подію в `iot-telemetry-dlq`.

```text
SQS → processor → успіх: повідомлення видаляється
                → помилка: повторна доставка до 3 разів → DLQ
```

Перевірка стану й отримання прикладу:

```bash
DLQ_URL="$(terraform -chdir=terraform output -raw sqs_dlq_url)"
aws sqs get-queue-attributes --queue-url "$DLQ_URL" \
  --attribute-names ApproximateNumberOfMessages
aws sqs receive-message --queue-url "$DLQ_URL" --max-number-of-messages 10 \
  --attribute-names ApproximateReceiveCount --message-attribute-names All
```

У перевіреному розгортанні було `ApproximateNumberOfMessages: "192"`. Приклад відхиленої події: `sensor_id: "lux-001"`, `value: 115823.93`, `unit: "lux"`, `ApproximateReceiveCount: "4"` (лічильник включає видиму четверту спробу/отримання після порогових доставок). CloudWatch group `/aws/lambda/iot-serverless-lab-processor` містив запис `ValueError` про вихід за межі діапазону illuminance.

## Розбір і redrive

1. Перевірити атрибут `ApproximateReceiveCount`, тіло та stack trace у CloudWatch; визначити, чи проблема в даних, коді або сервісі.
2. Некоректне вимірювання експортувати для аудиту й не повертати в основну чергу. Після погодження видалити його з DLQ.
3. Для тимчасової/виправленої помилки спочатку розгорнути виправлення, потім використати SQS redrive task (`aws sqs start-message-move-task`) до вихідної черги; контролювати повторні помилки та глибину DLQ.
4. Не запускати безконтрольний redrive всіх повідомлень: оцінити обсяг і пропускну здатність баз.

Ці лічильники — історичний звіт; AWS-черги видалено після завершення лабораторії.
