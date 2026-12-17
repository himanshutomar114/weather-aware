"""Pure route sampling, risk and recommendation functions. Units: miles, mph, inches/hour, lb."""
from math import radians,sin,cos,asin,sqrt,isfinite
from datetime import timedelta
from enum import IntEnum
class Risk(IntEnum):
    LOW=0; MODERATE=1; HIGH=2; SEVERE=3; NO_TRAVEL=4; UNKNOWN=5

def classify(wind,rain,snow,load):
    if not all(isinstance(v,(int,float)) and isfinite(v) and v>=0 for v in (wind,rain,snow)):
        return Risk.UNKNOWN
    w=4 if wind>=55 or wind>=45 and load>30000 else 3 if wind>=45 or wind>=35 and load>40000 else 2 if wind>=35 else 1 if wind>=25 else 0
    r=4 if rain>1 else 3 if rain>=.5 else 2 if rain>=.25 else 1 if rain>=.1 else 0
    s=4 if snow>3 else 3 if snow>=2 else 2 if snow>=1 else 1 if snow>=.5 else 0
    return Risk(max(w,r,s))

def miles(a,b):
    d=sin(radians(b[0]-a[0])/2)**2+cos(radians(a[0]))*cos(radians(b[0]))*sin(radians(b[1]-a[1])/2)**2
    return 3958.76*2*asin(sqrt(min(1,d)))

def sample_sections(sections, interval, departure):
    # Each API section carries the provider's authoritative length and travel duration.
    lengths=[]; duration=0; total=0; path=[]
    for section in sections:
        coords=section["path"]
        if len(coords)<2: raise ValueError("Invalid route geometry")
        cum=[0.]
        for a,b in zip(coords,coords[1:]): cum.append(cum[-1]+miles(a,b))
        if cum[-1]<=0 or section["distance"]<=0: continue
        lengths.append((total,duration,section,cum))
        total+=section["distance"]; duration+=section["duration"]
        path.extend(coords[1:] if path and path[-1]==coords[0] else coords)
    if not lengths or total<=0: raise ValueError("Empty route geometry")
    if total>3400: raise ValueError("Trips over 3,400 miles are not supported in a single analysis")
    targets=[i*interval for i in range(int(total//interval)+1) if i*interval<total]+[total]
    result=[]; j=0; k=1
    for d in targets:
        while j<len(lengths)-1 and d>lengths[j][0]+lengths[j][2]["distance"]:
            j+=1;k=1
        start,elapsed,section,cum=lengths[j]; fraction=min(1,(d-start)/section["distance"]); geometry_distance=fraction*cum[-1]
        while k<len(cum)-1 and cum[k]<geometry_distance:k+=1
        f=(geometry_distance-cum[k-1])/(cum[k]-cum[k-1] or 1)
        a,b=section["path"][k-1:k+1];lat=a[0]+f*(b[0]-a[0]);lon=a[1]+f*(b[1]-a[1])
        result.append({"lat":lat,"lon":lon,"mile":d,"eta":(departure+timedelta(seconds=elapsed+fraction*section["duration"])).isoformat()})
    return path,result,total,duration

def summarize(route):
    counts=[0.]*6; checkpoints=route["checkpoints"]
    for a,b in zip(checkpoints,checkpoints[1:]):
        counts[max(a["risk"],b["risk"])]+=b["mile"]-a["mile"]
    return dict(route,riskMiles=counts,averageRisk=None if counts[5] else sum(i*d for i,d in enumerate(counts[:5]))/route["distance"],blocked=any(c["risk"]>=4 for c in checkpoints))

def recommend(routes):
    eligible=[r for r in routes if not r["blocked"] and r["averageRisk"] is not None]
    return min(eligible,key=lambda r:(r["riskMiles"][3],r["riskMiles"][2],r["averageRisk"],r["duration"]))["id"] if eligible else None
