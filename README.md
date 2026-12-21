# FreightCast — Weather-Aware Truck Routing

> **Live Demo:** https://freightcast.vercel.app

Full-stack **React (Next.js 15 + TypeScript + MapLibre GL)** and **Django (DRF + PostgreSQL/SQLite)** application that helps truck drivers compare **3 route options** using ETA-synced weather sampling, load-weight wind rules, and an interactive **0–48 hour corridor weather layer**.

## Key Features
- **3-Route Generation:** Fetches route alternatives via OSRM with symmetric perpendicular midpoint fallback when fewer than 3 distinct highway corridors are returned.
- **ETA-Based Weather Sampling:** Samples checkpoints every **10 / 25 / 50 miles** along each route and evaluates forecast weather at the truck's estimated arrival time (parallel batched Open-Meteo hourly API, cached in DB for 30 minutes).
- **Deterministic Risk & Load Engine:**
  - **Wind (mph):** Low `<25` | Moderate `25–34` | High `35–44` | Severe `45–54` | No Travel `≥55`
  - **Rain (in/hr):** Low `<0.10` | Moderate `0.10–0.25` | High `0.25–0.50` | Severe `0.50–1.00` | No Travel `>1.00`
  - **Snow (in/hr):** Low `<0.5` | Moderate `0.5–1.0` | High `1.0–2.0` | Severe `2.0–3.0` | No Travel `>3.0`
  - **Load Overrides:** `≥55 mph` → No Travel (any load); `45–54 mph` + `>30,000 lb` → No Travel; `35–44 mph` + `>40,000 lb` → Severe.
- **Strict Recommendation Priority:** Fewest `No Travel` miles → fewest `Severe` miles → fewest `High` miles → lowest average risk → shortest travel time.
- **Interactive Map & 0–48h Forecast Slider:**
  - Free zero-key ArcGIS **Dark / Street / Satellite** basemaps (labels rendered above the weather layer).
  - Risk-colored route segments, smart-sized checkpoints with hover preview + click popups, crisp `A`/`B` markers, and **Peak Hazard** summaries on each route card.
  - Pre-fetches the 49-hour corridor grid once so scrubbing or animating the **0–48h slider** runs purely client-side using a value-based weather wash (zero API calls while scrubbing) with `Risk / Wind / Rain / Snow` toggles.
- **Optional Gemini Dispatch Briefing:** Concise 2–3 sentence safety advisory powered by `gemini-3.1-flash-lite` (with fail-fast `gemini-3.5-flash-lite` backup and deterministic rule-based fallback; API key sent via `x-goog-api-key` header).
- **Persistent History & Validation:** Saves analyzed trips (`TripAnalysis`, upserting exact duplicates) and caches Open-Meteo grid cells (`WeatherCache`) in PostgreSQL (Neon on Vercel) or SQLite locally. Validates departure times (`-15m` to `+72h`).

## Project Structure
```text
freightcast/
├── vercel.json                # Vercel Services: /api/* -> Django, /* -> Next.js
├── backend/
│   ├── freightcast/           # Django settings, urls, wsgi
│   ├── routing/
│   │   ├── models.py          # TripAnalysis, WeatherCache
│   │   ├── db_init.py         # Serverless-safe idempotent schema bootstrap
│   │   ├── serializers.py
│   │   ├── views.py
│   │   ├── urls.py            # Supports optional trailing slashes
│   │   ├── services/          # risk_engine, geo_service, route_service, weather_service, briefing_service
│   │   └── tests/             # 13 unit & API tests
│   ├── run_tests.py           # Clean summary runner (Test | Description | Result)
│   └── requirements.txt
└── frontend/
    └── src/
        ├── app/               # Next.js App Router dashboard
        ├── components/        # RouteMap, RouteCard, SearchForm, ForecastSlider, BriefingCard
        ├── lib/               # Typed API client & formatting helpers
        └── types/             # TypeScript interfaces
```

## Local Setup

### 1. Backend (Django — `http://127.0.0.1:8000`)
```bash
cd backend
python -m venv venv
venv\Scripts\activate          # macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env           # optional: add GEMINI_API_KEY
python manage.py migrate
python manage.py runserver 8000
```

### 2. Frontend (Next.js — `http://localhost:3000`)
```bash
cd frontend
npm install
npm run dev
```

### 3. Run Tests (`13/13 passed`)
```bash
cd backend
python run_tests.py            # Clean summary table
# or: python manage.py test routing.tests -v 2
```

## Environment Variables
| Variable | Local Default | Vercel Production |
| :--- | :--- | :--- |
| `DATABASE_URL` | Empty (uses local SQLite) | Auto-injected by Neon Postgres integration |
| `GEMINI_API_KEY` | Optional (fallback summary) | Optional free Gemini API key |
| `DJANGO_SECRET_KEY` | Dev fallback when `DEBUG=True` | Required random secret string |
| `DEBUG` | `True` | `False` |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1,.vercel.app` | `.vercel.app` |

## Deployment (Vercel + Neon DB)
1. Import this repository into Vercel (`vercel.json` routes `/api/*` to Django and `/*` to Next.js).
2. In **Storage**, create and attach a free **Neon Postgres** database (`DATABASE_URL` is auto-injected).
3. Add `DJANGO_SECRET_KEY`, `DEBUG=False`, `ALLOWED_HOSTS=.vercel.app`, and optional `GEMINI_API_KEY` in Environment Variables.
4. Tables auto-initialize idempotently on first cold start via `routing/db_init.py` (or run `python manage.py migrate` manually).
