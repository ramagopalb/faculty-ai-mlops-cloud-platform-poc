# Faculty AI MLOps Cloud Platform — POC

A dual-cloud (Azure + AWS) MLOps platform POC demonstrating the infrastructure and tooling
Faculty AI cloud engineers deliver to data science clients. Features reusable Terraform IaC
modules, Kubeflow Pipelines, MLflow experiment tracking, and ArgoCD GitOps — the full stack
needed to operationalise ML workflows at scale.

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                      GitOps (ArgoCD)                            │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │  faculty-ai-platform AppProject                          │   │
│  │  ├── kubeflow-pipelines   ├── mlflow-tracking            │   │
│  │  ├── platform-monitoring  └── ml-model-serving (multi-   │   │
│  │  │                             client ApplicationSet)    │   │
│  └──────────────────────────────────────────────────────────┘   │
└───────────────────┬───────────────────────┬─────────────────────┘
                    │                       │
    ┌───────────────▼──────────┐   ┌────────▼────────────────┐
    │     Azure AKS            │   │     AWS EKS              │
    │  (Primary — Inference)   │   │  (Training — GPU Spot)   │
    │                          │   │                          │
    │  ├── System node pool    │   │  ├── System node group   │
    │  ├── ML worker pool      │   │  ├── ML spot node group  │
    │  │   (Standard_NC6s_v3) │   │  │   (p3/g4dn instances) │
    │  ├── ACR (Premium)       │   │  ├── ECR + KMS           │
    │  ├── AAD RBAC            │   │  ├── IRSA + OIDC         │
    │  ├── Calico network pol. │   │  ├── Secrets encryption  │
    │  └── Log Analytics (OMS) │   │  └── CloudWatch Logs     │
    └──────────────────────────┘   └─────────────────────────┘
```

## Repository Structure

```
.
├── terraform/
│   ├── modules/
│   │   ├── azure-aks/          # Reusable AKS module (AKS + ACR + Log Analytics)
│   │   └── aws-eks/            # Reusable EKS module (EKS + ECR + IRSA)
│   └── environments/
│       └── client-a/           # Example client deployment (dual-cloud)
├── mlops/
│   ├── kubeflow_setup.py       # Install + configure Kubeflow Pipelines on AKS/EKS
│   └── sample_pipeline.py      # Example KFP v2 training pipeline for data scientists
├── argocd/
│   └── application.yaml        # AppProject + Applications + multi-client ApplicationSet
└── .github/workflows/
    └── platform_ci.yml         # CI: tfsec + checkov + tf plan + pipeline compile + drift
```

## Key Features

### Reusable IaC Module Library
- **azure-aks module:** One call deploys VNet, AKS (system + ML GPU pool), ACR Premium
  (geo-replicated), AAD RBAC, Calico network policies, Log Analytics, and ACR pull RBAC
- **aws-eks module:** One call deploys VPC (multi-AZ), EKS with IRSA/OIDC, KMS secrets
  encryption, system + spot ML node groups, ECR with image scanning, and CloudWatch logging
- Designed for Faculty AI's consulting model — one module per cloud, instantiated per client

### Data Scientist Enablement
- Kubeflow Pipelines v2 pre-configured with data scientist RBAC (submit pipelines, view logs)
- MLflow tracking server deployed alongside — experiment tracking from day one
- Sample KFP v2 pipeline (`sample_pipeline.py`) showing ingest → preprocess → train → validate
  → register workflow with quality gates
- ML worker node pools tainted `workload=ml-training:NoSchedule` — training jobs pinned to GPU nodes, platform services unaffected

### GitOps with ArgoCD
- All platform components managed as ArgoCD Applications — single source of truth in Git
- Multi-client ApplicationSet: adding a new client = one line in the elements list
- `platform-monitoring` application deploys kube-prometheus-stack with Faculty AI dashboards

### Security Hardening
- Azure: API server authorized IP ranges, AAD RBAC, Managed Identity (no service principal secrets)
- AWS: Private EKS endpoint, KMS envelope encryption for secrets, IMDSv2, ECR image scanning
- CI: tfsec + checkov on every PR; Bandit on Python code; daily drift detection with Slack alerts

## Quick Start

### Prerequisites
- Terraform >= 1.7
- Azure CLI + AWS CLI authenticated
- `kubectl`, `argocd` CLI
- Python 3.11+

### Deploy Client A (Dual-Cloud)
```bash
cd terraform/environments/client-a
terraform init
terraform plan
terraform apply
```

### Install Kubeflow + MLflow on AKS
```bash
# Get kubeconfig
az aks get-credentials --name clienta-prod-aks --resource-group clienta-prod-rg

python mlops/kubeflow_setup.py --cluster aks
```

### Install Kubeflow + MLflow on EKS
```bash
python mlops/kubeflow_setup.py \
  --cluster eks \
  --cluster-name clienta-prod-eks \
  --region eu-west-2 \
  --s3-bucket s3://faculty-ai-clienta-mlflow-artifacts
```

### Submit a Training Pipeline
```bash
# Port-forward Kubeflow UI
kubectl port-forward -n kubeflow svc/ml-pipeline-ui 8080:80 &

# Compile and submit
python mlops/sample_pipeline.py --host http://localhost:8080
```

### Bootstrap ArgoCD
```bash
# Install ArgoCD
kubectl create namespace argocd
kubectl apply -n argocd -f https://raw.githubusercontent.com/argoproj/argo-cd/stable/manifests/install.yaml

# Apply Faculty AI platform applications
kubectl apply -f argocd/application.yaml
```

## Module Usage — New Client Onboarding

Instantiate both modules for a new client in under 5 minutes:

```hcl
module "azure_aks" {
  source      = "../../modules/azure-aks"
  client_name = "client-b"
  env         = "prod"
  location    = "westeurope"
  ml_node_vm_size = "Standard_NC6s_v3"
  ml_max_nodes    = 6
  tags        = { client = "client-b", managed_by = "terraform" }
}

module "aws_eks" {
  source      = "../../modules/aws-eks"
  client_name = "client-b"
  env         = "prod"
  region      = "eu-west-1"
  ml_node_instance_types = ["p3.2xlarge", "g4dn.xlarge"]
  tags        = { client = "client-b", managed_by = "terraform" }
}
```

## CI/CD Pipeline

| Stage | Tool | Trigger |
|-------|------|---------|
| IaC security scan | tfsec + checkov | Every PR |
| Terraform fmt check | terraform fmt | Every PR |
| Terraform plan (Azure) | terraform plan | Every PR |
| Terraform plan (AWS) | terraform plan | Every PR |
| Python security | bandit | Every PR |
| Pipeline compile | kfp compiler | Every PR |
| ArgoCD manifest validation | kubeconform | Every PR |
| Daily drift detection | terraform plan -detailed-exitcode | 06:00 UTC daily |
