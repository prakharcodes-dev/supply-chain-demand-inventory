import React,{useEffect,useState} from 'react'
import {createRoot} from 'react-dom/client'
import './style.css'
import {Icon,Empty,Panel,Badge} from './ui'
import {Overview} from './Charts'
import DataConfiguration from './DataConfiguration'
import {Library,Forecasts,Inventory} from './PlanningPages'
import {validateUpload} from './upload'

async function api(path,options={}) {
 let res
 try {res=await fetch('/api'+path,options)}
 catch {throw Error('Cannot reach the planning server. Check your connection and try again.')}
 if(!res.ok){const body=await res.json().catch(()=>({}));throw Error(typeof body.detail==='string'?body.detail:'Request failed ('+res.status+'). Please try again.')}
 return res.json()
}
const nav=[['Overview','overview','A clear view of demand and planning performance.'],
 ['Data Library','database','Manage datasets, quality and saved workspaces.'],
 ['Data Configuration','sliders','Review source columns and prepare your planning data.'],
 ['Forecasts','chart','Train demand forecasts and compare model performance.'],
 ['Inventory','box','Review stock coverage, risk and replenishment decisions.'],
 ['Inventory Planner','activity','Plan what to order, how much, and when.','Available soon']]
const defaults={horizon:14,product_limit:10,lead_days:7,default_stock:100,service:.95,ordering_cost:25,holding_cost:2}
function App(){
 const [dataset,setDataset]=useState(null),[run,setRun]=useState(null),[page,setPage]=useState('Overview')
 const [busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState('')
 const [settings,setSettings]=useState(defaults),[selected,setSelected]=useState(''),[stock,setStock]=useState({})
 const [pending,setPending]=useState(null),[inspection,setInspection]=useState(null),[library,setLibrary]=useState([])
 const [menu,setMenu]=useState(false)
 const [theme,setTheme]=useState(()=>localStorage.getItem('supplyiq-theme')||'light')
 useEffect(()=>{document.documentElement.dataset.theme=theme;localStorage.setItem('supplyiq-theme',theme)},[theme])
 function navigate(p){setPage(p);setMenu(false);setError('');setNotice('');window.scrollTo(0,0)}
 function restoreData(saved){
  setDataset(saved.dataset);setRun(saved.run);setPending(null);setStock({});setSettings(defaults)
  setInspection(saved.dataset?{...saved.dataset.validation.inspection,name:saved.dataset.name}:null)
  setSelected(Object.keys(saved.run?.products||{})[0]||'')
  if(saved.run){const {dataset_id,stock:s,...rest}=saved.run.assumptions;setSettings(rest);setStock(s||{})}
 }
 function activate(result){
  restoreData({dataset:result,run:null});setPage('Overview');setNotice('Dataset loaded successfully.')
 }
 async function switchDataset(id){
  setBusy(true);setError('')
  try{restoreData(await api('/datasets/'+id+'/activate',{method:'POST'}));setPage('Overview');setNotice('Workspace restored.')}
  catch(e){setError(e.message)}finally{setBusy(false)}
 }
 async function load(file){
  if(file){const problem=validateUpload(file);if(problem){setError(problem);setNotice('');return}}
  setBusy(true);setError('');setNotice('')
  try{
   if(file){const form=new FormData();form.append('file',file)
    const info=await api('/datasets/inspect',{method:'POST',body:form})
    setPending(file);setInspection(info);setPage('Data Configuration');setNotice('Review the detected columns before confirming.');return
   }
   activate(await api('/sample',{method:'POST'}))
  }catch(e){setError(e.message)}finally{setBusy(false)}
 }
 async function confirmMapping(mapping,policy){
  setBusy(true);setError('');setNotice('')
  try{const form=new FormData();form.append('file',pending);form.append('mapping',JSON.stringify(mapping));form.append('missing_inventory_policy',policy)
   activate(await api('/datasets',{method:'POST',body:form}))
  }catch(e){setError(e.message)}finally{setBusy(false)}
 }
 useEffect(()=>{
  async function restore(){
   setBusy(true)
   try{const saved=await api('/workspace');if(saved.dataset)restoreData(saved);else await load()}
   catch(e){setError(e.message)}finally{setBusy(false)}
  }
  restore()
 },[])
 useEffect(()=>{if(page==='Data Library')api('/datasets').then(setLibrary).catch(e=>setError(e.message))},[page,dataset?.id])
 async function execute(){
  if(!dataset||pending)return
  setBusy(true);setError('');setNotice('Submitting forecast job…')
  try{
   let job=await api('/jobs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...settings,stock,dataset_id:dataset.id})})
   while(job.status==='queued'||job.status==='running'){
    setNotice('Forecast job '+job.id+' · '+job.status)
    await new Promise(resolve=>setTimeout(resolve,1200));job=await api('/jobs/'+job.id)
   }
   if(job.status==='failed')throw Error(job.error||'Training failed')
   if(!job.result)throw Error('Training results unavailable')
   setRun(job.result);setSelected(Object.keys(job.result.products)[0]||'');setPage('Forecasts')
   setNotice('Forecast and inventory results saved.')
  }catch(e){setError(e.message);setNotice('')}finally{setBusy(false)}
 }
 const active=nav.find(([p])=>p===page)
 return <div className="app-shell">
 <aside className={'sidebar '+(menu?'expanded':'')}>
 <div className="brand"><span className="brand-mark"><svg viewBox="0 0 40 40" fill="none" aria-hidden="true"><path d="M8 25 19 18l-5-4 10-6 9 5-10 6 6 5-11 8-10-7Z" fill="currentColor"/><path d="m14 24 5 3 9-6" stroke="#0f393b" strokeWidth="2.4" strokeLinejoin="round"/></svg></span>
 <div>SupplyIQ<small>Planning workspace</small></div>
 <button className="menu-toggle" aria-label="Toggle navigation" aria-expanded={menu} onClick={()=>setMenu(!menu)}><Icon name="menu"/></button></div>
 <div className="side-content"><div className="nav-label">WORKSPACE</div>
 <nav aria-label="Main navigation">{nav.map(([p,icon,,status])=><button key={p} className={'nav-item '+(page===p?'active':'')+(status?' nav-item-soon':'')} aria-current={page===p?'page':undefined} onClick={()=>navigate(p)}><Icon name={icon}/><span className="nav-copy">{p}{status&&<small>({status})</small>}</span></button>)}</nav>
 <button className="theme-toggle" onClick={()=>setTheme(theme==='light'?'dark':'light')} aria-label={theme==='light'?'Switch to night / dark theme':'Switch to day / light theme'}>
 <Icon name={theme==='light'?'sun':'moon'} size={18}/><span>{theme==='light'?'Day / light theme':'Night / dark theme'}</span>
 </button>
 <div className="sidebar-footer"><span className="workspace-icon"><Icon name="layers" size={19}/></span><div><strong>Local workspace</strong><small><i className="dot"/>Planning environment</small></div></div></div>
 </aside>
 <main className="main"><div className="content">
 <header className="page-header"><div><div className="eyebrow"><span/>SUPPLY CHAIN ANALYTICS</div><h1>{page}</h1><p>{active[2]}</p></div>
 <div className="upload-control"><label className={'primary upload '+(busy?'disabled':'')}><Icon name="upload" size={18}/>Upload dataset
 <input type="file" accept=".csv,.xlsx" disabled={busy} onChange={e=>{if(e.target.files[0])load(e.target.files[0]);e.target.value=''}}/></label>
 <small>CSV or XLSX · up to 20 MB</small></div></header>
 <div aria-live="polite">{error&&<div className="banner error"><Icon name="alert"/>{error}</div>}
 {notice&&<div className="banner info"><Icon name="check"/>{notice}</div>}
 {busy&&<div className="loading"><span className="spinner"/>Processing request…</div>}</div>
 {page==='Overview'&&(dataset?<Overview dataset={dataset} run={run} onLibrary={()=>navigate('Data Library')} onInventory={()=>navigate('Inventory')} onForecast={id=>{setSelected(id);navigate('Forecasts')}}/>:<Empty title="No active dataset" text="Upload a dataset or load the sample from Data Library." action={<button className="primary" onClick={()=>navigate('Data Library')}>Open data library</button>}/>)}
 {page==='Data Library'&&<Library dataset={dataset} library={library} busy={busy} onSwitch={switchDataset} onSample={()=>load()}/>}
 {page==='Data Configuration'&&<DataConfiguration key={pending?.name||dataset?.id||'empty'} inspection={inspection} datasetId={dataset?.id}
 initialMapping={pending?inspection?.mapping:dataset?.validation.mapping} pending={!!pending} busy={busy}
 overview={pending?null:dataset?.overview} validation={pending?null:dataset?.validation} onConfirm={confirmMapping}
 onCancel={()=>{setPending(null);setInspection(dataset?{...dataset.validation.inspection,name:dataset.name}:null);navigate('Overview')}}/>}
 {page==='Forecasts'&&<Forecasts dataset={dataset} run={run} settings={settings} setSettings={setSettings} stock={stock} setStock={setStock}
 selected={selected} setSelected={setSelected} busy={busy||!!pending} onExecute={execute} onLibrary={()=>navigate('Data Library')}/>}
 {page==='Inventory'&&<Inventory dataset={dataset} run={run} onForecast={()=>navigate('Forecasts')}/>}
 {page==='Inventory Planner'&&<Panel title="Inventory Planner" subtitle="Turn demand forecasts into clear ordering decisions." action={<Badge>Available soon</Badge>}>
 <p>This section will help you decide which products to order, how much to buy, and when to place each order.</p>
 </Panel>}
 </div></main></div>
}
createRoot(document.getElementById('root')).render(<App/>)
