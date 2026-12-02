"""Verify that a running service is serving the intended placement artifact."""

import argparse
import json
import math
import re
import time
from pathlib import Path
from urllib.request import Request, urlopen

STUDENT = {
    "CGPA": 8.5, "Internships": 2, "Projects": 3, "AptitudeTestScore": 80,
    "SoftSkillsRating": 4.2, "SSC_Marks": 78, "HSC_Marks": 75,
}


def expected_run(metadata_path, minimum_f1):
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    f1 = metadata["metrics"]["f1"]
    if type(f1) not in (int, float) or not math.isfinite(f1) or not minimum_f1 <= f1 <= 1:
        raise ValueError(f"Test F1 {f1} must be between {minimum_f1} and 1")
    run_id = metadata["run_id"]
    if not isinstance(run_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,80}", run_id):
        raise ValueError("Model metadata has an invalid training run ID")
    return run_id


def request_json(url, data=None):
    request = Request(url, headers={"Cache-Control": "no-cache"})
    if data is not None:
        request = Request(url, json.dumps(data).encode(), headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=5) as response:
        return json.load(response)


def verify(url, run_id, timeout):
    deadline = time.monotonic() + timeout
    while True:
        try:
            health = request_json(url + "/health")
            if health.get("model_ready") is not True or health.get("run_id") != run_id:
                raise ValueError("The expected model is not ready")
            prediction = request_json(url + "/predict", STUDENT)
            if prediction.get("run_id") != run_id:
                raise ValueError("The prediction came from a different training run")
            if prediction.get("placement_status") not in {"Placed", "Not Placed"}:
                raise ValueError("Prediction did not contain a placement label")
            if type(prediction.get("probability_placed")) not in (int, float) or not 0 <= prediction["probability_placed"] <= 1:
                raise ValueError("Prediction did not contain a valid probability")
            return
        except (OSError, ValueError, TypeError, AttributeError) as exc:
            if time.monotonic() >= deadline:
                raise RuntimeError(f"Deployment verification failed: {exc}") from exc
            time.sleep(min(5, max(0, deadline - time.monotonic())))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--metadata", type=Path, default=Path("models/metadata.json"))
    parser.add_argument("--minimum-f1", type=float, default=0.75)
    parser.add_argument("--url", help="Check readiness and inference at this URL after the F1 gate")
    parser.add_argument("--timeout", type=float, default=180)
    args = parser.parse_args()
    run_id = expected_run(args.metadata, args.minimum_f1)
    if args.url:
        verify(args.url.rstrip("/"), run_id, args.timeout)
        print(f"Verified readiness and prediction for run {run_id}")
    else:
        print(f"Test F1 gate passed for run {run_id}")


if __name__ == "__main__":
    main()
