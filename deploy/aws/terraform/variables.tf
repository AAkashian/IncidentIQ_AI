variable "aws_region" {
  type        = string
  description = "AWS region for the demo host."
  default     = "ap-south-1"
}

variable "name" {
  type        = string
  description = "Short resource name prefix."
  default     = "incidentiq-demo"
}

variable "vpc_id" {
  type        = string
  description = "VPC ID with an internet gateway and public route."
}

variable "subnet_id" {
  type        = string
  description = "Public subnet ID for the EC2 instance."
}

variable "instance_type" {
  type        = string
  description = "Choose a size with enough RAM for the API, PostgreSQL, Qdrant, and Redis containers."
  default     = "t3.large"
}

variable "repository" {
  type        = string
  description = "Public Git repository URL cloned to the host."
}
