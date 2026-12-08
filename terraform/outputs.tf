output "api_base_url" {
  value = aws_apigatewayv2_api.http.api_endpoint
}

output "sqs_queue_url" {
  value = aws_sqs_queue.telemetry.url
}

output "sqs_dlq_url" {
  value = aws_sqs_queue.dlq.url
}

output "s3_bucket_name" {
  value = aws_s3_bucket.images.bucket
}

output "dynamodb_table_name" {
  value = aws_dynamodb_table.raw.name
}

output "rds_endpoint" {
  value = aws_db_instance.telemetry.endpoint
}
