import React,{useState,useEffect,useRef,useMemo} from 'react';
import {createRoot} from 'react-dom/client';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import atlas from 'us-atlas/states-10m.json';
import {feature} from 'topojson-client';
import {demoAnalyze,PRESETS,RISK,COLORS} from './demo.js';
import './styles.css';

const RC=['#256d9d','#15956f','#8c70bf'];
const STATES=feature(atlas,atlas.objects.states);
const CITIES=[['Chicago',41.88,-87.63],['Denver',39.74,-104.99],['Des Moines',41.59,-93.62],['Omaha',41.26,-95.94],['Lincoln',40.81,-96.68],['Kansas City',39.1,-94.58],['Wichita',37.69,-97.34],['Sioux Falls',43.55,-96.73],['Minneapolis',44.98,-93.27],['St. Louis',38.63,-90.2],['Cheyenne',41.14,-104.82],['Atlanta',33.75,-84.39],['Dallas',32.78,-96.8],['Birmingham',33.52,-86.8],['Memphis',35.15,-90.05],['Jackson',32.3,-90.18],['Shreveport',32.53,-93.75],['Houston',29.76,-95.37],['Little Rock',34.75,-92.3],['Seattle',47.61,-122.33],['Portland',45.52,-122.67],['Boise',43.62,-116.2],['Salt Lake City',40.76,-111.89],['Spokane',47.66,-117.43],['Twin Falls',42.56,-114.46],['Pendleton',45.67,-118.79],['Yakima',46.6,-120.5]];
const fmt=n=>Math.round(n).toLocaleString('en-US');
const hours=s=>{let m=Math.round(s/60);return Math.floor(m/60)+'h '+String(m%60).padStart(2,'0')+'m'};
const prettyDate=d=>new Date(d).toLocaleString('en-US',{month:'short',day:'numeric',hour:'numeric',minute:'2-digit',timeZoneName:'short'});
const localDate=()=>{const d=new Date();d.setDate(d.getDate()+1);d.setHours(8,0,0,0);return new Date(+d-d.getTimezoneOffset()*60000).toISOString().slice(0,16)};
const defaults=()=>({origin:PRESETS[0].origin,destination:PRESETS[0].destination,departure:localDate(),load:35000,interval:25});
const displayWeather=(v,suffix)=>v==null?'—':Number(v).toFixed(suffix==='mph'?0:2)+' '+suffix;
function Icon({name,size=19}){const icons={truck:'🚚',pin:'⌖',target:'◎',calendar:'▣',weight:'⚖',settings:'⚙',wind:'≋',rain:'☂',snow:'❄',layers:'▱',clock:'◷',route:'↝',check:'✓',chevron:'⌄',info:'ⓘ',play:'▶',pause:'Ⅱ',close:'×',swap:'⇅',shield:'◆'};return <span className="icon" style={{fontSize:size}} aria-hidden="true">{icons[name]??'•'}</span>}
function RiskTag({risk}){return <span className="risk-tag" style={{color:COLORS[risk],background:COLORS[risk]+'16'}}><i style={{background:COLORS[risk]}}/>{RISK[risk]}</span>}
function RiskBar({route}){return <div className="riskbar" aria-label="Route risk mileage distribution">{route.riskMiles.map((m,i)=>m>0&&<span key={i} title={RISK[i]+': '+fmt(m)+' mi'} style={{width:m/route.distance*100+'%',background:COLORS[i]}}/>)}</div>}
function MapPanel({data,selected,onSelect,hour,heat,checkpoints,onCheckpoint,activePoint}){
 const div=useRef(null),mapRef=useRef(null),routeLayer=useRef(null),heatLayer=useRef(null),pinLayer=useRef(null),boundsRef=useRef(null),tilesRef=useRef(null),heatRenderer=useRef(null),selectRef=useRef(onSelect),pointRef=useRef(onCheckpoint);
 selectRef.current=onSelect;pointRef.current=onCheckpoint;
 const [ready,setReady]=useState(false);
 useEffect(()=>{
   let map=L.map(div.current,{zoomControl:false,preferCanvas:true,attributionControl:true,minZoom:3,maxZoom:16}).setView([40,-97],5);
   map.createPane('basegeo');map.getPane('basegeo').style.zIndex=190;
   map.createPane('geoLabels');map.getPane('geoLabels').style.zIndex=310;map.getPane('geoLabels').style.pointerEvents='none';
   const basemap=L.geoJSON(STATES,{pane:'basegeo',style:{color:'#b6c8bb',weight:1.15,fillColor:'#eaf0e5',fillOpacity:1},interactive:false}).addTo(map);
   map.attributionControl.addAttribution('US Census boundaries / US Atlas');
   basemap.eachLayer(layer=>{const state=layer.feature.properties.name;const pos=layer.getBounds().getCenter();if(!['Alaska','Hawaii','Puerto Rico','District of Columbia','Rhode Island','Delaware','New Jersey','Connecticut','Massachusetts','Vermont','New Hampshire'].includes(state)){L.marker(pos,{pane:'geoLabels',interactive:false,keyboard:false,icon:L.divIcon({className:'state-label',html:state.toUpperCase(),iconSize:[110,14],iconAnchor:[55,7]})}).addTo(map)}});
   CITIES.forEach(([name,lat,lon])=>{L.marker([lat,lon],{pane:'geoLabels',interactive:false,keyboard:false,icon:L.divIcon({className:'city-label',html:'<b>•</b> '+name,iconSize:[100,14],iconAnchor:[4,7]})}).addTo(map)});
   tilesRef.current=L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{attribution:'&copy; OpenStreetMap contributors',maxZoom:19});
   map.createPane('heat');map.getPane('heat').style.zIndex=350;map.getPane('heat').style.pointerEvents='none';heatRenderer.current=L.canvas({pane:'heat',padding:.5});
   map.createPane('routes');map.getPane('routes').style.zIndex=410;
   map.createPane('checkpoints');map.getPane('checkpoints').style.zIndex=440;
   heatLayer.current=L.layerGroup().addTo(map);routeLayer.current=L.layerGroup().addTo(map);pinLayer.current=L.layerGroup().addTo(map);mapRef.current=map;
   const resize=new ResizeObserver(()=>map.invalidateSize());resize.observe(div.current);setReady(true);
   return ()=>{resize.disconnect();map.remove();mapRef.current=null;};
 },[]);
 useEffect(()=>{
  if(!ready||!data)return;
  const map=mapRef.current;if(data.mode==='live'&&!map.hasLayer(tilesRef.current))tilesRef.current.addTo(map);if(data.mode==='demo'&&map.hasLayer(tilesRef.current))map.removeLayer(tilesRef.current);
  boundsRef.current=L.latLngBounds(data.routes.flatMap(r=>r.path));mapRef.current.fitBounds(boundsRef.current,{padding:[50,50],maxZoom:10,animate:false});
 },[ready,data]);
 useEffect(()=>{
  if(!ready||!data)return;
  let group=routeLayer.current;group.clearLayers();
  const ordered=[...data.routes].sort((a,b)=>Number(a.id===selected)-Number(b.id===selected));
  ordered.forEach(r=>{const i=data.routes.indexOf(r),color=RC[i],isSelected=r.id===selected;
    L.polyline(r.path,{pane:'routes',color:'#fff',weight:isSelected?10:7,opacity:.9,interactive:false}).addTo(group);
    L.polyline(r.path,{pane:'routes',color,weight:isSelected?5.5:3.2,opacity:isSelected?1:.8,dashArray:isSelected?null:'9 6'}).bindTooltip(r.name+' · '+fmt(r.distance)+' mi').on('click',()=>selectRef.current(r.id)).addTo(group);
  });
  let first=data.routes[0];for(const [index,label,color] of [[0,'A','#12383b'],[first.path.length-1,'B','#12383b']]){
    const marker=L.divIcon({className:'stop-marker',html:'<span style="background:'+color+'">'+label+'</span>',iconSize:[28,28],iconAnchor:[14,14]});L.marker(first.path[index],{icon:marker,zIndexOffset:500}).addTo(group);
  }
 },[ready,data,selected]);
 useEffect(()=>{
  if(!ready||!data)return;
  let group=heatLayer.current;group.clearLayers();if(!heat)return;
  const renderer=heatRenderer.current;
  data.corridor.forEach(p=>{let w=p.hours[hour];if(!w||w.risk===5||w.risk===0)return;const c=COLORS[w.risk];for(const [radius,opacity] of [[65000,.025],[44000,.045],[24000,.10]])L.circle([p.lat,p.lon],{pane:'heat',renderer,radius,stroke:false,fillColor:c,fillOpacity:opacity,interactive:false}).addTo(group);});
 },[ready,data,hour,heat]);
 useEffect(()=>{
  if(!ready||!data)return;
  const group=pinLayer.current;group.clearLayers();if(!checkpoints)return;
  const r=data.routes.find(r=>r.id===selected);if(!r)return;
  r.checkpoints.forEach((p,i)=>{const active=activePoint?.mile===p.mile;L.circleMarker([p.lat,p.lon],{pane:'checkpoints',radius:active?8:4.5,weight:active?3:1.6,color:'#fff',fillColor:COLORS[p.risk],fillOpacity:1}).bindTooltip(fmt(p.mile)+' mi · '+RISK[p.risk]).on('click',()=>pointRef.current(p)).addTo(group);});
 },[ready,data,selected,checkpoints,activePoint]);
 return <div className="map-shell"><div className="map" ref={div}/><div className="map-caption"><span className="map-dot"/> {data?.mode==='demo'?'Sample route corridors':'TomTom truck route geometry'} <small> · Click a route or checkpoint</small></div><div className="map-controls"><button aria-label="Zoom in" onClick={()=>mapRef.current?.zoomIn()}>+</button><button aria-label="Zoom out" onClick={()=>mapRef.current?.zoomOut()}>−</button><button aria-label="Fit routes" title="Fit routes" onClick={()=>boundsRef.current&&mapRef.current?.fitBounds(boundsRef.current,{padding:[50,50]})}>⌖</button></div><div className="map-legend"><strong>Weather risk</strong><div>{RISK.slice(0,5).map((r,i)=><span key={r}><i style={{background:COLORS[i]}}/>{r}</span>)}</div></div></div>
}
function App(){
 const [form,setForm]=useState(defaults),[data,setData]=useState(()=>demoAnalyze(defaults())),[selected,setSelected]=useState(()=>demoAnalyze(defaults()).recommendedId||'r1'),[mode,setMode]=useState('demo'),[backend,setBackend]=useState(import.meta.env.VITE_API_BASE||''),[settings,setSettings]=useState(false),[error,setError]=useState(''),[busy,setBusy]=useState(false),[hour,setHour]=useState(0),[heat,setHeat]=useState(true),[checkpoints,setCheckpoints]=useState(true),[point,setPoint]=useState(null),[playing,setPlaying]=useState(false),[preset,setPreset]=useState(0);
 const selectedRoute=data.routes.find(r=>r.id===selected)||data.routes[0];
 const recommended=data.routes.find(r=>r.id===data.recommendedId);
 const select=id=>{setSelected(id);setPoint(null)};
 useEffect(()=>{if(!playing)return;let t=setInterval(()=>setHour(h=>{if(h>=48){setPlaying(false);return 48}return h+1}),470);return ()=>clearInterval(t)},[playing]);
 function field(k,v){setForm(f=>({...f,[k]:v}));setError('')}
 function choosePreset(i){setPreset(i);setForm(f=>({...f,origin:PRESETS[i].origin,destination:PRESETS[i].destination}));setError('')}
 async function analyze(e){e?.preventDefault();setError('');setBusy(true);setPlaying(false);
  try{
   if(!form.origin.trim()||!form.destination.trim()||!form.departure||form.load===''||!Number.isFinite(+form.load)||+form.load<0||+form.load>100000)throw Error('Enter valid locations, departure time and load weight (0–100,000 lb).');
   let result;
   if(mode==='demo'){await new Promise(r=>setTimeout(r,300));result=demoAnalyze(form);}
   else{let endpoint=backend.trim().replace(/\/$/,'');if(endpoint&&!/^https?:\/\//i.test(endpoint))throw Error('Enter a valid HTTP(S) backend URL.');let res=await fetch(endpoint+'/api/routes/analyze/',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...form,departure:new Date(form.departure).toISOString()}),signal:AbortSignal.timeout(90000)});let json=await res.json();if(!res.ok)throw Error(json.error||'Analysis failed.');result=json;}
   setData(result);select(result.recommendedId||result.routes[0].id);setHour(0);
  }catch(err){setError(err.message==='Failed to fetch'?'Unable to reach the Django backend. Verify its URL, CORS configuration and API key.':err.message)}finally{setBusy(false)}
 }
 const time=new Date(+new Date(data.forecastStart)+hour*3600000);
 return <div className="app">
  <header><a className="brand" href="#" aria-label="RouteGuard"><span className="logo"><span>RG</span></span><div><strong>RouteGuard</strong><small>TRUCK ROUTE INTELLIGENCE</small></div></a><nav><span className="nav-active"><Icon name="route"/> Route planner</span></nav><div className="header-right"><span className="mode-chip"><i/>{data.mode==='demo'?'Demo environment':'Live forecast'}</span><button className="outline settings-btn" onClick={()=>setSettings(true)}><Icon name="settings"/> Data source</button></div></header>
  <main>
   <div className="intro"><div><div className="eyebrow">TRIP PLANNING</div><h1>Find your safest route</h1><p>Compare weather exposure, travel time and truck load before you hit the road.</p></div><div className="intro-status"><Icon name="shield"/><div><b>Weather-first planning</b><small>Risk-based route comparison</small></div></div></div>
   <div className="workspace">
    <aside className="sidebar">
     <section className="panel trip-panel">
      <div className="section-head"><div><h2>Trip details</h2><p>Configure your routing analysis.</p></div><span className="step-icon"><Icon name="truck"/></span></div>
      <form onSubmit={analyze}>
       <label className="sample-label">Example trip<select value={preset} onChange={e=>choosePreset(+e.target.value)}>{PRESETS.map((p,i)=><option key={i} value={i}>{p.origin.split(',')[0]} to {p.destination.split(',')[0]}</option>)}</select></label>
       <div className="location-fields"><label>Origin<div className="input-wrap"><span className="origin-dot"/><input value={form.origin} onChange={e=>field('origin',e.target.value)} placeholder="City or address" required/></div></label><label>Destination<div className="input-wrap"><span className="destination-dot"/><input value={form.destination} onChange={e=>field('destination',e.target.value)} placeholder="City or address" required/></div></label></div>
       <label>Departure date &amp; time<input type="datetime-local" value={form.departure} onChange={e=>field('departure',e.target.value)} required/><small className="field-note">Your local time · {Intl.DateTimeFormat().resolvedOptions().timeZone}</small></label>
       <label>Truck load weight<div className="input-wrap"><Icon name="weight"/><input type="number" min="0" max="100000" step="1" value={form.load} onChange={e=>field('load',e.target.value)} required/><span className="unit">lb</span></div></label>
       <label>Checkpoint spacing<div className="segmented">{[10,25,50].map(n=><button type="button" key={n} className={form.interval===n?'active':''} onClick={()=>field('interval',n)}>{n} mi</button>)}</div></label>
       {error&&<div role="alert" className="error">{error}</div>}
       <button className="primary analyze" disabled={busy} type="submit"><Icon name="route"/>{busy?'Analyzing routes…':'Analyze routes'}</button>
       <small className="form-source">{mode==='demo'?'Demo mode · synthetic forecasts':'Live mode · TomTom + Open-Meteo'}</small>
      </form>
     </section>
     <section className="panel route-panel"><div className="section-head"><div><h2>Route options</h2><p>{data.routes.length} alternatives evaluated</p></div><span className="count">{data.routes.length}</span></div>
      {data.routes.map((r,i)=><button key={r.id} onClick={()=>select(r.id)} className={'route-card '+(r.id===selected?'selected':'')} style={{'--route-color':RC[i]}}>
       <div className="route-card-top"><span className="route-number">{i+1}</span><div className="route-title"><b>{r.name}</b><small>{r.via}</small></div>{data.recommendedId===r.id?<span className="recommended">✓ Recommended</span>:r.blocked?<span className="blocked">Restricted</span>:null}</div>
       <div className="route-metrics"><span><b>{fmt(r.distance)}</b> mi</span><span><Icon name="clock" size={15}/><b>{hours(r.duration)}</b></span></div>
       <RiskBar route={r}/><div className="route-details"><span><i style={{background:COLORS[3]}}/> {fmt(r.riskMiles[3])} mi severe</span><span><i style={{background:COLORS[2]}}/> {fmt(r.riskMiles[2])} mi high</span></div>
      </button>)}
     </section>
    </aside>
    <div className="content">
     <div className="panel map-panel">
      <div className="map-heading"><div><h2>Route &amp; weather map</h2><p>{data.mode==='demo'?'Illustrative trip corridors':'Live truck routes'} · {recommended?recommended.name+' recommended':'No eligible route'}</p></div><div className="map-actions"><button className={'layer-toggle '+(heat?'on':'')} onClick={()=>setHeat(v=>!v)} aria-pressed={heat}><Icon name="layers"/> Heatmap <span className="toggle-track"><i/></span></button><button className={'layer-toggle '+(checkpoints?'on':'')} onClick={()=>setCheckpoints(v=>!v)} aria-pressed={checkpoints}><Icon name="target"/> Checkpoints <span className="toggle-track"><i/></span></button></div></div>
      <MapPanel data={data} selected={selected} onSelect={select} hour={hour} heat={heat} checkpoints={checkpoints} onCheckpoint={setPoint} activePoint={point}/>
      <div className="forecast"><div className="forecast-top"><div><h3><Icon name="clock"/> Forecast timeline</h3><p>Relative to trip departure · weather at a single time</p></div><div className="time-badge"><b>+{hour}h</b><span>{prettyDate(time)}</span></div></div><div className="slider-row"><button className="play" aria-label={playing?'Pause forecast':'Play forecast'} onClick={()=>{if(hour===48)setHour(0);setPlaying(v=>!v)}}><Icon name={playing?'pause':'play'} size={16}/></button><div className="range-body"><input aria-label="Forecast hour" type="range" min="0" max="48" step="1" value={hour} onChange={e=>{setHour(+e.target.value);setPlaying(false)}} style={{'--progress':hour/48*100+'%'}}/><div className="ticks">{[0,12,24,36,48].map(h=><span key={h}>+{h}h</span>)}</div></div></div></div>
     </div>
     {recommended?<div className="recommendation"><span className="rec-icon">✓</span><div><b>{recommended.name} is recommended</b><p>{fmt(recommended.riskMiles[3])} severe miles · {fmt(recommended.riskMiles[2])} high miles · average risk {recommended.averageRisk.toFixed(2)}/4. Routes ranked by severe miles, high miles, average risk, then travel time.</p></div><button className="outline" onClick={()=>select(recommended.id)}>View route</button></div>:<div className="recommendation warning"><span className="rec-icon">!</span><div><b>No eligible route</b><p>Every alternative has a No Travel checkpoint or unavailable forecast. Change the departure or trip parameters.</p></div></div>}
     <section className="panel detail-panel"><div className="section-head"><div><h2>{selectedRoute.name} breakdown</h2><p>{selectedRoute.via} · {selectedRoute.checkpoints.length} checkpoints</p></div><span className="route-label" style={{color:RC[data.routes.indexOf(selectedRoute)]}}><i style={{background:RC[data.routes.indexOf(selectedRoute)]}}/> Selected route</span></div>
      <div className="stats"><div><small>Total distance</small><b>{fmt(selectedRoute.distance)} <em>mi</em></b></div><div><small>Drive time</small><b>{hours(selectedRoute.duration)}</b></div><div><small>Average risk</small><b>{selectedRoute.averageRisk==null?'Unknown':selectedRoute.averageRisk.toFixed(2)} <em>{selectedRoute.averageRisk!=null?'/ 4':''}</em></b></div><div><small>No Travel miles</small><b style={{color:selectedRoute.riskMiles[4]>0?COLORS[4]:'inherit'}}>{fmt(selectedRoute.riskMiles[4])} <em>mi</em></b></div></div>
      <RiskBar route={selectedRoute}/><div className="mileage-legend">{RISK.map((r,i)=><span key={r}><i style={{background:COLORS[i]}}/>{r} <b>{fmt(selectedRoute.riskMiles[i])} mi</b></span>)}</div>
      {point&&<div className="checkpoint-detail"><div><h3>Checkpoint · {fmt(point.mile)} mi</h3><p>ETA {prettyDate(point.eta)} · {point.lat.toFixed(3)}, {point.lon.toFixed(3)}</p></div><RiskTag risk={point.risk}/><button className="close" onClick={()=>setPoint(null)} aria-label="Close checkpoint">×</button><div className="weather-values"><span><Icon name="wind"/> Wind <b>{displayWeather(point.wind,'mph')}</b></span><span><Icon name="rain"/> Rain <b>{displayWeather(point.rain,'in/hr')}</b></span><span><Icon name="snow"/> Snow <b>{displayWeather(point.snow,'in/hr')}</b></span></div></div>}
      <details className="checkpoint-table"><summary>Checkpoint forecast details <span>{selectedRoute.checkpoints.length} locations</span></summary><div className="table-scroll"><table><thead><tr><th>Mile</th><th>ETA</th><th>Wind</th><th>Rain</th><th>Snow</th><th>Risk</th></tr></thead><tbody>{selectedRoute.checkpoints.map((p,i)=><tr key={i} onClick={()=>setPoint(p)}><td>{fmt(p.mile)}</td><td>{prettyDate(p.eta)}</td><td>{displayWeather(p.wind,'mph')}</td><td>{displayWeather(p.rain,'in/hr')}</td><td>{displayWeather(p.snow,'in/hr')}</td><td><RiskTag risk={p.risk}/></td></tr>)}</tbody></table></div></details>
     </section>
     <div className="notice"><Icon name="info"/><div>{data.warnings.map((w,i)=><p key={i}>{w}</p>)}<p>Forecasts are estimates, not a substitute for official weather warnings, road closures or vehicle-specific safety checks.</p></div></div>
    </div>
   </div>
  </main>
  <footer>RouteGuard <span>Weather-aware route analysis</span><span>Geography: US Census / US Atlas · Live tiles © OpenStreetMap contributors · Weather: Open-Meteo &amp; MET Norway</span></footer>
  {settings&&<div className="modal-backdrop" onClick={()=>setSettings(false)}><section className="modal" role="dialog" aria-modal="true" aria-label="Data source" onClick={e=>e.stopPropagation()}><div className="section-head"><div><h2>Data source</h2><p>Choose how to evaluate your trip.</p></div><button className="close" onClick={()=>setSettings(false)} aria-label="Close">×</button></div><label className={'mode-option '+(mode==='demo'?'chosen':'')}><input type="radio" name="mode" checked={mode==='demo'} onChange={()=>setMode('demo')}/><div><b>Demo environment</b><p>Three illustrative trips, synthetic weather and full UI interaction. No keys required.</p></div></label><label className={'mode-option '+(mode==='live'?'chosen':'')}><input type="radio" name="mode" checked={mode==='live'} onChange={()=>setMode('live')}/><div><b>Live Django API</b><p>Requires a running backend with a TomTom API key. Real truck routes and Open-Meteo forecasts.</p></div></label>{mode==='live'&&<label>Backend base URL<input type="url" placeholder="https://your-backend.example.com" value={backend} onChange={e=>setBackend(e.target.value)}/><small>Leave blank for the local Vite proxy. Configure CORS for hosted clients.</small></label>}<button className="primary" onClick={()=>{setSettings(false);setError('')}}>Apply settings</button><p className="modal-note">Changes apply the next time you analyze routes.</p></section></div>}
 </div>
}
createRoot(document.getElementById('root')).render(<App/>);
