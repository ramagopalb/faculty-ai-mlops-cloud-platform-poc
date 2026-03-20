# Example: Client A — Dual-Cloud MLOps Platform
# Deploys AKS (primary) + EKS (secondary) using Faculty AI's reusable IaC modules

terraform {
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 3.0"
    }
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }

  backend "azurerm" {
    resource_group_name  = "terraform-state-rg"
    storage_account_name = "facultyaitfstate"
    container_name       = "tfstate"
    key                  = "client-a/prod.terraform.tfstate"
  }
}

provider "azurerm" {
  features {}
}

provider "aws" {
  region = "eu-west-2"
}

locals {
  common_tags = {
    client      = "client-a"
    environment = "prod"
    managed_by  = "terraform"
    team        = "faculty-ai-platform"
  }
}

# Azure AKS — primary platform for ML inference and model serving
module "azure_aks" {
  source = "../../modules/azure-aks"

  client_name        = "clienta"
  env                = "prod"
  location           = "uksouth"
  kubernetes_version = "1.29"

  vnet_cidr       = "10.0.0.0/16"
  aks_subnet_cidr = "10.0.1.0/24"

  system_node_vm_size = "Standard_D4s_v3"
  ml_node_vm_size     = "Standard_NC6s_v3"  # GPU — model inference
  ml_max_nodes        = 8

  aad_admin_group_ids       = ["<client-a-platform-admins-group-id>"]
  api_server_authorized_ips = ["10.0.0.0/8", "203.0.113.0/24"]

  acr_geo_replications = ["northeurope"]  # HA for EU clients

  tags = local.common_tags
}

# AWS EKS — secondary platform for ML training (spot GPU instances)
module "aws_eks" {
  source = "../../modules/aws-eks"

  client_name = "clienta"
  env         = "prod"
  region      = "eu-west-2"

  vpc_cidr             = "10.1.0.0/16"
  private_subnet_cidrs = ["10.1.1.0/24", "10.1.2.0/24", "10.1.3.0/24"]
  public_subnet_cidrs  = ["10.1.101.0/24", "10.1.102.0/24", "10.1.103.0/24"]

  kubernetes_version        = "1.29"
  system_node_instance_type = "m5.xlarge"
  ml_node_instance_types    = ["p3.2xlarge", "p3.8xlarge", "g4dn.xlarge"]
  ml_max_nodes              = 10

  api_server_authorized_cidrs = ["10.0.0.0/8"]

  tags = local.common_tags
}

# Outputs for downstream GitOps / Kubeflow setup
output "aks_cluster_name" {
  value = module.azure_aks.cluster_name
}

output "eks_cluster_name" {
  value = module.aws_eks.cluster_name
}

output "acr_login_server" {
  value = module.azure_aks.acr_login_server
}

output "ecr_repository_url" {
  value = module.aws_eks.ecr_repository_url
}
