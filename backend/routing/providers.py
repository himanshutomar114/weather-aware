"""TomTom routing/geocoding and Open-Meteo / MET Norway hourly forecast adapters."""
from urllib.parse import urlencode,quote
from urllib.request import Request,urlopen
from urllib.error import URLError,HTTPError
from http.client import HTTPException
from datetime import datetime,timezone,timedelta
from concurrent.futures import ThreadPoolExecutor
import gzip,hashlib,json,os,time
from django.core.cache import cache

MET_NO_UA="RouteGuard/1.0 (+https://github.com/himanshutomar114/weather-aware)"

class ProviderError(Exception): pass

def _error_detail(exc):
    try:
        raw=exc.read(4096)
        if exc.headers and "gzip" in exc.headers.get("Content-Encoding","").lower():
            raw=gzip.decompress(raw)
        body=json.loads(raw)
        if isinstance(body,dict):
            if body.get("reason"):return str(body["reason"])
            err=body.get("detailedError")
            if isinstance(err,dict):return str(err.get("code") or err.get("message") or "")
    except Exception:
        pass
    return ""

def get_json(url,params,ttl=900,provider="Provider",headers=None):
    query=url+"?"+urlencode(params)
    key="api:"+hashlib.sha256(query.encode()).hexdigest()
    hit=cache.get(key)
    if hit is not None:return hit
    req_headers={"Accept-Encoding":"gzip"}
    if headers:req_headers.update(headers)
    req=Request(query,headers=req_headers)
    data=None
    for attempt in range(2):
        try:
            with urlopen(req,timeout=25) as response:
                raw=response.read()
                if "gzip" in response.headers.get("Content-Encoding","").lower():
                    raw=gzip.decompress(raw)
                data=json.loads(raw)
            break
        except HTTPError as exc:
            detail=_error_detail(exc)
            if exc.code in (401,403):
                raise ProviderError(f"{provider} rejected the API key or quota (HTTP {exc.code}).") from exc
            if exc.code in (429,502,503,504) and attempt<1:
                if exc.code==429 and any(w in detail.lower() for w in ("hourly","daily","monthly")):
                    raise ProviderError(f"{provider} rate limit exceeded (HTTP 429: {detail}).") from exc
                retry_after=exc.headers.get("Retry-After") if exc.headers else None
                try:wait=float(retry_after) if retry_after else 2.0
                except ValueError:wait=2.0
                time.sleep(min(max(wait,1.0),15.0))
                continue
            if exc.code==429:
                suffix=f": {detail}" if detail else ""
                raise ProviderError(f"{provider} rate limit exceeded (HTTP 429{suffix}). Please wait a moment and try again.") from exc
            suffix=f": {detail}" if detail else ""
            raise ProviderError(f"{provider} returned HTTP {exc.code}{suffix}.") from exc
        except (URLError,HTTPException,OSError,TimeoutError,ValueError) as exc:
            if attempt<1:
                time.sleep(1)
                continue
            raise ProviderError(f"{provider} connection failed ({type(exc).__name__}). Try again shortly.") from exc
    if isinstance(data,dict) and (data.get("error") or data.get("detailedError")):
        msg=data.get("reason") or (data.get("detailedError") or {}).get("message") or "request rejected"
        raise ProviderError(f"{provider} error: {msg}")
    cache.set(key,data,ttl)
    return data

def tomtom_key():
    key=os.environ.get("TOMTOM_API_KEY")
    if not key:raise ProviderError("Set TOMTOM_API_KEY on the Django server to enable live truck routing.")
    return key

def geocode(place):
    data=get_json(f"https://api.tomtom.com/search/2/geocode/{quote(place,safe='')}.json",{"key":tomtom_key(),"limit":1},86400,provider="TomTom")
    if not data.get("results"):raise ValueError("Location not found: "+place)
    p=data["results"][0]["position"]
    return f'{p["lat"]},{p["lon"]}'

def truck_routes(origin,destination,departure):
    orig=geocode(origin)
    dest=geocode(destination)
    now=datetime.now(timezone.utc)
    depart_at="now" if departure<=now+timedelta(minutes=2) else departure.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    route_url=f"https://api.tomtom.com/routing/1/calculateRoute/{orig}:{dest}/json"
    params={"key":tomtom_key(),"travelMode":"truck","routeType":"fastest","traffic":"true","maxAlternatives":2,"departAt":depart_at}
    try:
        data=get_json(route_url,params,300,provider="TomTom")
    except ProviderError as exc:
        msg=str(exc)
        if "NO_ROUTE_FOUND" in msg:
            raise ValueError(f'No drivable truck route was found between "{origin}" and "{destination}". Check spelling or include city and state/country (e.g. "New York, NY").') from exc
        if "401" in msg or "403" in msg or "429" in msg:
            raise
        try:
            data=get_json(route_url,{**params,"traffic":"false","maxAlternatives":1},300,provider="TomTom")
        except ProviderError as fallback_exc:
            if "NO_ROUTE_FOUND" in str(fallback_exc):
                raise ValueError(f'No drivable truck route was found between "{origin}" and "{destination}". Check spelling or include city and state/country (e.g. "New York, NY").') from fallback_exc
            raise
    routes=[]
    for i,r in enumerate(data.get("routes",[])[:3]):
        sections=[]
        for leg in r.get("legs",[]):
            summary=leg.get("summary",{})
            points=[[p["latitude"],p["longitude"]] for p in leg.get("points",[])]
            sections.append({"path":points,"distance":summary["lengthInMeters"]/1609.344,"duration":summary["travelTimeInSeconds"]})
        if sections:
            routes.append({"id":f"r{i+1}","name":f"Route {i+1}","via":"TomTom truck routing","sections":sections})
    if not routes:raise ProviderError("No truck routes were returned for this trip.")
    return routes

def _split_precip(precip_mm,symbol,temp_c):
    if precip_mm is None:return (None,None)
    sym=(symbol or "").lower()
    if "snow" in sym:return (0.0,float(precip_mm))
    if "sleet" in sym:return (precip_mm*0.5,precip_mm*0.5)
    if precip_mm>0 and temp_c is not None and temp_c<=0.0 and "rain" not in sym:return (0.0,float(precip_mm))
    return (float(precip_mm),0.0)

def parse_met_no(data):
    times=[];winds=[];rains=[];snows=[];seen=set()
    for step in data.get("properties",{}).get("timeseries",[]):
        t_raw=step.get("time")
        if not t_raw:continue
        dt=datetime.fromisoformat(t_raw.replace("Z","+00:00")).astimezone(timezone.utc)
        details=step.get("data",{})
        inst=details.get("instant",{}).get("details",{})
        wind_ms=inst.get("wind_speed")
        wind_mph=None if wind_ms is None else wind_ms*2.236936
        temp_c=inst.get("air_temperature")
        n1=details.get("next_1_hours");n6=details.get("next_6_hours")
        if n1:
            precip=n1.get("details",{}).get("precipitation_amount",0.0)
            sym=n1.get("summary",{}).get("symbol_code","")
            rain,snow=_split_precip(precip,sym,temp_c)
            hours_list=[(dt,rain,snow)]
        elif n6:
            precip=n6.get("details",{}).get("precipitation_amount",0.0)
            precip_hr=None if precip is None else precip/6.0
            sym=n6.get("summary",{}).get("symbol_code","")
            rain,snow=_split_precip(precip_hr,sym,temp_c)
            hours_list=[(dt+timedelta(hours=h),rain,snow) for h in range(6)]
        else:
            hours_list=[(dt,0.0,0.0)]
        for h_dt,rain,snow in hours_list:
            key=h_dt.strftime("%Y-%m-%dT%H:%M")
            if key in seen:continue
            seen.add(key);times.append(key);winds.append(wind_mph);rains.append(rain);snows.append(snow)
    return {"time":times,"wind_speed_10m":winds,"rain":rains,"snowfall":snows}

def _fetch_met_no(missing,forecast_days):
    cells=list(dict.fromkeys((round(lat*2)/2,round(lon*2)/2) for lat,lon in missing))
    def one(cell):
        ck=f"metno:{cell[0]}:{cell[1]}"
        hit=cache.get(ck)
        if hit is not None:return cell,hit,None
        try:
            data=get_json("https://api.met.no/weatherapi/locationforecast/2.0/compact",{"lat":cell[0],"lon":cell[1]},1800,provider="MET Norway",headers={"User-Agent":MET_NO_UA})
            series=parse_met_no(data)
            cache.set(ck,series,1800)
            return cell,series,None
        except ProviderError as exc:
            return cell,{},exc
    cell_data={};ok=0;last_err=None
    with ThreadPoolExecutor(max_workers=10) as executor:
        for cell,series,err in executor.map(one,cells):
            cell_data[cell]=series
            if err is None:ok+=1
            else:last_err=err
    if ok==0 and last_err is not None:raise last_err
    out={}
    for key in missing:
        series=cell_data.get((round(key[0]*2)/2,round(key[1]*2)/2),{})
        if series:cache.set(f"fc:{forecast_days}:{key[0]}:{key[1]}",series,900)
        out[key]=series
    return out

def point_key(lat,lon):return (round(lat*4)/4,round(lon*4)/4)
def fetch_forecasts(points,forecast_days=16):
    keys=list(dict.fromkeys(point_key(p["lat"],p["lon"]) for p in points))
    result={};missing=[]
    for k in keys:
        hit=cache.get(f"fc:{forecast_days}:{k[0]}:{k[1]}")
        if hit is not None:result[k]=hit
        else:missing.append(k)
    if not missing:return result
    om_key=os.environ.get("OPEN_METEO_API_KEY")
    om_url="https://customer-api.open-meteo.com/v1/forecast" if om_key else "https://api.open-meteo.com/v1/forecast"
    def batch(coords):
        params={"latitude":",".join(str(x[0]) for x in coords),"longitude":",".join(str(x[1]) for x in coords),"hourly":"wind_speed_10m,rain,snowfall","wind_speed_unit":"mph","timezone":"GMT","forecast_days":forecast_days}
        if om_key:params["apikey"]=om_key
        data=get_json(om_url,params,900,provider="Open-Meteo")
        records=data if isinstance(data,list) else [data]
        if len(records)!=len(coords):raise ProviderError("Forecast provider returned incomplete data.")
        out={}
        for key,rec in zip(coords,records):
            hourly=rec.get("hourly",{})
            cache.set(f"fc:{forecast_days}:{key[0]}:{key[1]}",hourly,900)
            out[key]=hourly
        return out
    try:
        for i in range(0,len(missing),100):
            result.update(batch(missing[i:i+100]))
    except ProviderError:
        still_missing=[k for k in missing if k not in result]
        if still_missing:
            result.update(_fetch_met_no(still_missing,forecast_days))
    return result

def at_time(series,when):
    # Nearest hourly forecast. Open-Meteo rain mm and snow depth cm per hour.
    if isinstance(when,str):when=datetime.fromisoformat(when.replace("Z","+00:00"))
    utc=when.astimezone(timezone.utc)
    from datetime import timedelta
    hour=(utc+timedelta(minutes=30)).replace(minute=0,second=0,microsecond=0).strftime("%Y-%m-%dT%H:%M")
    try:
        i=series["time"].index(hour);wind=series["wind_speed_10m"][i];rain=series["rain"][i];snow=series["snowfall"][i]
        return {"wind":wind,"rain":None if rain is None else rain/25.4,"snow":None if snow is None else snow/2.54}
    except (KeyError,ValueError,IndexError,TypeError):return {"wind":None,"rain":None,"snow":None}
