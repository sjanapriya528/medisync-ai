# MediSync AI — Healthcare Medicine Supply Intelligence & Redistribution

MediSync AI is a deterministic-first healthcare supply intelligence platform with grounded Gemini AI explanations, multi-facility redistribution, off-site custody tracking, quarantined inventory isolation, and append-only audit ledgers.

## Chosen Vertical
**The Last-Mile Healthcare Crisis: Preventing Essential Medicine Stockouts Before They Happen**

Last-mile hospitals and community clinics frequently suffer simultaneous stockouts of vital medicines (such as Ceftriaxone, Insulin, Epinephrine, and Oxytocin) alongside preventable expiry waste at regional depots. MediSync AI bridges this gap with deterministic inventory forecasting, FEFO expiry simulation, and safety-verified inter-facility redistribution.

## Approach and Logic
- **Deterministic Core + Read-Only AI:** All demand forecasts, safety stocks (`SS`), reorder points (`ROP`), days of inventory (`DOI`), FEFO waste projections, redistribution matches, and procurement quantities are computed deterministically with Pandas and NumPy. Gemini (`google-genai`) only explains pre-computed JSON DTOs and never invents quantities or mutates state.
- **Missing-Data-Aware Forecasting:** Distinguishes actual `0`-consumption days from missing/unreported dates (never auto-filling gaps as `0`), detects demand spikes and erratic/conflicting regimes, and reports explicit `forecast_confidence` (`none`, `low`, `medium`, `high`).
- **Safety-First Redistribution:** Enforces aggregate donor safety floors (`max(SS, ROP)` across all unexpired batches), cold-chain compatibility, Haversine distance limits (`350 km` cold-chain / `600 km` ambient), transit + receiving inspection time, and post-transit shelf-life minimums (`>= 7 days`).
- **Zero Double-Counting & Immutability:** Tracks `reserved_quantity`, `committed_inbound_transfers`, `open_po_qty`, off-site `custody_events`, and `quarantined_inventory` inside atomic `BEGIN IMMEDIATE` SQLite transactions, protected by `BEFORE UPDATE`/`BEFORE DELETE` append-only triggers and scoped `(idempotency_key, endpoint, actor)` keys.

## How the Solution Works
1. **Predictive Stockout Intelligence:** Evaluates trailing 60-day observed consumption to compute EWMA demand, spike flags, `SS`, `ROP`, and `DOI`.
2. **Medicine Expiry Intelligence:** Runs FEFO batch consumption simulation to bucket stock (`expired`, `0-30d`, `31-60d`, `61-90d`, `>90d`) and quantify value at risk.
3. **Smart Resource Redistribution:** Matches surplus batches to deficit facilities without breaching donor safety floors, and tracks shipments across `proposed -> approved -> in_transit -> completed` (or `failed_delivery -> return_in_transit -> returned_to_origin -> restocked/quarantined`).
4. **Intelligent Procurement Planning:** Computes `NetPosition = usable_on_hand + committed_inbound_transfers + open_po_qty - projected_expiry_waste` and recommends POs when `NetPosition <= ROP`.
5. **AI Decision Intelligence:** Generates grounded module explanations and executive briefs with a deterministic template fallback when `GEMINI_API_KEY` is absent or validation fails.

## Assumptions Made
- Road transit speed is modeled at `50 km/h` (8 hours/day) plus `0.5` day dispatch and `1.0` day receiving inspection before recipient dispensing.
- Missing daily consumption rows represent unreported days rather than zero dispensing; explicit `0` rows represent observed zero consumption.
- Cloud Run runs in `ephemeral_seeded_demo` mode (`max-instances=1`), resetting SQLite to the deterministic baseline (`seed_data.py`, RNG seed `42`) on container restart. Production deployments requiring permanent persistence should use Cloud SQL or GCS-backed Litestream.

## Stack
- **Frontend:** React 18, TypeScript, Tailwind CSS, Recharts, Vite
- **Backend:** Python 3.12, FastAPI, Pydantic v2, Pandas, NumPy
- **Database:** SQLite (`WAL` mode, foreign keys & append-only triggers enforced)
- **AI:** Google Gemini API (`google-genai`, strictly read-only with deterministic fallback)
- **Deployment:** Google Cloud Run (single multi-stage Docker container)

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
npm test -- --run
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
