variable "client_name" {
  description = "Client identifier used for resource naming"
  type        = string
}

variable "env" {
  description = "Environment (dev, staging, prod)"
  type        = string
}

variable "location" {
  description = "Azure region"
  type        = string
  default     = "uksouth"
}

variable "vnet_cidr" {
  description = "VNET address space"
  type        = string
  default     = "10.0.0.0/16"
}

variable "aks_subnet_cidr" {
  description = "AKS nodes subnet CIDR"
  type        = string
  default     = "10.0.1.0/24"
}

variable "kubernetes_version" {
  description = "Kubernetes version for AKS"
  type        = string
  default     = "1.29"
}

variable "system_node_vm_size" {
  description = "VM size for system node pool"
  type        = string
  default     = "Standard_D4s_v3"
}

variable "ml_node_vm_size" {
  description = "VM size for ML worker node pool (GPU or large memory)"
  type        = string
  default     = "Standard_NC6s_v3"
}

variable "ml_max_nodes" {
  description = "Maximum nodes in ML worker pool"
  type        = number
  default     = 5
}

variable "aad_admin_group_ids" {
  description = "Azure AD group object IDs with cluster admin access"
  type        = list(string)
  default     = []
}

variable "api_server_authorized_ips" {
  description = "CIDR ranges allowed to access the Kubernetes API server"
  type        = list(string)
  default     = []
}

variable "acr_geo_replications" {
  description = "Additional Azure regions for ACR geo-replication"
  type        = list(string)
  default     = []
}

variable "tags" {
  description = "Resource tags"
  type        = map(string)
  default     = {}
}
