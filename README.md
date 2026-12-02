# Student Placement Prediction

A small MLOps project built around one question: given a student’s academic record and experience, what placement probability does the model estimate?

The dashboard shows the estimate alongside the model’s evaluation scores. Underneath it, scikit-learn trains the model, DVC tracks the data, MLflow records the experiment, and FastAPI serves predictions.

![Placement Prediction dashboard showing the training split, model evaluation, and student form](docs/screenshots/dashboard.png)

[Run a local demo](#run-a-local-demo) · [See a prediction](#inside-the-dashboard) · [Explore the pipeline](#how-the-pipeline-works)

## Inside the dashboard

Enter seven values and run a prediction. The scorecard shows the model’s estimated probability and flags values outside its training range. Session history keeps the last ten results side by side with the form.

![A completed prediction next to the student profile and two recent results](docs/screenshots/prediction.png)

<details>
<summary>Mobile dashboard and API response</summary>

<p>
  <img src="docs/screenshots/mobile.png" alt="Placement dashboard on a phone with the training chart and model metrics" width="290">
</p>

![FastAPI’s interactive documentation showing a successful POST prediction response](docs/screenshots/api-response.png)

</details>

Screenshots use the original 10,000-record dataset and example inputs. The recorded run selected Random Forest and passed the `0.75` test-F1 gate.

| Test accuracy | F1 for placed students | ROC AUC |
| ---: | ---: | ---: |
| 80.05% | 75.31% | 87.65% |

## Run a local demo

Use Python 3.11. The demo generates 320 synthetic rows, trains a separate model, and needs no Azure account. Its scores describe the synthetic data.

```powershell
git clone https://github.com/dhruvnub/Student-Placement-Prediction.git
cd Student-Placement-Prediction
py -3.11 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-train.txt

.venv\Scripts\python.exe scripts/make_demo_data.py
$env:MLFLOW_EXPERIMENT_NAME = 'placement-prediction-demo'
.venv\Scripts\python.exe train.py --data .demo/students.csv --output-dir .demo/models
$env:PLACEMENT_MODEL_DIR = '.demo/models'
.venv\Scripts\python.exe -m uvicorn app:app --reload
```

Open the [dashboard](http://127.0.0.1:8000) or [interactive API docs](http://127.0.0.1:8000/docs). On macOS or Linux, use `python3.11 -m venv .venv`, replace `.venv\Scripts\python.exe` with `.venv/bin/python`, and set the two environment variables with `export`.

The React dashboard ships prebuilt as `ui.html`. See [frontend development](frontend/README.md) to edit it or rebuild it.

## How the pipeline works

```text
Versioned CSV
    ↓
Fit and validation ──→ Compare Random Forest and Logistic Regression by F1
    ↓
Refit the winner ────→ Measure it on the held-out test set and log to MLflow
    ↓
Model and metadata ──→ FastAPI and the dashboard
    ↓
Docker image ────────→ Verify inference, then publish and deploy from CI
```

The default split is roughly 60% fit, 20% validation, and 20% test. Identical feature profiles stay together across the split. The winning model is refit on the fit and validation data before the test is scored. The classifier’s probability and confidence label are estimates and depend on how representative the training data is.

| File | Responsibility |
| --- | --- |
| [train.py](train.py) · [params.yaml](params.yaml) | Train candidates, select a winner, and write the serving artifacts |
| [dvc.yaml](dvc.yaml) · [dvc.lock](dvc.lock) | Track data, parameters, and artifact versions |
| [app.py](app.py) · [placement_schema.py](placement_schema.py) | Validate student profiles and serve predictions |
| [frontend/](frontend/) | React, GSAP, Lenis, Motion for React, and adapted React Bits components |
| [GitHub Actions](.github/workflows/deploy.yml) · [Jenkinsfile](Jenkinsfile) | Test, train, and verify the image before publishing |

<details>
<summary>Train with the versioned dataset</summary>

Use a fresh terminal so the demo environment variables are unset. Install `requirements.txt` in your virtual environment to add DVC and Azure support. In an activated environment, run:

```console
dvc pull data/placementdata.csv.dvc
dvc repro
mlflow ui --backend-store-uri sqlite:///mlflow.db
```

DVC needs authorized access to the Azure Blob remote. Set `AZURE_STORAGE_CONNECTION_STRING` through your shell or CI secret store. If storage has moved, set the remote URL in your local DVC config with `dvc remote modify --local azureblob url azure://CONTAINER/PREFIX`. If you already have an authorized copy of the tracked CSV, put it at `data/placementdata.csv` and run `dvc repro`.

The trainer writes `models/model.pkl` and `models/metadata.json`. New experiments use local SQLite by default. The committed `mlruns/` directory holds historical runs.

</details>

## API and deployment

| Endpoint | What it returns |
| --- | --- |
| `GET /live` · `GET /health` | Process liveness and model readiness. Readiness returns HTTP 503 until the model is usable. |
| `GET /model/info` | The loaded model’s metadata and evaluation |
| `POST /predict` | The label, placement probability, confidence, model type, and training run ID |
| `POST /predict/batch` | Predictions for up to 500 profiles in a `students` array |

After training the versioned dataset, build the serving image and verify a real prediction:

```console
docker build -t placement-api .
docker run --rm -p 127.0.0.1:8000:8000 placement-api
```

In a second terminal, run `python scripts/verify_deployment.py --url http://127.0.0.1:8000`. It checks that readiness and the prediction both report the expected run ID.

GitHub Actions runs tests on pushes to `main` and on pull requests. Dispatch **Placement MLOps Pipeline** to train, check F1, test the image, publish to Azure Container Registry, and verify the Azure App Service deployment. Jenkins can run the training and image checks on a Windows agent. Both workflows can submit a separate Azure ML experiment.

<details>
<summary>Cloud configuration</summary>

Set the GitHub secrets `AZURE_STORAGE_CONNECTION_STRING`, `ACR_LOGIN_SERVER`, `ACR_USERNAME`, `ACR_PASSWORD`, `AZURE_CLIENT_ID`, `AZURE_CLIENT_SECRET`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID`, and `AZURE_RESOURCE_GROUP`. Optional repository variables `DVC_REMOTE_URL` and `AZURE_WEBAPP_NAME` select the storage location and app. The optional Azure ML experiment also uses `AZURE_ML_WORKSPACE`. For local Azure ML submission options, run `python azure_ml_job.py --help`.

</details>

## Tests

```console
python -m pip install -r requirements-train.txt httpx2==2.14.0
python -m unittest discover -s tests -v
```

The suite covers training and selection, input validation, batch predictions, missing and corrupt artifacts, and the stale-deployment check.
