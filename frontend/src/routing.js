export const RISK=['Low','Moderate','High','Severe','No Travel','Unknown'];
export const COLORS=['#26966e','#e2b548','#e98237','#d94c4c','#8148a4','#87949d'];
export function risk(w,r,s,l){
  if(![w,r,s].every(Number.isFinite))return 5;
  return Math.max(w>=55?4:w>=45?(l>30000?4:3):w>=35?(l>40000?3:2):w>=25?1:0,r>1?4:r>=.5?3:r>=.25?2:r>=.1?1:0,s>3?4:s>=2?3:s>=1?2:s>=.5?1:0);
}
export function hav(a,b){const R=3958.76, rad=x=>x*Math.PI/180; const d= Math.sin(rad(b[0]-a[0])/2)**2+Math.cos(rad(a[0]))*Math.cos(rad(b[0]))*Math.sin(rad(b[1]-a[1])/2)**2;return R*2*Math.asin(Math.sqrt(Math.min(d,1)))}
export const PRESETS=[
  {origin:'Chicago, IL',destination:'Denver, CO'},
  {origin:'Atlanta, GA',destination:'Dallas, TX'},
  {origin:'Seattle, WA',destination:'Salt Lake City, UT'}
];
export function sample(path,interval){
  const cum=[0];for(let i=1;i<path.length;i++)cum.push(cum[i-1]+hav(path[i-1],path[i]));
  const total=cum.at(-1), dist=[];for(let d=0;d<total;d+=interval)dist.push(d);dist.push(total);
  const points=dist.map(d=>{let j=1;while(j<cum.length-1&&cum[j]<d)j++;const f=(d-cum[j-1])/(cum[j]-cum[j-1]||1);return {lat:path[j-1][0]+(path[j][0]-path[j-1][0])*f,lon:path[j-1][1]+(path[j][1]-path[j-1][1])*f,mile:d};});
  return {points,total};
}
export function summarize(route){
  const counts=[0,0,0,0,0,0];let sum=0;
  for(let i=0;i<route.checkpoints.length-1;i++){const c=route.checkpoints[i],n=route.checkpoints[i+1],d=n.mile-c.mile; const k=Math.max(c.risk,n.risk);counts[k]+=d;sum+=d*Math.min(k,4);}
  return {...route,riskMiles:counts,averageRisk:counts[5]?null:sum/route.distance,blocked:route.checkpoints.some(c=>c.risk>=4)};
}
export function rank(routes){return routes.filter(r=>!r.blocked&&r.averageRisk!=null).sort((a,b)=>a.riskMiles[3]-b.riskMiles[3]||a.riskMiles[2]-b.riskMiles[2]||a.averageRisk-b.averageRisk||a.duration-b.duration)[0]?.id??null;}
