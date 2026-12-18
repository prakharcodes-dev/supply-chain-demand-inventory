import React, {useEffect,useState} from 'react'
import {createRoot} from 'react-dom/client'
import {ResponsiveContainer,AreaChart,Area,XAxis,YAxis,Tooltip,CartesianGrid,BarChart,Bar} from 'recharts'
import './style.css'
import DataConfiguration from './DataConfiguration'

async function api(path, options={}) {
  const res=await fetch('/api'+path,options)
  if(!res.ok) {let body=await res.json().catch(()=>({})); throw Error(typeof body.detail==='string'?body.detail:'Request failed')}
  return res.json()
}
const fmt=n=>Number(n||0).toLocaleString(undefined,{maximumFractionDigits:1})
function Plot({data,x,bar=false}) {
 const Chart=bar?BarChart:AreaChart
 return <div className="plot"><ResponsiveContainer width="100%" height="100%"><Chart data={data}>
 <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e3e8ed"/>
 <XAxis dataKey={x} tick={{fontSize:11}} minTickGap={35}/><YAxis tick={{fontSize:11}}/><Tooltip/>
 {bar?<Bar dataKey="demand" fill="#16857c" radius={[4,4,0,0]}/>:<Area dataKey="demand" stroke="#16857c" fill="#c4e7df" strokeWidth={2}/>}
 </Chart></ResponsiveContainer></div>
}
function App(){
 const [dataset,setDataset]=useState(null),[run,setRun]=useState(null),[page,setPage]=useState('Overview')
 const [busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState('')
 const [settings,setSettings]=useState({horizon:14,product_limit:10,lead_days:7,default_stock:100,service:.95,ordering_cost:25,holding_cost:2})
 const [selected,setSelected]=useState('')
 const [stock,setStock]=useState({})
 const [pending,setPending]=useState(null),[inspection,setInspection]=useState(null)
 async function load(file){
  setBusy(true);setError('');setNotice('')
  try {let result
   if(file){const form=new FormData();form.append('file',file);const info=await api('/datasets/inspect',{method:'POST',body:form})
    setPending(file);setInspection(info);setPage('Data configuration');setNotice('Review the detected columns before confirming.');return}
   else result=await api('/sample',{method:'POST'})
   activate(result)
  }catch(e){setError(e.message)}finally{setBusy(false)}
 }
 function activate(result){
  setDataset(result);setRun(null);setStock({});setPending(null);setInspection({...result.validation.inspection,name:result.name})
  setPage('Overview');setNotice('Dataset loaded successfully.')
 }
 async function confirmMapping(mapping){
  setBusy(true);setError('');setNotice('')
  try {const form=new FormData();form.append('file',pending);form.append('mapping',JSON.stringify(mapping))
   activate(await api('/datasets',{method:'POST',body:form}))
  }catch(e){setError(e.message)}finally{setBusy(false)}
 }
 useEffect(()=>{
  async function restore(){
   setBusy(true)
   try {
    const saved=await api('/workspace')
    if(!saved.dataset){await load();return}
    setDataset(saved.dataset);setInspection({...saved.dataset.validation.inspection,name:saved.dataset.name})
    if(saved.run){
     setRun(saved.run);setSelected(Object.keys(saved.run.products)[0]||'')
     const {dataset_id,stock: savedStock,...savedSettings}=saved.run.assumptions
     setSettings(savedSettings);setStock(savedStock||{})
    }
   }catch(e){setError(e.message)}finally{setBusy(false)}
  }
  restore()
 },[])
 async function execute(){
  if(!dataset||pending)return
  setBusy(true);setError('');setNotice('')
  try {const result=await api('/run',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...settings,stock,dataset_id:dataset.id})})
   setRun(result);setSelected(Object.keys(result.products)[0]||'');setPage('Overview');setNotice('Forecast and inventory results saved to the dashboard.')
  }catch(e){setError(e.message)}finally{setBusy(false)}
 }
 const o=dataset?.overview
 const rec=run?.recommendations||[]
 const forecast=run?.products[selected]
 const totals={}
 Object.values(run?.products||{}).forEach(p=>p.daily.forEach(d=>{totals[d.date]=(totals[d.date]||0)+d.demand}))
 const future=Object.entries(totals).sort(([a],[b])=>a.localeCompare(b)).map(([date,demand])=>({date,demand}))
 return <div className="layout"><aside><div className="brand"><span className="mark">S</span><div>SupplyIQ<small>Planning workspace</small></div></div>
 <div className="navlabel">WORKSPACE</div>
 {['Overview','Data library','Data configuration','Forecasts','Inventory'].map((p,i)=><button key={p} className={'nav '+(page===p?'active':'')} onClick={()=>setPage(p)}><span>{['▦','▤','≡','⌁','◇'][i]}</span>{p}</button>)}
 <div className="sidefoot">LOCAL WORKSPACE<br/><strong>Demand planning</strong></div></aside>
 <main><header><div><div className="eyebrow">SUPPLY CHAIN ANALYTICS</div><h1>{page}</h1><p>Demand visibility and inventory decisions</p></div>
 <label className="primary upload">Upload dataset<input type="file" accept=".csv,.xlsx" disabled={busy} onChange={e=>{if(e.target.files[0])load(e.target.files[0]);e.target.value=''}}/></label></header>
 {error&&<div className="error">{error}</div>}{notice&&<div className="notice">{notice}</div>}{busy&&<div className="notice">Processing data…</div>}
 {page==='Data configuration'&&<DataConfiguration key={pending?.name||dataset?.id||'empty'} inspection={inspection}
  initialMapping={pending?inspection?.mapping:dataset?.validation.mapping} pending={!!pending} busy={busy}
  overview={pending?null:o} validation={pending?null:dataset?.validation} onConfirm={confirmMapping} onCancel={()=>{setPending(null);setInspection(dataset?.validation.inspection);setPage('Overview');setNotice('')}}/>}
 {page==='Overview'&&o&&<>
 <p>Active dataset · <strong>{dataset.name}</strong></p>
 {run&&<section><div className="sectionhead"><div><h2>Forecast & inventory results</h2>
 <p>{run.horizon}-day forecast across {rec.length} assessed products</p></div>
 <button onClick={()=>setPage('Inventory')}>View recommendations</button></div>
 <div className="cards">{[['Forecast demand',rec.reduce((s,r)=>s+r.forecast,0)],
 ['Reorder now',rec.filter(r=>r.action==='Reorder now').length],
 ['High risk',rec.filter(r=>r.risk==='High').length],
 ['Excess stock',rec.filter(r=>r.action==='Reduce excess inventory').length]].map(([k,v])=>
 <div className="card" key={k}><small>{k}</small><strong>{fmt(v)}</strong></div>)}</div>
 <Plot data={future} x="date"/>
 <div className="scroll"><table><thead><tr>{['Product','Forecast','Stock','Risk','Action'].map(k=><th key={k}>{k}</th>)}</tr></thead>
 <tbody>{rec.map(r=><tr key={r.product_id}><td><button onClick={()=>{setSelected(r.product_id);setPage('Forecasts')}}>{r.product_id}</button></td>
 <td>{fmt(r.forecast)}</td><td>{fmt(r.stock)}</td><td>{r.risk}</td><td>{r.action}</td></tr>)}</tbody></table></div>
 </section>}
 <div className="sectionhead"><div><h2>Demand overview</h2><p>Historical performance across the active dataset</p></div><span className="pill">{o.stats.start} — {o.stats.end}</span></div>
 <div className="cards">{[['Products',o.stats.products],['Units sold',o.stats.demand],['Valid records',o.stats.rows],['Outliers',o.stats.outliers]].map(([k,v])=><div className="card" key={k}><small>{k}</small><strong>{fmt(v)}</strong></div>)}</div>
 <section><h2>Historical demand</h2><p>Daily units across all products</p><Plot data={o.trend} x="date"/></section>
 <div className="columns"><section><h2>Leading products</h2><p>Top ten by units</p><Plot data={o.products.slice(0,10)} x="product_id" bar/></section>
 <section><h2>Monthly demand</h2><p>Calendar month totals</p><Plot data={o.monthly} x="month" bar/></section></div>
 <section><h2>Category mix</h2><Plot data={o.categories} x="category" bar/></section>
 <section><h2>Weekly demand</h2><Plot data={o.weekly} x="week" bar/></section>
 </>}
 {page==='Data library'&&<section><h2>Active dataset</h2><p>{dataset?.name||'Uploaded dataset'}</p>
 {dataset&&<><pre>{JSON.stringify(dataset.validation,null,2)}</pre><a className="primary" href={'/api/datasets/'+dataset.id+'/download'}>Download processed CSV</a></>}
 {o&&<div className="scroll"><table><thead><tr>{['Date','Product','Demand','Category'].map(k=><th key={k}>{k}</th>)}</tr></thead><tbody>{o.preview.map((r,i)=><tr key={i}>{['date','product_id','demand','category'].map(k=><td key={k}>{r[k]}</td>)}</tr>)}</tbody></table></div>}
 <button disabled={busy} onClick={()=>load()}>Load UCI sample</button><p>Upload CSV or XLSX with date, product_id, demand and optional category columns.</p></section>}
 {page==='Forecasts'&&<><section><h2>Forecast settings</h2><p>The first 60% trains models, the next 20% selects a model, and the final 20% tests it. Top products are selected by historical demand.</p>
 <div className="fields">{Object.entries(settings).map(([k,v])=><label key={k}>{k.replaceAll('_',' ')}<input type="number" step={k==='service'?'.01':'any'} value={v} onChange={e=>setSettings({...settings,[k]:Number(e.target.value)})}/></label>)}</div>
 {run&&<details><summary>Product stock overrides</summary><p>Leave blank to use default stock.</p><div className="fields">{Object.keys(run.products).map(p=><label key={p}>{p}<input type="number" min="0" placeholder={settings.default_stock} value={stock[p]??''} onChange={e=>{const next={...stock};if(e.target.value==='')delete next[p];else next[p]=Number(e.target.value);setStock(next)}}/></label>)}</div></details>}
 <button className="primary" disabled={busy||!dataset||!!pending} onClick={execute}>Train and forecast</button></section>
 {run&&<section><h2>Product forecast</h2><select value={selected} onChange={e=>setSelected(e.target.value)}>{Object.keys(run.products).map(p=><option key={p}>{p}</option>)}</select>
 {forecast?<><p>Selected model · {forecast.best}</p><Plot data={forecast.daily} x="date"/>
 <table><thead><tr>{['Model','MAE','RMSE','MAPE %','WAPE %'].map(k=><th key={k}>{k}</th>)}</tr></thead><tbody>{Object.entries(forecast.metrics).map(([name,m])=><tr key={name}><td>{name}</td>{['mae','rmse','mape','wape'].map(k=><td key={k}>{m[k]==null?'—':fmt(m[k])}</td>)}</tr>)}</tbody></table></>:<p>No eligible products. At least 28 calendar days are required.</p>}
 {forecast&&<details><summary>Validation metrics used for model selection</summary><pre>{JSON.stringify(forecast.validation_metrics,null,2)}</pre>
 <p>Held-out test metrics are shown in the table. {forecast.missing_days} missing days were excluded from scoring.</p></details>}
 {run.skipped.length>0&&<details><summary>{run.skipped.length} products skipped</summary>{run.skipped.map(s=><p key={s.product_id}>{s.product_id} · {s.reason}</p>)}</details>}</section>}</>}
 {page==='Inventory'&&<section><h2>Inventory recommendations</h2>{!run?<p>Run a forecast to calculate recommendations.</p>:<>
 <p>Inventory inputs use the latest unambiguous mapped values, with user stock overrides taking priority. Missing inputs use the configured assumptions.</p>
 <div className="cards">{[['Products assessed',rec.length],['Forecast demand',rec.reduce((s,r)=>s+r.forecast,0)],['Reorder now',rec.filter(r=>r.action==='Reorder now').length],['High risk',rec.filter(r=>r.risk==='High').length]].map(([k,v])=><div className="card" key={k}><small>{k}</small><strong>{fmt(v)}</strong></div>)}</div>
 <p>Total assessed stock: {fmt(rec.reduce((s,r)=>s+r.stock,0))} · Excess products: {rec.filter(r=>r.action==='Reduce excess inventory').length}</p>
 <Plot data={rec.map(r=>({product_id:r.product_id,demand:r.stock}))} x="product_id" bar/>
 <div className="scroll"><table><thead><tr>{['Product','Stock','Forecast','ROP','Safety','EOQ','Order qty','Risk','Action / reason','Input sources'].map(k=><th key={k}>{k}</th>)}</tr></thead><tbody>{rec.map(r=><tr key={r.product_id}>{['product_id','stock','forecast','reorder_point','safety_stock','eoq','quantity','risk'].map(k=><td key={k}>{typeof r[k]==='number'?fmt(r[k]):r[k]}</td>)}<td>{r.action}<small>{r.reason}</small></td><td>{Object.entries(r.input_sources).map(([k,v])=><small key={k}>{k.replaceAll('_',' ')} · {v}</small>)}</td></tr>)}</tbody></table></div></>}</section>}
 </main></div>
}
createRoot(document.getElementById('root')).render(<App/>)

