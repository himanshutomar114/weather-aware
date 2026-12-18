from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from datetime import datetime,timedelta,timezone
from .engine import classify,sample_sections,summarize,recommend
from .providers import truck_routes,fetch_forecasts,point_key,at_time,ProviderError
import json,os

def cors(request,response):
    allowed=[o.strip().rstrip("/") for o in os.environ.get("CORS_ALLOWED_ORIGINS","http://localhost:5173,http://127.0.0.1:5173").split(",") if o.strip()]
    origin=request.headers.get("Origin")
    if origin and origin.rstrip("/") in allowed:
        response["Access-Control-Allow-Origin"]=origin
        response["Vary"]="Origin"
        response["Access-Control-Allow-Methods"]="POST, GET, OPTIONS"
        response["Access-Control-Allow-Headers"]="Content-Type"
    return response

def health(request):return cors(request,JsonResponse({"status":"ok","liveConfigured":bool(os.environ.get("TOMTOM_API_KEY"))}))

@csrf_exempt
def analyze(request):
    # Stateless, read-only API; no cookies or user auth.
    def reply(value,status=200):return cors(request,JsonResponse(value,status=status))
    if request.method=="OPTIONS":return reply({})
    if request.method!="POST":return reply({"error":"POST required"},405)
    try:
        if len(request.body)>8192:raise ValueError("Request too large")
        form=json.loads(request.body)
        origin=str(form["origin"]).strip();destination=str(form["destination"]).strip()
        departure=datetime.fromisoformat(form["departure"].replace("Z","+00:00"))
        if not departure.tzinfo:raise ValueError("Departure must contain a timezone offset.")
        now=datetime.now(timezone.utc)
        if not now-timedelta(hours=1)<=departure<=now+timedelta(days=13):raise ValueError("Choose a departure within the next 13 days.")
        load=float(form["load"]);interval=int(form["interval"])
        if not origin or not destination or origin==destination or max(len(origin),len(destination))>150:raise ValueError("Enter distinct origin and destination.")
        if not 0<=load<=100000 or interval not in (10,25,50):raise ValueError("Choose a valid load and checkpoint interval.")
        routes=[];grid={}
        for r in truck_routes(origin,destination,departure):
            path,points,distance,duration=sample_sections(r["sections"],interval,departure)
            _,coarse,_,_=sample_sections(r["sections"],max(120,distance/15),departure)
            for p in coarse:
                for offset in (-.35,0,.35):
                    lat=round(p["lat"]+offset,1);lon=round(p["lon"],1)
                    if -89<lat<89 and -180<=lon<=180:grid[(lat,lon)]={"lat":lat,"lon":lon}
            if len(path)>1200:
                step=max(2,len(path)//1000)
                path=path[::step]+([path[-1]] if (len(path)-1)%step else [])
            routes.append(dict(id=r["id"],name=r["name"],via=r["via"],path=path,checkpoints=points,distance=distance,duration=duration))
        last_eta=max((datetime.fromisoformat(p["eta"]) for r in routes for p in r["checkpoints"]),default=departure)
        horizon=max(last_eta,departure+timedelta(hours=48))
        forecast_days=max(3,min(16,(horizon.astimezone(timezone.utc).date()-now.date()).days+2))
        forecasts=fetch_forecasts([p for r in routes for p in r["checkpoints"]]+list(grid.values()),forecast_days=forecast_days)
        def weather(p,t):
            w=at_time(forecasts.get(point_key(p["lat"],p["lon"]),{}),t)
            return dict(w,risk=int(classify(w["wind"],w["rain"],w["snow"],load)))
        for r in routes:
            for p in r["checkpoints"]:p.update(weather(p,p["eta"]))
        routes=[summarize(r) for r in routes]
        # Slider anchored to departure time; whole corridor uses the same forecast hour.
        corridor=[dict(p,hours=[weather(p,departure+timedelta(hours=h)) for h in range(49)]) for p in grid.values()]
        warnings=["Truck routing uses general truck restrictions; actual vehicle dimensions, gross weight and axle limits are not supplied. Forecast and route risk are estimates."]
        if len(routes)<3:warnings.append("TomTom returned fewer than three distinct alternatives; all available routes are shown.")
        if any(r["riskMiles"][5]>0 for r in routes):warnings.append("Some forecasts are unavailable. Affected routes are excluded from recommendation.")
        return reply(dict(routes=routes,recommendedId=recommend(routes),corridor=corridor,forecastStart=departure.isoformat(),mode="live",warnings=warnings))
    except (ValueError,KeyError,TypeError,AttributeError,OverflowError) as exc:return reply({"error":str(exc) or "Invalid trip input"},400)
    except ProviderError as exc:return reply({"error":str(exc)},502)
    except Exception:return reply({"error":"Unexpected server error analyzing routes."},500)
