"""Train placement classifiers and write the winner for the inference API."""

import argparse
import hashlib
import io
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import joblib
import mlflow
import numpy as np
import pandas as pd
import yaml
from filelock import FileLock
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from placement_schema import FEATURES, LABELS, TARGET

ROOT = Path(__file__).resolve().parent
EXPERIMENT = "placement-prediction"


def read_data(path):
    data = path.read_bytes()
    df = pd.read_csv(io.BytesIO(data))
    missing = set([*FEATURES, TARGET]) - set(df.columns)
    if missing:
        raise ValueError(f"Missing CSV columns: {', '.join(sorted(missing))}")
    target = df[TARGET].replace("NotPlaced", "Not Placed")
    if not target.isin(LABELS).all() or target.nunique() != len(LABELS):
        raise ValueError(f"{TARGET} must contain both labels: {', '.join(LABELS)}")
    features = df[FEATURES].apply(pd.to_numeric, errors="coerce")
    if not np.isfinite(features.to_numpy()).all():
        raise ValueError("All feature values must be finite numbers")
    return features, target.map(LABELS), hashlib.sha256(data).hexdigest()


def score(model, features, labels):
    predictions = model.predict(features)
    probabilities = model.predict_proba(features)[:, 1]
    return {
        "accuracy": accuracy_score(labels, predictions),
        "f1": f1_score(labels, predictions, zero_division=0),
        "precision": precision_score(labels, predictions, zero_division=0),
        "recall": recall_score(labels, predictions, zero_division=0),
        "roc_auc": roc_auc_score(labels, probabilities),
    }


def train(data_path, params_path, output_dir):
    params = yaml.safe_load(params_path.read_text(encoding="utf-8"))
    settings = params["model"]
    test_size = params["split"]["test_size"]
    validation_size = params["split"]["validation_size"]
    seed = settings["random_state"]
    if not (0 < test_size < 1 and 0 < validation_size < 1 - test_size):
        raise ValueError("Validation and test fractions must be positive and sum to less than 1")

    features, labels, data_hash = read_data(data_path)
    # Predictors can be identical for multiple rows. Keep each profile in one
    # split, including profiles that have both outcomes.
    groups = features.groupby(FEATURES, sort=False).ngroup()
    group_labels = labels.groupby(groups).mean().ge(0.5)
    try:
        development_groups, test_groups = train_test_split(
            group_labels.index, test_size=test_size, random_state=seed, stratify=group_labels,
        )
        fit_groups, validation_groups = train_test_split(
            development_groups, test_size=validation_size / (1 - test_size),
            random_state=seed, stratify=group_labels.loc[development_groups],
        )
    except ValueError as exc:
        raise ValueError("Dataset has too few distinct profiles for the configured stratified splits") from exc

    fit_mask = groups.isin(fit_groups)
    validation_mask = groups.isin(validation_groups)
    test_mask = groups.isin(test_groups)
    development_mask = ~test_mask
    fit, fit_labels = features.loc[fit_mask], labels.loc[fit_mask]
    validation, validation_labels = features.loc[validation_mask], labels.loc[validation_mask]
    test, test_labels = features.loc[test_mask], labels.loc[test_mask]
    development, development_labels = features.loc[development_mask], labels.loc[development_mask]
    if any(split.nunique() != len(LABELS) for split in (fit_labels, validation_labels, test_labels)):
        raise ValueError("Each split must contain both placement labels")

    tracking_uri = os.getenv("MLFLOW_TRACKING_URI", f"sqlite:///{(ROOT / 'mlflow.db').as_posix()}")
    mlflow.set_tracking_uri(tracking_uri)
    azure_run = os.getenv("AZUREML_RUN_ID") if tracking_uri.startswith("azureml://") else None
    if not azure_run and not os.getenv("MLFLOW_RUN_ID"):
        mlflow.set_experiment(os.getenv("MLFLOW_EXPERIMENT_NAME", EXPERIMENT))

    candidates = {
        "RandomForest": RandomForestClassifier(
            n_estimators=settings["n_estimators"], max_depth=settings["max_depth"], random_state=seed,
        ),
        "LogisticRegression": make_pipeline(
            StandardScaler(),
            LogisticRegression(C=settings["logistic_c"], max_iter=settings["logistic_max_iter"], random_state=seed),
        ),
    }
    evaluated = {}
    with mlflow.start_run(run_id=azure_run, run_name="placement-training") as training_run:
        mlflow.log_params({**settings, "test_size": test_size, "validation_size": validation_size})
        for name, model in candidates.items():
            model.fit(fit, fit_labels)
            metrics = score(model, validation, validation_labels)
            mlflow.log_metrics({f"{name}_validation_{key}": value for key, value in metrics.items()})
            evaluated[name] = metrics

        winner = max(evaluated, key=lambda name: evaluated[name]["f1"])
        model = candidates[winner]
        model.fit(development, development_labels)
        test_metrics = score(model, test, test_labels)
        mlflow.log_param("selected_model", winner)
        mlflow.log_metrics({f"test_{key}": value for key, value in test_metrics.items()})
        metadata = {
            "run_id": training_run.info.run_id,
            "model_type": winner,
            "features": FEATURES,
            "metrics": test_metrics,
            "validation_metrics": evaluated,
            "split_counts": {"fit": len(fit), "validation": len(validation), "test": len(test)},
            "feature_ranges": {
                name: [float(development[name].min()), float(development[name].max())] for name in FEATURES
            },
            "data_sha256": data_hash,
        }

        output_dir.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=output_dir) as directory:
            temporary = Path(directory)
            model_file = temporary / "model.pkl"
            joblib.dump(model, model_file, compress=3)
            metadata["model_sha256"] = hashlib.sha256(model_file.read_bytes()).hexdigest()
            metadata_file = temporary / "metadata.json"
            metadata_file.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
            lock_path = output_dir.parent / f".{output_dir.name}.placement-publish.lock"
            with FileLock(lock_path, timeout=60):
                os.replace(model_file, output_dir / model_file.name)
                os.replace(metadata_file, output_dir / metadata_file.name)
    return metadata


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT / "data" / "placementdata.csv")
    parser.add_argument("--params", type=Path, default=ROOT / "params.yaml")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "models")
    args = parser.parse_args()
    metadata = train(args.data, args.params, args.output_dir)
    print(json.dumps(metadata, indent=2))


if __name__ == "__main__":
    main()
