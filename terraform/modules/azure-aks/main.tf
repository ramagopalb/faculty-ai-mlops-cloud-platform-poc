# Reusable Azure AKS Module for Faculty AI Client Platforms
# Provides a production-ready AKS cluster with RBAC, monitoring, and security hardening

terraform {
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 3.0"
    }
  }
}

resource "azurerm_resource_group" "main" {
  name     = "${var.client_name}-${var.env}-rg"
  location = var.location
  tags     = var.tags
}

resource "azurerm_virtual_network" "main" {
  name                = "${var.client_name}-${var.env}-vnet"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  address_space       = [var.vnet_cidr]
  tags                = var.tags
}

resource "azurerm_subnet" "aks_nodes" {
  name                 = "aks-nodes"
  resource_group_name  = azurerm_resource_group.main.name
  virtual_network_name = azurerm_virtual_network.main.name
  address_prefixes     = [var.aks_subnet_cidr]
}

resource "azurerm_kubernetes_cluster" "main" {
  name                = "${var.client_name}-${var.env}-aks"
  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name
  dns_prefix          = "${var.client_name}-${var.env}"
  kubernetes_version  = var.kubernetes_version

  # System node pool
  default_node_pool {
    name                = "system"
    vm_size             = var.system_node_vm_size
    os_disk_size_gb     = 128
    vnet_subnet_id      = azurerm_subnet.aks_nodes.id
    enable_auto_scaling = true
    min_count           = 1
    max_count           = 3
    node_labels = {
      "nodepool-type" = "system"
      "environment"   = var.env
    }
  }

  identity {
    type = "SystemAssigned"
  }

  # RBAC + Azure AD integration
  role_based_access_control_enabled = true
  azure_active_directory_role_based_access_control {
    managed                = true
    admin_group_object_ids = var.aad_admin_group_ids
    azure_rbac_enabled     = true
  }

  network_profile {
    network_plugin    = "azure"
    network_policy    = "calico"
    load_balancer_sku = "standard"
    outbound_type     = "loadBalancer"
  }

  # Azure Monitor integration
  oms_agent {
    log_analytics_workspace_id = azurerm_log_analytics_workspace.main.id
  }

  # Security hardening
  api_server_access_profile {
    authorized_ip_ranges = var.api_server_authorized_ips
  }

  maintenance_window {
    allowed {
      day   = "Sunday"
      hours = [2, 4]
    }
  }

  tags = var.tags
}

# ML workload node pool (GPU-enabled or large memory for data science)
resource "azurerm_kubernetes_cluster_node_pool" "ml_workers" {
  name                  = "mlworkers"
  kubernetes_cluster_id = azurerm_kubernetes_cluster.main.id
  vm_size               = var.ml_node_vm_size
  os_disk_size_gb       = 256
  vnet_subnet_id        = azurerm_subnet.aks_nodes.id
  enable_auto_scaling   = true
  min_count             = 0
  max_count             = var.ml_max_nodes
  mode                  = "User"

  node_labels = {
    "nodepool-type"    = "ml-workers"
    "workload"         = "ml-training"
    "environment"      = var.env
  }

  node_taints = ["workload=ml-training:NoSchedule"]

  tags = var.tags
}

resource "azurerm_container_registry" "main" {
  name                = "${replace(var.client_name, "-", "")}${var.env}acr"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  sku                 = "Premium"
  admin_enabled       = false  # Use managed identity

  # Geo-replication for HA (Premium only)
  dynamic "georeplications" {
    for_each = var.acr_geo_replications
    content {
      location = georeplications.value
    }
  }

  network_rule_policy_bypass_options = "AzureServices"
  tags                               = var.tags
}

# Grant AKS pull access to ACR
resource "azurerm_role_assignment" "aks_acr_pull" {
  principal_id                     = azurerm_kubernetes_cluster.main.kubelet_identity[0].object_id
  role_definition_name             = "AcrPull"
  scope                            = azurerm_container_registry.main.id
  skip_service_principal_aad_check = true
}

resource "azurerm_log_analytics_workspace" "main" {
  name                = "${var.client_name}-${var.env}-logs"
  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name
  sku                 = "PerGB2018"
  retention_in_days   = 30
  tags                = var.tags
}
