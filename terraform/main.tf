data "aws_vpc" "default" {
  default = true
}

data "aws_subnets" "default" {
  filter {
    name   = "vpc-id"
    values = [data.aws_vpc.default.id]
  }
}

resource "random_id" "suffix" {
  byte_length = 4
}

locals {
  name         = var.project_name
  bucket_name  = "${var.project_name}-camera-${random_id.suffix.hex}"
  lambda_names = ["ingest", "processor", "history", "upload_url"]
  db_env = {
    DB_HOST     = aws_db_instance.telemetry.address
    DB_PORT     = "5432"
    DB_NAME     = var.db_name
    DB_USER     = var.db_user
    DB_PASSWORD = var.db_password
  }
}
