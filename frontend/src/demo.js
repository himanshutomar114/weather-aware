export const RISK=['Low','Moderate','High','Severe','No Travel','Unknown'];
export const COLORS=['#26966e','#e2b548','#e98237','#d94c4c','#8148a4','#87949d'];
export function risk(w,r,s,l){
  if(![w,r,s].every(Number.isFinite))return 5;
  return Math.max(w>=55?4:w>=45?(l>30000?4:3):w>=35?(l>40000?3:2):w>=25?1:0,r>1?4:r>=.5?3:r>=.25?2:r>=.1?1:0,s>3?4:s>=2?3:s>=1?2:s>=.5?1:0);
}
export function hav(a,b){const R=3958.76, rad=x=>x*Math.PI/180; const d= Math.sin(rad(b[0]-a[0])/2)**2+Math.cos(rad(a[0]))*Math.cos(rad(b[0]))*Math.sin(rad(b[1]-a[1])/2)**2;return R*2*Math.asin(Math.sqrt(Math.min(d,1)))}
export const PRESETS=[
 {origin:'Chicago, IL',destination:'Denver, CO',vias:['I-80 / I-76','I-70 via Kansas City','US-20 / I-25'],paths:[
 [[41.88,-87.63],[41.60,-88.08],[41.53,-90.58],[41.65,-93.61],[41.26,-95.94],[41.14,-96.22],[40.88,-98.34],[40.70,-99.08],[41.12,-101.72],[40.98,-102.27],[40.26,-103.8],[39.74,-104.99]],
 [[41.88,-87.63],[41.48,-88.2],[40.7,-89.6],[39.8,-89.65],[39.1,-94.58],[39.05,-95.67],[38.84,-97.61],[38.88,-99.34],[39.33,-101.71],[39.31,-102.85],[39.74,-104.99]],
 [[41.88,-87.63],[42.27,-89.09],[42.5,-90.66],[42.5,-92.45],[42.49,-96.4],[42.86,-97.3],[42.9,-100.55],[42.83,-103.0],[42.85,-104.0],[41.15,-104.81],[39.74,-104.99]]
 ]},
 {origin:'Atlanta, GA',destination:'Dallas, TX',vias:['I-20 via Birmingham','I-40 via Memphis','I-10 southern corridor'],paths:[
 [[33.75,-84.39],[33.5,-86.8],[33.2,-87.56],[32.36,-88.7],[32.3,-90.18],[32.35,-91.05],[32.53,-93.75],[32.35,-94.65],[32.78,-96.8]],
 [[33.75,-84.39],[34.74,-86.58],[35.15,-90.05],[34.75,-92.3],[33.44,-94.04],[32.78,-96.8]],
 [[33.75,-84.39],[32.37,-86.3],[30.69,-88.04],[30.45,-91.15],[30.08,-94.13],[29.76,-95.37],[32.78,-96.8]]
 ]},
 {origin:'Seattle, WA',destination:'Salt Lake City, UT',vias:['I-90 / I-84','US-12 / I-84','I-5 / I-84'],paths:[
 [[47.61,-122.33],[47.5,-121.8],[46.99,-120.55],[46.24,-119.09],[45.67,-118.79],[44.77,-117.84],[43.62,-116.2],[42.56,-114.46],[41.75,-112.18],[40.76,-111.89]],
 [[47.61,-122.33],[47.25,-122.44],[46.72,-122.96],[46.67,-121.65],[46.6,-120.5],[46.24,-119.09],[46.42,-117.02],[45.2,-117.87],[44.77,-117.84],[43.62,-116.2],[42.56,-114.46],[40.76,-111.89]],
 [[47.61,-122.33],[47.04,-122.9],[45.52,-122.67],[45.6,-121.18],[45.67,-118.79],[44.77,-117.84],[43.62,-116.2],[42.56,-114.46],[40.76,-111.89]]
 ]}
];
export function sample(path,interval){
 const cum=[0];for(let i=1;i<path.length;i++)cum.push(cum[i-1]+hav(path[i-1],path[i]));
 const total=cum.at(-1), dist=[];for(let d=0;d<total;d+=interval)dist.push(d);dist.push(total);
 const points=dist.map(d=>{let j=1;while(j<cum.length-1&&cum[j]<d)j++;const f=(d-cum[j-1])/(cum[j]-cum[j-1]||1);return {lat:path[j-1][0]+(path[j][0]-path[j-1][0])*f,lon:path[j-1][1]+(path[j][1]-path[j-1][1])*f,mile:d};});
 return {points,total};
}
function weather(lat,lon,h,preset){
 const main=preset.paths[0][Math.floor(preset.paths[0].length*.55)];
 const a=(lat-main[0]-.7-h*.006),b=(lon-main[1]+.5-h*.025);
 const storm=Math.exp(-(a*a/1.45+b*b/8.4));const texture=(Math.sin(lat*3+lon*.7+h/6)+1)*.5;
 return {wind:Math.round((12+storm*39+texture*7)*10)/10,rain:Math.round((storm*.38+texture*.025)*100)/100,snow:Math.round((storm*.45)*100)/100};
}
export function summarize(route){
 const counts=[0,0,0,0,0,0];let sum=0;
 for(let i=0;i<route.checkpoints.length-1;i++){const c=route.checkpoints[i],n=route.checkpoints[i+1],d=n.mile-c.mile; const k=Math.max(c.risk,n.risk);counts[k]+=d;sum+=d*Math.min(k,4);}
 return {...route,riskMiles:counts,averageRisk:counts[5]?null:sum/route.distance,blocked:route.checkpoints.some(c=>c.risk>=4)};
}
export function rank(routes){return routes.filter(r=>!r.blocked&&r.averageRisk!=null).sort((a,b)=>a.riskMiles[3]-b.riskMiles[3]||a.riskMiles[2]-b.riskMiles[2]||a.averageRisk-b.averageRisk||a.duration-b.duration)[0]?.id??null;}
export function demoAnalyze(form){
 const preset=PRESETS.find(p=>p.origin.toLowerCase()===form.origin.trim().toLowerCase()&&p.destination.toLowerCase()===form.destination.trim().toLowerCase());if(!preset)throw Error('Demo mode supports the three example trips. Choose a sample trip or switch to a configured Django backend.');
 const start=new Date(form.departure),load=+form.load,interval=+form.interval;
 const routes=preset.paths.map((path,i)=>{const {points,total}=sample(path,interval);const duration=total/(i===0?57:i===1?58:53)*3600;const checkpoints=points.map(p=>{const h=p.mile/total*duration/3600,w=weather(p.lat,p.lon,h,preset);return {...p,...w,eta:new Date(+start+h*3600000).toISOString(),risk:risk(w.wind,w.rain,w.snow,load)};});return summarize({id:'r'+(i+1),name:'Route '+(i+1),via:preset.vias[i],distance:total,duration,path,checkpoints});});
 const nodes=new Map();for(const path of preset.paths)for(const p of sample(path,65).points)for(const offset of [-.35,0,.35]){
 const lat=Math.round((p.lat+offset)*10)/10,lon=Math.round(p.lon*10)/10,key=lat+','+lon;if(nodes.has(key))continue;
 nodes.set(key,{lat,lon,hours:Array.from({length:49},(_,h)=>{let w=weather(lat,lon,h,preset);return {...w,risk:risk(w.wind,w.rain,w.snow,load)}})});
 }
 return {routes,recommendedId:rank(routes),corridor:[...nodes.values()],forecastStart:start.toISOString(),mode:'demo',warnings:['Illustrative routes and synthetic weather; not navigation or road-safety guidance.']};
}
