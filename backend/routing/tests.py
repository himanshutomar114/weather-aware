import unittest
from datetime import datetime,timezone
from .engine import *
from .providers import decode_polyline,at_time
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
    def test_polyline(self):
        self.assertEqual(decode_polyline("BFoz5xJ67i1B1B7PzIhaxL7Y"),[[50.10228,8.69821],[50.10201,8.69567],[50.10063,8.6915],[50.09878,8.68752]])
    def test_forecast_units(self):
        series={"time":["2026-12-17T01:00"],"wind_speed_10m":[25],"rain":[25.4],"snowfall":[2.54]}
        self.assertEqual(at_time(series,"2026-12-17T01:05:00+00:00"),{"wind":25,"rain":1,"snow":1})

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
        def fixture(points):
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
