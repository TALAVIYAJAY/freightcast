# FreightCast — Weather-Aware Truck Routing

Full-stack **React (Next.js 15 + TypeScript + MapLibre GL)** and **Django (DRF + PostgreSQL/SQLite)** application that helps truck drivers compare **3 route options** using ETA-synced weather sampling, load-weight wind rules, and an interactive **0–48 hour corridor heatmap**.

## Key Features
- **3-Route Generation:** Fetches route alternatives via OSRM with symmetric perpendicular midpoint fallback when fewer than 3 distinct highway corridors are returned.
- **ETA-Based Weather Sampling:** Samples checkpoints every **10 / 25 / 50 miles** along each route and evaluates forecast weather at the truck's estimated arrival time (Open-Meteo batched hourly API, cached in DB).
- **Deterministic Risk & Load Engine:**
  - **Wind (mph):** Low `<25` | Moderate `25–34` | High `35–44` | Severe `45–54` | No Travel `≥55`
  - **Rain (in/hr):** Low `<0.10` | Moderate `0.10–0.25` | High `0.25–0.50` | Severe `0.50–1.00` | No Travel `>1.00`
  - **Snow (in/hr):** Low `<0.5` | Moderate `0.5–1.0` | High `1.0–2.0` | Severe `2.0–3.0` | No Travel `>3.0`
  - **Load Overrides:** `≥55 mph` → No Travel (any load); `45–54 mph` + `>30,000 lb` → No Travel; `35–44 mph` + `>40,000 lb` → Severe.
- **Strict Recommendation Priority:** Fewest `No Travel` miles → fewest `Severe` miles → fewest `High` miles → lowest average risk → shortest travel time.
- **Smooth 0–48h Corridor Heatmap:** Pre-fetches the 48-hour corridor grid once so scrubbing or animating the slider runs purely client-side in WebGL (MapLibre GL) with zero API calls.
- **Optional Gemini Dispatch Briefing:** Concise 2–3 sentence safety advisory powered by Gemini when `GEMINI_API_KEY` is configured, with a deterministic rule-based fallback.
- **Persistent History & Caching:** Saves analyzed trips (`TripAnalysis`) and caches Open-Meteo grid cells (`WeatherCache`) in PostgreSQL (Neon on Vercel) or SQLite locally.

## Project Structure
```text
freightcast/
├── vercel.json                # Vercel Services: /api/* -> Django, /* -> Next.js
├── backend/
│   ├── freightcast/           # Django settings, urls, wsgi
│   ├── routing/
│   │   ├── models.py          # TripAnalysis, WeatherCache
│   │   ├── serializers.py
│   │   ├── views.py
│   │   ├── urls.py
│   │   ├── services/          # risk_engine, geo_service, route_service, weather_service, briefing_service
│   │   └── tests/             # Unit & API tests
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

### 3. Run Tests
```bash
cd backend
python manage.py test routing.tests
```

## Environment Variables
| Variable | Local Default | Vercel Production |
| :--- | :--- | :--- |
| `DATABASE_URL` | Empty (uses SQLite) | Auto-injected by Neon Postgres integration |
| `GEMINI_API_KEY` | Optional (fallback summary) | Optional free Gemini API key |
| `DJANGO_SECRET_KEY` | Dev fallback when `DEBUG=True` | Required random secret string |
| `DEBUG` | `True` | `False` |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1,.vercel.app` | `.vercel.app` |

## Deployment (Vercel + Neon DB)
1. Import this repository into Vercel (`vercel.json` routes `/api/*` to Django and `/*` to Next.js).
2. In **Storage**, create and attach a free **Neon Postgres** database (`DATABASE_URL` is auto-injected).
3. Add `DJANGO_SECRET_KEY`, `DEBUG=False`, `ALLOWED_HOSTS=.vercel.app`, and optional `GEMINI_API_KEY` in Environment Variables.
4. Run `python manage.py migrate` once against the Neon `DATABASE_URL`.
