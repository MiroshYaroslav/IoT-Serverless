variable "aws_region" {
  type    = string
  default = "eu-central-1"
}

variable "project_name" {
  type    = string
  default = "iot-serverless-lab"
}

variable "api_key" {
  type      = string
  sensitive = true
}

variable "db_name" {
  type    = string
  default = "iotdata"
}

variable "db_user" {
  type    = string
  default = "iotadmin"
}

variable "db_password" {
  type      = string
  sensitive = true
}

variable "api_rate_limit" {
  type    = number
  default = 200
}

variable "api_burst_limit" {
  type    = number
  default = 300
}
