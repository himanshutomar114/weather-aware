"""HERE routing/geocoding and Open-Meteo hourly forecast adapters."""
from urllib.parse import urlencode
from urllib.request import urlopen
from urllib.error import URLError,HTTPError
from datetime import datetime,timezone
from concurrent.futures import ThreadPoolExecutor
import json,os,hashlib
from django.core.cache import cache

class ProviderError(Exception): pass

def get_json(url,params,ttl=900):
    query=url+"?"+urlencode(params)
    key="api:"+hashlib.sha256(query.encode()).hexdigest()
    hit=cache.get(key)
    if hit is not None:return hit
    try:
        with urlopen(query,timeout=18) as response: data=json.load(response)
    except (URLError,TimeoutError,ValueError) as exc:
        raise ProviderError("A routing or weather provider was unavailable. Try again later.") from exc
    if isinstance(data,dict) and data.get("error"): raise ProviderError("A forecast provider rejected the request.")
    cache.set(key,data,ttl)
    return data

def here_key():
    key=os.environ.get("HERE_API_KEY")
    if not key:raise ProviderError("Set HERE_API_KEY on the Django server to enable live truck routing.")
    return key

def geocode(place):
    data=get_json("https://geocode.search.hereapi.com/v1/geocode",{"q":place,"limit":1,"apiKey":here_key()},86400)
    if not data.get("items"):raise ValueError("Location not found: "+place)
    p=data["items"][0]["position"]
    return f'{p["lat"]},{p["lng"]}'

ALPHABET="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
def decode_polyline(encoded):
    # HERE Flexible Polyline v1: varints, zigzag deltas, optional third dimension.
    def numbers():
        value=shift=0
        for ch in encoded:
            n=ALPHABET.index(ch);value|=(n&31)<<shift
            if n&32:shift+=5
            else:yield value;value=shift=0
        if shift:raise ValueError("Invalid polyline")
    def signed(v):return -(v//2)-1 if v&1 else v//2
    vals=iter(numbers())
    if next(vals)!=1:raise ValueError("Unsupported polyline")
    header=next(vals);scale=10**(header&15);third=(header>>4)&7
    lat=lon=0;coords=[]
    for v in vals:
        lat+=signed(v);lon+=signed(next(vals))
        if third:next(vals)
        coords.append([lat/scale,lon/scale])
    return coords

def truck_routes(origin,destination,departure):
    data=get_json("https://router.hereapi.com/v8/routes",{"transportMode":"truck","routingMode":"fast","origin":geocode(origin),"destination":geocode(destination),"departureTime":departure.isoformat(),"alternatives":2,"return":"polyline,summary","apiKey":here_key()},300)
    routes=[]
    for i,r in enumerate(data.get("routes",[])[:3]):
        sections=[]
        for s in r["sections"]:
            sections.append({"path":decode_polyline(s["polyline"]),"distance":s["summary"]["length"]/1609.344,"duration":s["summary"]["duration"]})
        routes.append({"id":f"r{i+1}","name":f"Route {i+1}","via":"HERE truck routing","sections":sections})
    if not routes:raise ProviderError("No truck routes were returned for this trip.")
    return routes

def point_key(lat,lon):return (round(lat,3),round(lon,3))
def fetch_forecasts(points):
    keys=list(dict.fromkeys(point_key(p["lat"],p["lon"]) for p in points))
    def batch(coords):
        data=get_json("https://api.open-meteo.com/v1/forecast",{"latitude":",".join(str(x[0]) for x in coords),"longitude":",".join(str(x[1]) for x in coords),"hourly":"wind_speed_10m,rain,snowfall","wind_speed_unit":"mph","timezone":"GMT","forecast_days":16},900)
        records=data if isinstance(data,list) else [data]
        if len(records)!=len(coords):raise ProviderError("Forecast provider returned incomplete data.")
        return {key:rec.get("hourly",{}) for key,rec in zip(coords,records)}
    result={}
    with ThreadPoolExecutor(max_workers=4) as executor:
        for values in executor.map(batch,[keys[i:i+35] for i in range(0,len(keys),35)]): result.update(values)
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
