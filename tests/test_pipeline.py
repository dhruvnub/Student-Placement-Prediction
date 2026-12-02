import csv
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml
from fastapi.testclient import TestClient

import app
from placement_schema import FEATURES, TARGET
from scripts.verify_deployment import STUDENT, expected_run, verify

ROOT = Path(__file__).resolve().parents[1]


class PlacementPipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        cls.root = Path(directory.name)
        cls.models = cls.root / "models"
        cls.data = cls.root / "students.csv"
        cls.params = cls.root / "params.yaml"
        with cls.data.open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=[*FEATURES, TARGET])
            writer.writeheader()
            # Every profile has four negatives and one positive, so classifiers predict the majority.
            for index in range(100):
                writer.writerow({
                    **STUDENT, "CGPA": 7 + index // 5 / 10,
                    TARGET: "Placed" if index % 5 == 0 else "NotPlaced",
                })
        config = yaml.safe_load((ROOT / "params.yaml").read_text(encoding="utf-8"))
        config["model"]["n_estimators"] = 3
        cls.params.write_text(yaml.safe_dump(config), encoding="utf-8")
        result = cls.run_training(cls.data, cls.models)
        if result.returncode:
            raise RuntimeError(result.stdout + result.stderr)
        cls.metadata = json.loads((cls.models / "metadata.json").read_text(encoding="utf-8"))

    @classmethod
    def run_training(cls, data, models):
        tracking = f"sqlite:///{(cls.root / 'mlflow.db').as_posix()}"
        environment = {**os.environ, "MLFLOW_TRACKING_URI": tracking}
        environment.pop("MLFLOW_RUN_ID", None)
        environment.pop("AZUREML_RUN_ID", None)
        return subprocess.run(
            [sys.executable, str(ROOT / "train.py"), "--data", str(data),
             "--params", str(cls.params), "--output-dir", str(models)],
            cwd=cls.root, env=environment, capture_output=True, text=True, timeout=90,
        )

    def setUp(self):
        self.client = TestClient(app.app)
        self.addCleanup(self.client.close)

    def test_fresh_checkout_is_live_but_unready(self):
        with patch.object(app, "MODEL_DIR", self.root / "missing"):
            self.assertEqual(self.client.get("/").status_code, 200)
            self.assertEqual(self.client.get("/live").status_code, 200)
            self.assertEqual(self.client.get("/docs").status_code, 200)
            health = self.client.get("/health")
            self.assertEqual(health.status_code, 503)
            self.assertIs(health.json()["model_ready"], False)
            self.assertEqual(self.client.post("/predict", json=STUDENT).status_code, 503)

    def test_zero_f1_still_exports_usable_artifacts(self):
        self.assertEqual(self.metadata["metrics"]["f1"], 0)
        self.assertEqual(set(self.metadata["validation_metrics"]), {"RandomForest", "LogisticRegression"})
        self.assertEqual(self.metadata["split_counts"], {"fit": 60, "validation": 20, "test": 20})
        with patch.object(app, "MODEL_DIR", self.models):
            response = self.client.get("/health")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["run_id"], self.metadata["run_id"])
            result = self.client.post("/predict", json=STUDENT)
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result.json()["run_id"], self.metadata["run_id"])
            self.assertEqual(self.client.get("/model/info").json()["status"], "loaded")

    def test_api_rejects_bad_input(self):
        for patch_values in ({"CGPA": 11}, {"Internships": 1.5}, {"Projects": True}, {"extra": 1}):
            with self.subTest(patch_values=patch_values):
                response = self.client.post("/predict", json={**STUDENT, **patch_values})
                self.assertEqual(response.status_code, 422)
        nonfinite = json.dumps({**STUDENT, "CGPA": float("nan")})
        response = self.client.post("/predict", content=nonfinite, headers={"Content-Type": "application/json"})
        self.assertEqual(response.status_code, 422)

    def test_batch_matches_single_predictions_and_has_a_limit(self):
        with patch.object(app, "MODEL_DIR", self.models):
            students = [STUDENT, {**STUDENT, "CGPA": 2.0}]
            batch = self.client.post("/predict/batch", json={"students": students})
            self.assertEqual(batch.status_code, 200)
            self.assertEqual(batch.json()["count"], len(students))
            for index, student in enumerate(students):
                single = self.client.post("/predict", json=student).json()
                expected = {key: single[key] for key in ("placement_status", "probability_placed")}
                if "outside_training_range" in single:
                    expected["outside_training_range"] = single["outside_training_range"]
                self.assertEqual(batch.json()["predictions"][index], expected)
            self.assertEqual(batch.json()["predictions"][1]["outside_training_range"], ["CGPA"])
            empty = self.client.post("/predict/batch", json={"students": []})
            self.assertEqual(empty.json(), {"count": 0, "predictions": []})
            large = self.client.post("/predict/batch", json={"students": [STUDENT] * 501})
            self.assertEqual(large.status_code, 422)

    def test_corrupt_artifact_fails_readiness_and_recovers_after_replacement(self):
        with tempfile.TemporaryDirectory(dir=self.root) as directory:
            models = Path(directory)
            (models / "metadata.json").write_bytes((self.models / "metadata.json").read_bytes())
            model = models / "model.pkl"
            model.write_bytes(b"invalid artifact")
            with patch.object(app, "MODEL_DIR", models), self.assertLogs("app", level="ERROR"):
                self.assertEqual(self.client.get("/health").status_code, 503)
                self.assertEqual(self.client.post("/predict", json=STUDENT).status_code, 503)
                model.write_bytes((self.models / "model.pkl").read_bytes())
                self.assertEqual(self.client.get("/health").status_code, 200)

    def test_bad_label_fails_before_export(self):
        with tempfile.TemporaryDirectory(dir=self.root) as directory:
            directory = Path(directory)
            data = directory / "invalid.csv"
            data.write_text(self.data.read_text(encoding="utf-8").replace("NotPlaced", "Unknown"), encoding="utf-8")
            output = directory / "models"
            process = self.run_training(data, output)
            self.assertNotEqual(process.returncode, 0)
            self.assertIn("must contain both labels", process.stderr)
            self.assertFalse(output.exists())

    def test_deployment_gate_and_run_verification(self):
        path = self.models / "metadata.json"
        with self.assertRaises(ValueError):
            expected_run(path, 0.75)
        run_id = expected_run(path, 0)
        with patch("scripts.verify_deployment.request_json") as request:
            request.side_effect = [
                {"model_ready": True, "run_id": run_id},
                {"run_id": run_id, "placement_status": "Not Placed", "probability_placed": 0.2},
            ]
            verify("http://localhost", run_id, 0)
            request.side_effect = [{"model_ready": True, "run_id": "previous-deployment"}]
            with self.assertRaisesRegex(RuntimeError, "expected model"):
                verify("http://localhost", run_id, 0)


if __name__ == "__main__":
    unittest.main()
