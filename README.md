# RouteGuard — Weather-Aware Truck Routing

React + Django implementation of the Spotter AI full-stack assessment. The application compares up to three truck routes using forecast weather at estimated checkpoint arrival times, the specified load thresholds, and lexicographic route recommendation. It includes an interactive map, comparison cards, route summaries, checkpoint inspection, 49 hourly heatmap frames and an offline demo.

## Run locally

Prerequisites: Node.js 20+ and Python 3.11+. Clone or extract this repository.

```sh
npm ci
npm run dev
```

Open http://localhost:5173. Demo mode works without dependencies on routing/weather providers. Three named example trips use illustrative waypoint geometry and synthetic weather; **demo values are not real navigation or forecasts**.

To enable real truck routing, run Django in a second terminal:

```sh
cd backend
python -m venv .venv
source .venv/bin/activate # Windows: .venv\Scripts\activate
pip install -r requirements.txt
export TOMTOM_API_KEY=your_tomtom_key
export DJANGO_SECRET_KEY=your_random_secret
export DJANGO_DEBUG=1
python manage.py runserver 127.0.0.1:8000
```

The Vite dev server proxies /api to port 8000. In the UI, open **Data source**, select **Live Django API**, leave the base URL empty, apply settings and analyze. The API key is only used on the server. For Windows, set environment variables using PowerShell or cmd rather than export.

## Configuration and deployment

| Variable | Usage |
|---|---|
| TOMTOM_API_KEY | Required for live TomTom geocoding and truck routing |
| OPEN_METEO_API_KEY | Optional commercial Open-Meteo key (falls back to MET Norway on 429) |
| DJANGO_SECRET_KEY | Strong secret for production |
| DJANGO_DEBUG | 0 in production |
| ALLOWED_HOSTS | Comma-separated Django hostnames |
| CORS_ALLOWED_ORIGINS | Exact comma-separated frontend origins, including https scheme |
| VITE_API_BASE | Optional backend origin baked into frontend on build |

- Frontend: `npm ci && npm run build` → deploy dist/ to a static host.
- Backend: deploy backend/ to a Python-capable host such as Render, using build command `pip install -r requirements.txt` and start command `gunicorn routeguard.wsgi:application --workers 2 --threads 4 --timeout 120 --bind 0.0.0.0:$PORT`. Set the environment variables above; permit the exact deployed frontend origin in CORS. The supplied render.yaml is an optional deployment blueprint.
- Hosted static preview is **demo mode** unless a separately hosted Django API is configured; the static host cannot execute Python. Do not put TomTom API keys into frontend code.
- The demo basemap bundles simplified US Census state boundaries and selected city labels; live mode requests OpenStreetMap tiles. Production-scale map use needs a suitable tile provider and quota/usage compliance.
- The live API is stateless and read-only. Before exposing it on the public internet, enforce request rate limits at the reverse proxy or gateway and monitor provider usage.

## API contract

`GET /api/health/` reports whether a TomTom key is configured.

`POST /api/routes/analyze/` JSON:

```json
{"origin":"Chicago, IL","destination":"Denver, CO","departure":"2026-12-17T14:00:00Z","load":35000,"interval":25}
```

Returns `routes` with path [lat, lon] arrays, distance in miles, duration in seconds, ETA checkpoints and wind/rain/snow values, `riskMiles` ordered Low through Unknown, `averageRisk`, and `blocked`; `recommendedId`; `corridor` grid nodes with 49 hourly weather/risk samples; `forecastStart`; `mode`; and `warnings`. Error responses have an error message and 400/405/502 status.

## Implementation

- **Routing:** TomTom Search Geocoding v2 plus Routing v1 (`calculateRoute`), `travelMode=truck`, `routeType=fastest`, `maxAlternatives=2`. Uses API leg `points` coordinates and `summary` distance/duration. TomTom may return fewer distinct routes; never duplicate routes to make up the requested count.
- **Sampling:** use haversine cumulative segment distance to interpolate the exact interval in each route section, scaled to provider section mileage. Include origin/destination and the final partial segment. ETA interpolates section duration by fraction traveled, not traffic spans or mandated rest breaks.
- **Weather:** Open-Meteo hourly wind (mph), rain (mm → inches), snowfall depth (cm → inches), with automatic fallback to MET Norway Locationforecast 2.0 (CC BY 4.0) if Open-Meteo hits rate limits or is unavailable (and optional `OPEN_METEO_API_KEY` support for customer-api.open-meteo.com). At each checkpoint select the nearest forecast hour in UTC. Batch up to 100 uncached locations per request, dedupe 0.25° rounded coordinates, cache provider responses and per-location forecasts for 5–30 min (geocodes 24h). Corridor samples use coarser intervals with lateral offsets to limit provider calls. Slider uses already-fetched forecasts, never sends a request per movement.
- **Risk:** 0–4 as specified; max of weather conditions; overlapping rain/snow boundaries assigned to higher risk except strict No Travel cutoffs. Strict load escalation above 30,000/40,000 lb. Unknown risk (5) for missing forecasts. Each interval is classified conservatively using the worse of its endpoints. Average is distance-weighted. No Travel and Unknown routes are excluded.
- **Recommendation:** minimum tuple (Severe miles, High miles, average risk, duration). If none is eligible, return null rather than suggesting an unsafe route.
- **Map:** Leaflet renders distinct route paths, weather-risk checkpoint circles and corridor heat overlay. Heatmap shows selected forecast time, while checkpoint risks are based on ETA. Heat overlay is a smoothed qualitative sampled visualization, not a meteorological interpolation product.

## Tests

```sh
npm test
npm run build
cd backend
python manage.py check
python manage.py test routing -v 2
```

Tests cover thresholds, load escalation, missing forecasts, endpoints and mileage conservation, lexicographic priority, TomTom route/geocoding adapter parsing and forecast unit conversion. Provider adapters can be exercised in live mode after adding a valid key. No live provider credentials included.

## Limitations / safety

- The provided load is **cargo load**, not vehicle gross mass, so it only changes the assessment risk rules; vehicle size/axle restrictions are not modeled. TomTom applies general truck access restrictions.
- No Travel is a safety exclusion and missing forecasts are not treated as safe. Thresholds are the assessment's simplified rules, not official driving safety guidance.
- Supports trips up to 3,400 mi and departures within 13 days of current time, constrained by weather forecast horizon and request size.
- Demo path distances are illustrative; sample forecast evolves relative to trip departure and is deterministic, not historical or live.
- ETA uses constant speed per API section. Forecast risk does not model gusts, ice, visibility, traffic incidents, driver hours, road closures or weather alerts.
- Real API calls require an API key, reachable services and appropriate provider terms/quotas. No live end-to-end provider test was possible without a key.

## Walkthrough outline (5–10 minutes)

1. Explain assessment goals and why risk outranks travel time.
2. Analyze a sample trip at 25 miles, compare all route cards and select the recommended route.
3. Click a checkpoint and describe ETA-matched forecast, risk and mileage.
4. Play the 0–48h heat slider, toggle the map layers; change load and spacing, reanalyze.
5. Explain React components, Django endpoints, provider adapters, caching and unit tests.
6. Demonstrate live mode with your configured backend, then discuss limitations and safety assumptions.

## Provider docs

- TomTom Routing API v1: https://developer.tomtom.com/routing-api/documentation
- TomTom Search / Geocoding API v2: https://developer.tomtom.com/search-api/documentation
- Open-Meteo forecast: https://open-meteo.com/en/docs
- MET Norway Locationforecast 2.0: https://api.met.no/weatherapi/locationforecast/2.0/documentation
- Leaflet: https://leafletjs.com/
- US Atlas: https://github.com/topojson/us-atlas
# weather-aware
