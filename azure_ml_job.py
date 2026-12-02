"""Submit a separate placement training experiment to Azure Machine Learning."""

import argparse
import os
import shutil
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from azure.ai.ml import Input, MLClient, Output, command
from azure.ai.ml.constants import AssetTypes
from azure.ai.ml.entities import CommandJobLimits, Environment
from azure.identity import DefaultAzureCredential

ROOT = Path(__file__).resolve().parent


def submit(args):
    data_path = args.data.resolve()
    if not data_path.is_file():
        raise FileNotFoundError(f"Dataset is missing: {data_path}")

    with DefaultAzureCredential() as credential:
        client = MLClient(credential, args.subscription_id, args.resource_group, args.workspace)
        tracking_uri = client.workspaces.get(args.workspace).mlflow_tracking_uri
        if not tracking_uri or not tracking_uri.startswith("azureml://"):
            raise ValueError("The Azure ML workspace did not return a tracking URI")

        with TemporaryDirectory(prefix="placement-azure-") as staging:
            for name in ("train.py", "placement_schema.py", "params.yaml", "requirements-train.txt", "requirements-api.txt"):
                shutil.copyfile(ROOT / name, Path(staging) / name)

            job = command(
                display_name="placement-training",
                code=staging,
                command=(
                    "python -m pip install -r requirements-train.txt azureml-mlflow==1.62.0.post7 && "
                    "python train.py --data \"${{inputs.dataset}}\" --output-dir \"${{outputs.model}}\""
                ),
                compute=args.compute,
                environment=Environment(image="python:3.11-slim"),
                experiment_name=args.experiment,
                environment_variables={"MLFLOW_TRACKING_URI": tracking_uri},
                inputs={"dataset": Input(type=AssetTypes.URI_FILE, path=str(data_path), mode="download")},
                outputs={"model": Output(type=AssetTypes.URI_FOLDER, mode="upload")},
                limits=CommandJobLimits(timeout=args.timeout),
            )
            submitted = client.jobs.create_or_update(job)

        print(f"Submitted Azure ML job: {submitted.name}", flush=True)
        deadline = time.monotonic() + args.timeout + 600
        while time.monotonic() < deadline:
            status = client.jobs.get(submitted.name).status
            if status == "Completed":
                return submitted.name
            if status in {"Failed", "Canceled", "NotResponding"}:
                raise RuntimeError(f"Azure ML job {submitted.name} ended with status {status}")
            print(f"{submitted.name}: {status}", flush=True)
            time.sleep(30)
        raise TimeoutError(f"Stopped waiting for Azure ML job {submitted.name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for argument in ("subscription-id", "resource-group", "workspace"):
        default = os.getenv("AZURE_" + argument.replace("-", "_").upper())
        parser.add_argument("--" + argument, default=default, required=not default)
    parser.add_argument("--experiment", default="placement-prediction")
    parser.add_argument("--compute", default="placement-cluster")
    parser.add_argument("--data", type=Path, default=ROOT / "data" / "placementdata.csv")
    parser.add_argument("--timeout", type=int, default=3600, help="Azure job execution timeout in seconds")
    args = parser.parse_args()
    if args.timeout <= 0:
        parser.error("--timeout must be positive")
    submit(args)


if __name__ == "__main__":
    main()
