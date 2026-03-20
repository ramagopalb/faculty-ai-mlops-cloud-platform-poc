variable "client_name" {
  description = "Client identifier used for resource naming"
  type        = string
}

variable "env" {
  description = "Environment (dev, staging, prod)"
  type        = string
}

variable "region" {
  description = "AWS region"
  type        = string
  default     = "eu-west-2"
}

variable "vpc_cidr" {
  description = "VPC CIDR block"
  type        = string
  default     = "10.1.0.0/16"
}

variable "private_subnet_cidrs" {
  description = "CIDR blocks for private subnets (one per AZ)"
  type        = list(string)
  default     = ["10.1.1.0/24", "10.1.2.0/24"]
}

variable "public_subnet_cidrs" {
  description = "CIDR blocks for public subnets (NAT gateways)"
  type        = list(string)
  default     = ["10.1.101.0/24", "10.1.102.0/24"]
}

variable "kubernetes_version" {
  description = "EKS Kubernetes version"
  type        = string
  default     = "1.29"
}

variable "system_node_instance_type" {
  description = "EC2 instance type for system node group"
  type        = string
  default     = "m5.xlarge"
}

variable "ml_node_instance_types" {
  description = "EC2 instance types for ML workload node group (spot — list for diversity)"
  type        = list(string)
  default     = ["p3.2xlarge", "p3.8xlarge", "g4dn.xlarge"]
}

variable "ml_max_nodes" {
  description = "Maximum nodes in ML worker spot group"
  type        = number
  default     = 5
}

variable "api_server_authorized_cidrs" {
  description = "CIDR blocks allowed to access the EKS public API endpoint"
  type        = list(string)
  default     = []
}

variable "tags" {
  description = "Resource tags"
  type        = map(string)
  default     = {}
}
