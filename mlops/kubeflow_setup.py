#!/usr/bin/env python3
"""
Faculty AI MLOps Platform — Kubeflow Pipelines Setup
Installs and configures Kubeflow Pipelines on AKS or EKS for data scientist enablement.

Usage:
  python kubeflow_setup.py --cluster aks --kubeconfig ~/.kube/config
  python kubeflow_setup.py --cluster eks --region eu-west-2 --cluster-name clienta-prod-eks
"""

import argparse
import subprocess
import sys
import time
import json


KUBEFLOW_PIPELINES_VERSION = "2.1.0"
NAMESPACE = "kubeflow"

MANIFESTS = {
    "standalone": f"https://github.com/kubeflow/pipelines/releases/download/{KUBEFLOW_PIPELINES_VERSION}/kfp-standalone.yaml",
}


def run(cmd: list[str], check: bool = True, capture: bool = False) -> subprocess.CompletedProcess:
    print(f"  $ {' '.join(cmd)}")
    return subprocess.run(cmd, check=check, capture_output=capture, text=True)


def kubectl(*args):
    return run(["kubectl"] + list(args))


def wait_for_rollout(deployment: str, namespace: str, timeout: int = 300):
    print(f"  Waiting for {deployment} rollout...")
    run(["kubectl", "rollout", "status", f"deployment/{deployment}",
         "-n", namespace, f"--timeout={timeout}s"])


def setup_kubeflow(cluster_type: str):
    print(f"\n[1/5] Creating namespace: {NAMESPACE}")
    run(["kubectl", "create", "namespace", NAMESPACE], check=False)

    print(f"\n[2/5] Applying Kubeflow Pipelines {KUBEFLOW_PIPELINES_VERSION} manifests")
    run(["kubectl", "apply", "-k",
         f"github.com/kubeflow/pipelines/manifests/kustomize/env/cert-manager/platform-agnostic-multi-user?ref={KUBEFLOW_PIPELINES_VERSION}"])

    print("\n[3/5] Waiting for core deployments...")
    core_deployments = [
        "ml-pipeline",
        "ml-pipeline-ui",
        "ml-pipeline-scheduledworkflow",
        "ml-pipeline-persistenceagent",
        "metadata-grpc-deployment",
        "minio",
    ]
    for d in core_deployments:
        try:
            wait_for_rollout(d, NAMESPACE)
        except subprocess.CalledProcessError:
            print(f"  WARNING: {d} did not become ready in time — check pod logs")

    print("\n[4/5] Configuring data scientist RBAC")
    rbac = {
        "apiVersion": "rbac.authorization.k8s.io/v1",
        "kind": "ClusterRole",
        "metadata": {"name": "kubeflow-data-scientist"},
        "rules": [
            {
                "apiGroups": ["pipelines.kubeflow.org"],
                "resources": ["pipelines", "pipelineruns", "experiments", "runs"],
                "verbs": ["get", "list", "create", "patch", "delete"]
            },
            {
                "apiGroups": [""],
                "resources": ["pods", "pods/log"],
                "verbs": ["get", "list"]
            }
        ]
    }
    import tempfile, yaml
    with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as f:
        # Write as JSON (kubectl accepts both)
        json.dump(rbac, f)
        tmp = f.name
    run(["kubectl", "apply", "-f", tmp])

    print("\n[5/5] Getting UI endpoint")
    if cluster_type == "aks":
        # Azure — use port-forward for internal access (use Ingress for production)
        print("  Access Kubeflow UI:")
        print("  kubectl port-forward -n kubeflow svc/ml-pipeline-ui 8080:80")
        print("  Then open: http://localhost:8080")
    else:
        # AWS — get LoadBalancer service
        result = run(
            ["kubectl", "get", "svc", "ml-pipeline-ui", "-n", NAMESPACE,
             "-o", "jsonpath={.status.loadBalancer.ingress[0].hostname}"],
            capture=True, check=False
        )
        lb = result.stdout.strip()
        if lb:
            print(f"  Kubeflow UI: http://{lb}")
        else:
            print("  LoadBalancer pending — run:")
            print("  kubectl get svc ml-pipeline-ui -n kubeflow")

    print("\n✓ Kubeflow Pipelines setup complete")


def install_mlflow_tracking(s3_bucket: str | None = None, azure_storage: str | None = None):
    """Deploy MLflow tracking server as a Kubernetes deployment."""
    print("\n[MLflow] Deploying MLflow tracking server")

    backend_store = "sqlite:///mlflow.db"  # override with PostgreSQL in prod
    artifact_root = s3_bucket or azure_storage or "/mlflow/artifacts"

    manifest = f"""
apiVersion: apps/v1
kind: Deployment
metadata:
  name: mlflow-tracking
  namespace: kubeflow
  labels:
    app: mlflow-tracking
spec:
  replicas: 1
  selector:
    matchLabels:
      app: mlflow-tracking
  template:
    metadata:
      labels:
        app: mlflow-tracking
    spec:
      containers:
      - name: mlflow
        image: ghcr.io/mlflow/mlflow:v2.11.0
        args:
        - mlflow
        - server
        - --host=0.0.0.0
        - --port=5000
        - --backend-store-uri={backend_store}
        - --default-artifact-root={artifact_root}
        ports:
        - containerPort: 5000
        resources:
          requests:
            cpu: "250m"
            memory: "512Mi"
          limits:
            cpu: "1"
            memory: "2Gi"
---
apiVersion: v1
kind: Service
metadata:
  name: mlflow-tracking
  namespace: kubeflow
spec:
  selector:
    app: mlflow-tracking
  ports:
  - port: 5000
    targetPort: 5000
"""
    import tempfile
    with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as f:
        f.write(manifest)
        tmp = f.name

    run(["kubectl", "apply", "-f", tmp])
    wait_for_rollout("mlflow-tracking", NAMESPACE)
    print("  MLflow tracking server deployed — access via port-forward on 5000")
    print("  kubectl port-forward -n kubeflow svc/mlflow-tracking 5000:5000")


def main():
    parser = argparse.ArgumentParser(description="Faculty AI — Kubeflow + MLflow setup")
    parser.add_argument("--cluster", choices=["aks", "eks"], required=True)
    parser.add_argument("--kubeconfig", help="Path to kubeconfig (default: ~/.kube/config)")
    parser.add_argument("--region", help="AWS region (EKS only)")
    parser.add_argument("--cluster-name", help="EKS cluster name (EKS only)")
    parser.add_argument("--skip-mlflow", action="store_true", help="Skip MLflow deployment")
    parser.add_argument("--s3-bucket", help="S3 bucket for MLflow artifacts (s3://...)")
    args = parser.parse_args()

    if args.cluster == "eks" and args.cluster_name:
        print(f"Updating kubeconfig for EKS cluster: {args.cluster_name}")
        run(["aws", "eks", "update-kubeconfig",
             "--name", args.cluster_name,
             "--region", args.region or "eu-west-2"])

    print(f"=== Faculty AI MLOps Setup — {args.cluster.upper()} ===")
    setup_kubeflow(args.cluster)

    if not args.skip_mlflow:
        install_mlflow_tracking(s3_bucket=args.s3_bucket)

    print("\n=== Setup Complete ===")
    print("Data scientists can now submit pipelines via:")
    print("  from kfp import Client")
    print("  client = Client(host='http://localhost:8080')")
    print("  client.create_run_from_pipeline_func(my_pipeline, arguments={})")


if __name__ == "__main__":
    main()
