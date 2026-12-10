# MediSync AI — Healthcare Medicine Supply Intelligence & Redistribution

MediSync AI is a deterministic-first healthcare supply intelligence platform with grounded Gemini AI explanations, multi-facility redistribution, off-site custody tracking, quarantined inventory isolation, and append-only audit ledgers.

## Stack
- **Frontend:** React 18, TypeScript, Tailwind CSS, Recharts, Vite
- **Backend:** Python 3.12, FastAPI, Pydantic v2, Pandas, NumPy
- **Database:** SQLite (`WAL` mode, foreign keys & append-only triggers enforced)
- **AI:** Google Gemini API (`google-genai`, strictly read-only with deterministic fallback)
- **Deployment:** Google Cloud Run (single multi-stage Docker container)

## SQLite Persistence Notice (Cloud Run Demo Mode)
Cloud Run containers use an ephemeral writable filesystem. Local SQLite writes (stock adjustments, transfer approvals, quarantine resolutions) persist only for the lifetime of the running container instance and reset to the deterministic baseline (`seed_data.py`, RNG seed `42`) upon container restart or redeployment. For demo consistency, deploy with `max-instances=1`. Production deployments requiring permanent persistence should migrate to Cloud SQL or GCS-backed Litestream.

## Local Development

### Backend
```bash
cd backend
python -m venv .venv
# Activate venv, then:
python -m pip install -e ".[dev]"
uvicorn app.main:app --reload --port 8080
```

Run backend tests:
```bash
cd backend
pytest
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```

Run frontend checks:
```bash
cd frontend
npm run test
npx tsc --noEmit
npm run build
```

## Google Cloud Run Deployment
```bash
gcloud builds submit --tag gcr.io/PROJECT_ID/medisync-ai
gcloud run deploy medisync-ai \
  --image gcr.io/PROJECT_ID/medisync-ai \
  --platform managed \
  --region us-central1 \
  --allow-unauthenticated \
  --max-instances 1 \
  --memory 512Mi \
  --set-env-vars PERSISTENCE_MODE=ephemeral_seeded_demo \
  --set-secrets GEMINI_API_KEY=gemini-api-key:latest,MEDISYNC_API_KEY=medisync-api-key:latest
```
