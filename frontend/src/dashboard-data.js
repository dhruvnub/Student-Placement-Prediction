export const repository = 'https://github.com/dhruvnub/Student-Placement-Prediction';

export const fields = [
  { name: 'CGPA', label: 'CGPA', maximum: 10, step: 0.1, example: 8.5, unit: '/ 10' },
  { name: 'Internships', label: 'Internships', maximum: 10, step: 1, example: 2 },
  { name: 'Projects', label: 'Projects', maximum: 20, step: 1, example: 3 },
  { name: 'AptitudeTestScore', label: 'Aptitude score', maximum: 100, step: 1, example: 80, unit: '/ 100' },
  { name: 'SoftSkillsRating', label: 'Soft skills', maximum: 5, step: 0.1, example: 4.2, unit: '/ 5' },
  { name: 'SSC_Marks', label: 'SSC marks', maximum: 100, step: 1, example: 78, unit: '%' },
  { name: 'HSC_Marks', label: 'HSC marks', maximum: 100, step: 1, example: 75, unit: '%' },
];

export const experiments = [
  ['Python environment', 'requirements.txt', 'Shared package versions for training and serving', 'Local'],
  ['GitHub Actions', '.github/workflows/deploy.yml', 'Tests, trains, builds, and verifies the deployed API', 'CI'],
  ['Jenkins automation', 'Jenkinsfile', 'Windows training pipeline and optional Azure ML submission', 'CI'],
  ['FastAPI inference', 'app.py', 'Single and batch predictions with readiness checks', 'Serving'],
  ['Docker image', 'Dockerfile', 'Packages the model, API, and dashboard for App Service', 'Serving'],
  ['MLflow tracking', 'train.py', 'Records both candidates and the selected model’s test scores', 'Training'],
  ['DVC versioning', 'dvc.yaml', 'Tracks the dataset, training parameters, and artifacts', 'Training'],
  ['MLflow registry', 'mlruns/models', 'Preserves two historical model versions', 'Archive'],
];

export const resources = [
  ['API documentation', 'Explore the prediction endpoints', '/docs'],
  ['Model readiness', 'Inspect the running API and model', '/health'],
  ['MLflow dashboard', 'Open your local experiment tracker', 'http://127.0.0.1:5000'],
  ['GitHub Actions', 'Inspect tests and deployment runs', repository + '/actions'],
  ['Azure Machine Learning', 'Open Azure ML Studio', 'https://ml.azure.com'],
  ['Azure portal', 'Manage App Service and Container Registry', 'https://portal.azure.com'],
];

export function modelName(name) {
  return name?.replace(/([a-z])([A-Z])/g, '$1 $2') || '—';
}

export async function requestJson(path, options) {
  const response = await fetch(path, {
    cache: 'no-store', signal: AbortSignal.timeout(8000), ...options,
  });
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const details = data?.detail;
    const message = Array.isArray(details)
      ? details.map(item => {
        const field = fields.find(({ name }) => name === item.loc.at(-1));
        return field ? field.label + ' — ' + item.msg : item.msg;
      }).join(' ')
      : details;
    throw new Error(message || 'Request failed (HTTP ' + response.status + ').');
  }
  if (!data) throw new Error('The API returned an invalid response.');
  return data;
}
