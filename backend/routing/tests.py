import unittest,os
from datetime import datetime,timezone,timedelta
from unittest.mock import patch
from .engine import *
from .providers import geocode,truck_routes,fetch_forecasts,parse_met_no,at_time,ProviderError
class EngineTests(unittest.TestCase):
    def test_thresholds(self):
        for wind,load,expected in [(24.99,0,0),(25,0,1),(35,40000,2),(35,40001,3),(45,30000,3),(45,30001,4),(55,0,4)]:
            self.assertEqual(classify(wind,0,0,load),expected)
        for rain,expected in [(.099,0),(.1,1),(.25,2),(.5,3),(1,3),(1.01,4)]:self.assertEqual(classify(0,rain,0,0),expected)
        for snow,expected in [(.49,0),(.5,1),(1,2),(2,3),(3,3),(3.01,4)]:self.assertEqual(classify(0,0,snow,0),expected)
        self.assertEqual(classify(None,0,0,0),Risk.UNKNOWN)
    def test_sampling(self):
        dep=datetime(2026,12,17,tzinfo=timezone.utc)
        path,points,total,duration=sample_sections([{"path":[[40,-90],[40,-89]],"distance":53,"duration":3600}],25,dep)
        self.assertEqual([p["mile"] for p in points],[0,25,50,53])
        self.assertAlmostEqual(points[-1]["lon"],-89)
        self.assertEqual(points[-1]["eta"],"2026-12-17T01:00:00+00:00")
        for p,r in zip(points,[0,1,3,2]):p["risk"]=r
        route=summarize(dict(id="a",checkpoints=points,distance=total,duration=duration))
        self.assertAlmostEqual(sum(route["riskMiles"]),53)
        self.assertEqual(route["riskMiles"][3],28)
    def test_priority(self):
        def r(id,s,h,a,d,b=False):return dict(id=id,riskMiles=[0,0,h,s,0,0],averageRisk=a,duration=d,blocked=b)
        self.assertEqual(recommend([r("a",1,0,0,1),r("b",0,50,2,4),r("c",0,0,0,1,True)]),"b")
        self.assertIsNone(recommend([r("c",0,0,0,1,True)]))
    @patch.dict(os.environ,{"TOMTOM_API_KEY":"test-key"},clear=False)
    @patch("routing.providers.get_json")
    def test_tomtom_adapters(self,mock_get):
        dep=datetime.now(timezone.utc).replace(microsecond=0)+timedelta(hours=2)
        mock_get.side_effect=[
            {"results":[{"position":{"lat":41.88,"lon":-87.63}}]},
            {"results":[{"position":{"lat":39.74,"lon":-104.99}}]},
            {"routes":[{"legs":[{"summary":{"lengthInMeters":160934.4,"travelTimeInSeconds":5400},"points":[{"latitude":41.88,"longitude":-87.63},{"latitude":39.74,"longitude":-104.99}]}]}]},
        ]
        routes=truck_routes("Chicago, IL","Denver, CO",dep)
        self.assertEqual(len(routes),1)
        self.assertEqual(routes[0]["via"],"TomTom truck routing")
        self.assertAlmostEqual(routes[0]["sections"][0]["distance"],100.0)
        self.assertEqual(routes[0]["sections"][0]["duration"],5400)
        self.assertEqual(routes[0]["sections"][0]["path"],[[41.88,-87.63],[39.74,-104.99]])
        route_call=mock_get.call_args_list[2]
        self.assertIn("41.88,-87.63:39.74,-104.99",route_call[0][0])
        self.assertEqual(route_call[0][1]["travelMode"],"truck")
        self.assertEqual(route_call[0][1]["maxAlternatives"],2)
        self.assertEqual(route_call[0][1]["departAt"],dep.strftime("%Y-%m-%dT%H:%M:%SZ"))
    @patch.dict(os.environ,{"TOMTOM_API_KEY":""},clear=False)
    def test_missing_tomtom_key(self):
        with self.assertRaises(ProviderError):
            geocode("Chicago, IL")
    def test_forecast_units(self):
        series={"time":["2026-12-17T01:00"],"wind_speed_10m":[25],"rain":[25.4],"snowfall":[2.54]}
        self.assertEqual(at_time(series,"2026-12-17T01:05:00+00:00"),{"wind":25,"rain":1,"snow":1})
    def test_met_no_parser_and_fallback(self):
        sample={"properties":{"timeseries":[
            {"time":"2026-12-19T01:00:00Z","data":{"instant":{"details":{"wind_speed":11.176,"air_temperature":-2.0}},"next_1_hours":{"summary":{"symbol_code":"snow"},"details":{"precipitation_amount":2.54}}}},
            {"time":"2026-12-22T00:00:00Z","data":{"instant":{"details":{"wind_speed":4.4704,"air_temperature":10.0}},"next_6_hours":{"summary":{"symbol_code":"lightrain"},"details":{"precipitation_amount":6.0}}}},
        ]}}
        parsed=parse_met_no(sample)
        w1=at_time(parsed,"2026-12-19T01:00:00+00:00")
        self.assertAlmostEqual(w1["wind"],25.0,places=2)
        self.assertEqual(w1["rain"],0.0)
        self.assertAlmostEqual(w1["snow"],1.0,places=2)
        w6=at_time(parsed,"2026-12-22T03:00:00+00:00")
        self.assertAlmostEqual(w6["wind"],10.0,places=2)
        self.assertAlmostEqual(w6["rain"],1.0/25.4,places=4)
        self.assertEqual(w6["snow"],0.0)
        from django.core.cache import cache
        cache.clear()
        def side_effect(url,params,ttl=900,provider="Provider",headers=None):
            if "open-meteo" in url:raise ProviderError("Open-Meteo rate limit exceeded (HTTP 429).")
            return sample
        with patch("routing.providers.get_json",side_effect=side_effect):
            res=fetch_forecasts([{"lat":41.88,"lon":-87.63}],forecast_days=5)
        self.assertAlmostEqual(at_time(res[(42.0,-87.75)],"2026-12-19T01:00:00+00:00")["wind"],25.0,places=2)

from django.test import SimpleTestCase
from unittest.mock import patch
import json
from .providers import point_key
from datetime import timedelta

class ApiTests(SimpleTestCase):
    @patch("routing.views.fetch_forecasts")
    @patch("routing.views.truck_routes")
    def test_analyze_contract(self, routes, weather):
        dep=datetime.now(timezone.utc).replace(minute=0,second=0,microsecond=0)+timedelta(hours=2)
        routes.return_value=[{"id":f"r{i}","name":f"Route {i}","via":"fixture","sections":[{"path":[[40+i*.05,-90],[40+i*.05,-89.5]],"distance":30,"duration":3600}]} for i in range(1,4)]
        dates=[(dep+timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(49)]
        def fixture(points,**_):
            return {point_key(p["lat"],p["lon"]):{"time":dates,"wind_speed_10m":[20]*49,"rain":[0]*49,"snowfall":[0]*49} for p in points}
        weather.side_effect=fixture
        response=self.client.post("/api/routes/analyze/",data=json.dumps({"origin":"Chicago","destination":"Denver","departure":dep.isoformat(),"load":35000,"interval":25}),content_type="application/json")
        self.assertEqual(response.status_code,200,response.content)
        data=response.json()
        self.assertEqual(len(data["routes"]),3)
        self.assertEqual(data["recommendedId"],"r1")
        self.assertEqual(len(data["corridor"][0]["hours"]),49)
        self.assertEqual(data["routes"][0]["riskMiles"][0],30)
    def test_bad_request(self):
        response=self.client.post("/api/routes/analyze/",data="{}",content_type="application/json")
        self.assertEqual(response.status_code,400)
        self.assertEqual(self.client.get("/api/health/").status_code,200)
