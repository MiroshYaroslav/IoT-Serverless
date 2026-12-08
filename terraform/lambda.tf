resource "aws_iam_role" "lambda" {
  for_each = toset(local.lambda_names)
  name     = "${local.name}-${each.key}-role"
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Principal = { Service = "lambda.amazonaws.com" }, Action = "sts:AssumeRole" }]
  })
}

resource "aws_iam_role_policy" "lambda" {
  for_each = toset(local.lambda_names)
  name     = "${local.name}-${each.key}-policy"
  role     = aws_iam_role.lambda[each.key].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = concat(
      [{ Effect = "Allow", Action = ["logs:CreateLogStream", "logs:PutLogEvents"], Resource = "arn:aws:logs:${var.aws_region}:*:log-group:/aws/lambda/${local.name}-${each.key}:*" }],
      each.key == "ingest" ? [{ Effect = "Allow", Action = ["sqs:SendMessage"], Resource = aws_sqs_queue.telemetry.arn }] : [],
      each.key == "processor" ? [
        { Effect = "Allow", Action = ["sqs:ReceiveMessage", "sqs:DeleteMessage", "sqs:GetQueueAttributes", "sqs:ChangeMessageVisibility"], Resource = aws_sqs_queue.telemetry.arn },
        { Effect = "Allow", Action = ["dynamodb:PutItem"], Resource = aws_dynamodb_table.raw.arn }
      ] : [],
      each.key == "history" ? [
        { Effect = "Allow", Action = ["dynamodb:Query"], Resource = aws_dynamodb_table.raw.arn },
        { Effect = "Allow", Action = ["s3:GetObject"], Resource = "${aws_s3_bucket.images.arn}/*" }
      ] : [],
      each.key == "upload_url" ? [{ Effect = "Allow", Action = ["s3:PutObject"], Resource = "${aws_s3_bucket.images.arn}/*" }] : []
    )
  })
}

resource "aws_cloudwatch_log_group" "lambda" {
  for_each          = toset(local.lambda_names)
  name              = "/aws/lambda/${local.name}-${each.key}"
  retention_in_days = 14
}

resource "aws_lambda_function" "functions" {
  for_each         = toset(local.lambda_names)
  function_name    = "${local.name}-${each.key}"
  role             = aws_iam_role.lambda[each.key].arn
  runtime          = "python3.12"
  handler          = "functions.${each.key}.handler.handler"
  filename         = "${path.module}/../build/${each.key}.zip"
  source_code_hash = filebase64sha256("${path.module}/../build/${each.key}.zip")
  timeout          = each.key == "processor" ? 60 : 15
  memory_size      = 256
  environment {
    variables = merge(
      each.key == "ingest" ? { API_KEY = var.api_key, SQS_QUEUE_URL = aws_sqs_queue.telemetry.url } : {},
      each.key == "processor" ? merge(local.db_env, { DYNAMODB_TABLE = aws_dynamodb_table.raw.name }) : {},
      each.key == "history" ? merge(local.db_env, { DYNAMODB_TABLE = aws_dynamodb_table.raw.name, S3_BUCKET = aws_s3_bucket.images.bucket }) : {},
      each.key == "upload_url" ? { API_KEY = var.api_key, S3_BUCKET = aws_s3_bucket.images.bucket } : {}
    )
  }
  depends_on = [aws_cloudwatch_log_group.lambda]
}

resource "aws_lambda_event_source_mapping" "processor" {
  event_source_arn                   = aws_sqs_queue.telemetry.arn
  function_name                      = aws_lambda_function.functions["processor"].arn
  batch_size                         = 10
  function_response_types            = ["ReportBatchItemFailures"]
  maximum_batching_window_in_seconds = 0
}
