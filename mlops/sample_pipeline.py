#!/usr/bin/env python3
"""
Faculty AI MLOps — Sample Kubeflow Pipeline for Data Scientists
Demonstrates the end-to-end ML training workflow on the Faculty AI platform.

Run: python sample_pipeline.py --host http://localhost:8080
"""

import argparse
from kfp import dsl, compiler, Client
from kfp.dsl import component, pipeline, Output, Dataset, Model, Metrics


@component(
    base_image="python:3.11-slim",
    packages_to_install=["pandas", "scikit-learn", "boto3"],
)
def ingest_data(
    dataset_uri: str,
    output_dataset: Output[Dataset],
):
    """Ingest raw data from S3 or Azure Blob and validate schema."""
    import pandas as pd
    import json

    print(f"Ingesting dataset from: {dataset_uri}")
    # Simulate ingestion — replace with actual S3/Azure read
    df = pd.DataFrame({
        "feature_1": range(1000),
        "feature_2": range(1000, 2000),
        "label": [i % 2 for i in range(1000)],
    })

    df.to_csv(output_dataset.path, index=False)
    print(f"Dataset shape: {df.shape} | Labels: {df['label'].value_counts().to_dict()}")


@component(
    base_image="python:3.11-slim",
    packages_to_install=["pandas", "scikit-learn"],
)
def preprocess(
    input_dataset: dsl.Input[Dataset],
    output_dataset: Output[Dataset],
    test_split: float = 0.2,
):
    """Feature engineering and train/test split."""
    import pandas as pd
    from sklearn.model_selection import train_test_split

    df = pd.read_csv(input_dataset.path)
    train, test = train_test_split(df, test_size=test_split, random_state=42)

    import os, json
    output_dir = os.path.dirname(output_dataset.path)
    train.to_csv(os.path.join(output_dir, "train.csv"), index=False)
    test.to_csv(os.path.join(output_dir, "test.csv"), index=False)
    output_dataset.path = output_dir
    print(f"Train: {len(train)} | Test: {len(test)}")


@component(
    base_image="python:3.11-slim",
    packages_to_install=["pandas", "scikit-learn", "mlflow"],
)
def train_model(
    preprocessed_data: dsl.Input[Dataset],
    model_output: Output[Model],
    metrics_output: Output[Metrics],
    mlflow_tracking_uri: str,
    n_estimators: int = 100,
    max_depth: int = 5,
):
    """Train a Random Forest classifier and log to MLflow."""
    import pandas as pd
    import mlflow
    import mlflow.sklearn
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.metrics import accuracy_score, roc_auc_score
    import os

    mlflow.set_tracking_uri(mlflow_tracking_uri)
    mlflow.set_experiment("faculty-ai-client-a-poc")

    train = pd.read_csv(os.path.join(preprocessed_data.path, "train.csv"))
    test = pd.read_csv(os.path.join(preprocessed_data.path, "test.csv"))

    X_train = train.drop("label", axis=1)
    y_train = train["label"]
    X_test = test.drop("label", axis=1)
    y_test = test["label"]

    with mlflow.start_run() as run:
        model = RandomForestClassifier(
            n_estimators=n_estimators, max_depth=max_depth, random_state=42
        )
        model.fit(X_train, y_train)

        preds = model.predict(X_test)
        acc = accuracy_score(y_test, preds)
        auc = roc_auc_score(y_test, model.predict_proba(X_test)[:, 1])

        mlflow.log_params({"n_estimators": n_estimators, "max_depth": max_depth})
        mlflow.log_metrics({"accuracy": acc, "auc": auc})
        mlflow.sklearn.log_model(model, "model")

        metrics_output.log_metric("accuracy", acc)
        metrics_output.log_metric("auc", auc)

        print(f"Accuracy: {acc:.4f} | AUC: {auc:.4f} | Run ID: {run.info.run_id}")

    mlflow.sklearn.save_model(model, model_output.path)


@component(
    base_image="python:3.11-slim",
    packages_to_install=["scikit-learn", "mlflow"],
)
def validate_and_register(
    model: dsl.Input[Model],
    metrics: dsl.Input[Metrics],
    mlflow_tracking_uri: str,
    accuracy_threshold: float = 0.80,
):
    """Validate model quality gate and register to MLflow Model Registry."""
    import mlflow

    mlflow.set_tracking_uri(mlflow_tracking_uri)

    acc = metrics.metadata.get("accuracy", 0)
    print(f"Model accuracy: {acc:.4f} (threshold: {accuracy_threshold})")

    if acc < accuracy_threshold:
        raise ValueError(
            f"Model accuracy {acc:.4f} below threshold {accuracy_threshold}. "
            "Pipeline halted — model NOT registered."
        )

    print("✓ Quality gate passed — registering model to MLflow Model Registry")
    mlflow.sklearn.log_model(
        mlflow.sklearn.load_model(model.path),
        "faculty-ai-poc-model",
        registered_model_name="faculty-ai-poc-model",
    )
    print("Model registered as 'faculty-ai-poc-model' (Staging stage)")


@pipeline(
    name="faculty-ai-mlops-training-pipeline",
    description="End-to-end ML training pipeline for Faculty AI client platforms",
)
def faculty_ai_pipeline(
    dataset_uri: str = "s3://faculty-ai-data/client-a/raw/dataset.csv",
    mlflow_tracking_uri: str = "http://mlflow-tracking.kubeflow.svc.cluster.local:5000",
    n_estimators: int = 100,
    max_depth: int = 5,
    test_split: float = 0.2,
    accuracy_threshold: float = 0.80,
):
    ingest_task = ingest_data(dataset_uri=dataset_uri)
    ingest_task.set_caching_options(enable_caching=True)

    preprocess_task = preprocess(
        input_dataset=ingest_task.outputs["output_dataset"],
        test_split=test_split,
    )

    train_task = train_model(
        preprocessed_data=preprocess_task.outputs["output_dataset"],
        mlflow_tracking_uri=mlflow_tracking_uri,
        n_estimators=n_estimators,
        max_depth=max_depth,
    )
    # Pin to ML worker node pool
    train_task.set_accelerator_type("nvidia.com/gpu").set_accelerator_limit(1)
    train_task.add_node_selector_constraint("nodepool-type", "ml-workers")

    validate_and_register(
        model=train_task.outputs["model_output"],
        metrics=train_task.outputs["metrics_output"],
        mlflow_tracking_uri=mlflow_tracking_uri,
        accuracy_threshold=accuracy_threshold,
    )


def main():
    parser = argparse.ArgumentParser(description="Submit Faculty AI training pipeline")
    parser.add_argument("--host", default="http://localhost:8080", help="Kubeflow Pipelines host")
    parser.add_argument("--compile-only", action="store_true", help="Compile to YAML only, do not submit")
    parser.add_argument("--output", default="faculty_ai_pipeline.yaml", help="Compiled pipeline output file")
    args = parser.parse_args()

    print("Compiling pipeline...")
    compiler.Compiler().compile(faculty_ai_pipeline, args.output)
    print(f"  ✓ Compiled to {args.output}")

    if not args.compile_only:
        print(f"Submitting pipeline to {args.host}...")
        client = Client(host=args.host)
        run = client.create_run_from_pipeline_package(
            pipeline_file=args.output,
            arguments={
                "dataset_uri": "s3://faculty-ai-data/client-a/raw/dataset.csv",
                "n_estimators": 200,
                "max_depth": 8,
            },
            run_name="faculty-ai-poc-run",
            experiment_name="faculty-ai-client-a-poc",
        )
        print(f"  ✓ Pipeline run submitted: {run.run_id}")
        print(f"  Track at: {args.host}/#/runs/details/{run.run_id}")


if __name__ == "__main__":
    main()
