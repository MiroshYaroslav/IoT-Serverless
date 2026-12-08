resource "aws_sqs_queue" "dlq" {
  name                      = "iot-telemetry-dlq"
  message_retention_seconds = 1209600
}

resource "aws_sqs_queue" "telemetry" {
  name                       = "iot-telemetry-queue"
  visibility_timeout_seconds = 360
  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.dlq.arn
    maxReceiveCount     = 3
  })
}
