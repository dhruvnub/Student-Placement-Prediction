"""FastAPI inference and a same-origin dashboard for placement prediction."""

import hashlib
import io
import json
import logging
import os
from functools import lru_cache
from pathlib import Path
from threading import Lock
from typing import Annotated

import joblib
import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from placement_schema import FEATURES, Student

ROOT = Path(__file__).resolve().parent
MODEL_DIR = Path(os.getenv("PLACEMENT_MODEL_DIR", ROOT / "models"))
VERSION = "1.0.0"
LOGGER = logging.getLogger(__name__)
LOAD_LOCK = Lock()

app = FastAPI(title="Placement Prediction API", version=VERSION)

origins = [origin.strip() for origin in os.getenv("PLACEMENT_CORS_ORIGINS", "").split(",") if origin.strip()]
if origins:
    app.add_middleware(
        CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST"], allow_headers=["Content-Type"],
    )


class BatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    students: Annotated[list[Student], Field(max_length=500)]


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError):
    # Error text and field locations are enough for clients. Raw invalid input may
    # include non-finite JSON values, which cannot be serialized in an error reply.
    detail = [{key: error[key] for key in ("loc", "msg", "type")} for error in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": detail})


def model_outputs(model, features):
    predictions = model.predict(features)
    probabilities = model.predict_proba(features)[:, 1]
    return predictions, probabilities


@lru_cache(maxsize=1)
def read_artifact(model_path, metadata_path, signatures):
    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        valid_identity = all(isinstance(metadata.get(key), str) and metadata[key] for key in ("run_id", "model_type"))
        if metadata["features"] != FEATURES or not valid_identity:
            raise ValueError("Unexpected model metadata")
        json.dumps(metadata, allow_nan=False)
        ranges = metadata.get("feature_ranges")
        if ranges is not None and (
            set(ranges) != set(FEATURES)
            or any(len(limits) != 2 or limits[0] > limits[1] for limits in ranges.values())
        ):
            raise ValueError("Unexpected feature ranges")
        model_bytes = model_path.read_bytes()
        expected_hash = metadata.get("model_sha256")
        if expected_hash and hashlib.sha256(model_bytes).hexdigest() != expected_hash:
            raise ValueError("Model checksum does not match the metadata")
        model = joblib.load(io.BytesIO(model_bytes))
        if list(model.feature_names_in_) != FEATURES or list(model.classes_) != [0, 1]:
            raise ValueError("Model features or classes do not match the inference schema")
        sample = pd.DataFrame([[0] * len(FEATURES)], columns=FEATURES)
        predictions, probabilities = model_outputs(model, sample)
        if predictions.shape != (1,) or probabilities.shape != (1,) or not 0 <= probabilities[0] <= 1:
            raise ValueError("Unexpected output from model readiness check")
        return model, metadata
    except Exception:
        LOGGER.exception("Could not load placement model from %s", model_path)
        return None


def current_artifact():
    model_path = MODEL_DIR / "model.pkl"
    metadata_path = MODEL_DIR / "metadata.json"
    with LOAD_LOCK:
        try:
            stats = [path.stat() for path in (model_path, metadata_path)]
        except OSError:
            return None
        signatures = tuple((stat.st_ino, stat.st_size, stat.st_mtime_ns) for stat in stats)
        return read_artifact(model_path, metadata_path, signatures)


def require_model():
    artifact = current_artifact()
    if artifact is None:
        raise HTTPException(status_code=503, detail="Placement model is unavailable")
    return artifact


@app.get("/", include_in_schema=False)
def serve_ui():
    return FileResponse(ROOT / "ui.html")


@app.get("/live", tags=["System"])
@app.get("/robots933456.txt", include_in_schema=False)
def liveness():
    return {"status": "alive"}


@app.get("/health", tags=["System"])
def health():
    artifact = current_artifact()
    if artifact is None:
        return JSONResponse(
            status_code=503, content={"status": "unavailable", "model_ready": False, "version": VERSION},
        )
    _, metadata = artifact
    return {"status": "healthy", "model_ready": True, "version": VERSION, "run_id": metadata["run_id"]}


@app.get("/model/info", tags=["Model"])
def model_info():
    artifact = current_artifact()
    if artifact is None:
        return {"status": "not_trained", "message": "Placement model is unavailable"}
    _, metadata = artifact
    return {**metadata, "status": "loaded"}


def predict_students(model, metadata, students):
    if not students:
        return []
    features = pd.DataFrame([student.model_dump() for student in students], columns=FEATURES)
    predictions, probabilities = model_outputs(model, features)
    if not np.isfinite(probabilities).all():
        raise HTTPException(status_code=503, detail="Placement model returned an invalid probability")
    results = []
    ranges = metadata.get("feature_ranges", {})
    for student, prediction, probability in zip(students, predictions, probabilities):
        result = {
            "placement_status": "Placed" if prediction == 1 else "Not Placed",
            "probability_placed": round(float(probability), 4),
        }
        outside = [name for name, (low, high) in ranges.items() if not low <= getattr(student, name) <= high]
        if outside:
            result["outside_training_range"] = outside
        results.append((result, probability))
    return results


@app.post("/predict", tags=["Inference"])
def predict(student: Student):
    model, metadata = require_model()
    result, probability = predict_students(model, metadata, [student])[0]
    return {
        **result,
        "confidence": "High" if probability > 0.75 or probability < 0.25 else "Medium",
        "model_type": metadata["model_type"],
        "run_id": metadata["run_id"],
    }


@app.post("/predict/batch", tags=["Inference"])
def predict_batch(batch: BatchRequest):
    model, metadata = require_model()
    predictions = [result for result, _ in predict_students(model, metadata, batch.students)]
    return {"count": len(predictions), "predictions": predictions}
