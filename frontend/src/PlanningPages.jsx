import React from 'react'
import {Panel,Kpis,Icon,Badge,Empty,DataTable,LinkButton,fmt,human} from './ui'
import {Plot,Comparison} from './Charts'
import QualityReport from './QualityReport'
import InventoryTable from './InventoryTable'

export function Library({dataset,library,busy,onSwitch,onSample}) {
 const o=dataset?.overview, q=dataset?.validation?.quality
 return <>
 {dataset?<><Panel title="Active dataset" subtitle="Current workspace source and processing summary" action={<Badge tone="good"><i className="dot"/>Active</Badge>}>
 <div className="dataset-identity"><span className="icon-tile"><Icon name="database"/></span><div><strong>{dataset.name}</strong><p>{o.stats.start} to {o.stats.end}</p></div></div>
 <Kpis items={[[ 'Products',o.stats.products,'box'],['Processed rows',o.stats.rows,'file'],['Units sold',o.stats.demand,'activity']]}/>
 <div className="actions"><LinkButton href={'/api/datasets/'+dataset.id+'/download'}>Download processed CSV</LinkButton></div>
 </Panel><QualityReport quality={q} datasetId={dataset.id}/>
 <Panel title="Processed records" subtitle="Preview of the first 20 processed rows. Download the CSV for the complete dataset.">
 <DataTable rows={o.preview} columns={[{key:'date',label:'Date'},{key:'product_id',label:'Product'},{key:'demand',label:'Demand'},{key:'category',label:'Category'}]}/>
 </Panel></>:<Empty title="No active dataset" text="Upload a CSV or XLSX file to start a planning workspace."/>}
 <Panel title="Saved workspaces" subtitle="Restore a previously processed dataset and its saved forecast."
 action={<button className="secondary" onClick={onSample} disabled={busy}>Load UCI sample</button>}>
 {library.length?<div className="workspace-list">{library.map(d=><div key={d.id} className="workspace-row">
 <span className="icon-tile"><Icon name="file"/></span><div><strong>{d.name}</strong><p>{d.has_result?'Forecast saved':'Dataset only'}</p></div>
 {d.id===dataset?.id?<Badge tone="good">Active</Badge>:<button className="secondary" disabled={busy} onClick={()=>onSwitch(d.id)}>Restore</button>}
 </div>)}</div>:<p>No saved workspaces yet.</p>}
 </Panel></>
}
const settingFields=[
 ['horizon','Forecast horizon','days',1,90,1],['product_limit','Product limit','products',1,50,1],
 ['lead_days','Lead time','days',1,365,1],['default_stock','Default stock','units',0,undefined,'any'],
 ['service','Service level','Above 0.50, below 1.00',.500001,.999999,'any'],['ordering_cost','Ordering cost','per order',.01,undefined,'any'],
 ['holding_cost','Holding cost','per unit / year',.01,undefined,'any']
]
export function Forecasts({dataset,run,settings,setSettings,stock,setStock,selected,setSelected,busy,onExecute,onLibrary}) {
 const forecast=run?.products?.[selected], products=Object.entries(run?.products||{}).map(([id,p])=>({id,...p}))
 return <>
 <Panel title="Forecast settings" subtitle="Configure the planning horizon and inventory assumptions.">
 <div className="fields settings-fields">{settingFields.map(([key,label,unit,min,max,step])=><label key={key}><span>{label}</span>
 <input type="number" min={min} max={max} step={step} value={settings[key]??''} onChange={e=>setSettings({...settings,[key]:e.target.value===''?'':Number(e.target.value)})}/><small>{unit}</small></label>)}</div>
 <div className="callout"><Icon name="activity"/><div><strong>Expanding-window backtesting</strong><p>Models are compared on successive historical windows. The final 20% is reserved for testing. The lowest validation MAE selects the model.</p></div></div>
 <p>Default stock applies only when the import policy allows it. Mapped lead times and costs take precedence over these assumptions.</p>
 {run&&<details><summary>Product stock overrides</summary><p>Leave blank to use the dataset or its missing-stock policy.</p><div className="fields">{products.map(({id})=><label key={id}>{id}<input type="number" min="0" placeholder="Dataset / policy" value={stock[id]??''} onChange={e=>{const next={...stock};if(e.target.value==='')delete next[id];else next[id]=Number(e.target.value);setStock(next)}}/></label>)}</div></details>}
 <div className="actions"><button className="primary" disabled={busy||!dataset||settingFields.some(([k,, ,min,max])=>settings[k]===''||!Number.isFinite(settings[k])||settings[k]<min||(max!==undefined&&settings[k]>max))} onClick={onExecute}><Icon name="chart" size={18}/>{busy?'Training…':'Train and forecast'}</button></div>
 </Panel>
 {!run?<Empty icon="chart" title="Forecast results will appear here" text={dataset?'Review the settings and train a forecast to compare models and plan inventory.':'Load a dataset before training a forecast.'} action={!dataset&&<button className="secondary" onClick={onLibrary}>Open data library</button>}/>:<>
 <Panel title="Forecast results" subtitle="Saved demand projections and held-out performance." action={<LinkButton href={'/api/datasets/'+dataset.id+'/forecasts.csv'}>Export forecasts</LinkButton>}>
 <label className="inline-field">Product <select value={selected} onChange={e=>setSelected(e.target.value)}>{products.map(p=><option key={p.id}>{p.id}</option>)}</select></label>
 {forecast?<><div className="result-meta"><Badge tone="good">Selected · {human(forecast.best)}</Badge><span>Generated {new Date(forecast.generated_at).toLocaleDateString()}</span></div>
 <Kpis items={[[ 'Forecast units',forecast.total,'box'],['MAE',fmt(forecast.metrics[forecast.best]?.mae),'activity','Holdout'],['RMSE',fmt(forecast.metrics[forecast.best]?.rmse),'chart','Holdout'],['WAPE',forecast.metrics[forecast.best]?.wape==null?'—':fmt(forecast.metrics[forecast.best].wape)+'%','sliders','Holdout']]}/>
 <h3>Forecast horizon</h3><Plot data={forecast.daily} label="Forecast demand"/>
 <h3>Actual vs predicted demand</h3><Comparison data={forecast.actual_vs_predicted}/>
 <details><summary>Recent historical demand</summary><Plot data={forecast.history}/></details>
 <p>{forecast.backtest_folds} backtest folds · {forecast.missing_days} missing days excluded from scoring</p></>:<p>No eligible product forecasts are available.</p>}
 </Panel>
 {forecast&&<Panel title="Model comparison" subtitle="Held-out test metrics for the selected product. Lower error is better.">
 <DataTable rows={Object.entries(forecast.metrics).map(([model,m])=>({model,...m}))} columns={[
 {key:'model',label:'Model',render:v=><>{human(v)} {v===forecast.best&&<Badge tone="good">Selected</Badge>}</>},
 ...['mae','rmse','mape','wape','bias','observations'].map(k=>({key:k,label:k==='observations'?'Observations':k.toUpperCase()}))]}/>
 <details><summary>Validation metrics used for model selection</summary><pre>{JSON.stringify(forecast.validation_metrics,null,2)}</pre></details>
 {forecast.horizon_metrics&&<details><summary>Requested-horizon holdout metrics</summary><pre>{JSON.stringify(forecast.horizon_metrics,null,2)}</pre></details>}
 {forecast.trained_at&&<p>Last trained {new Date(forecast.trained_at).toLocaleString()}</p>}
 </Panel>}
 <Panel title="Product forecast table" subtitle="Select a product to inspect its forecast and model comparison.">
 <DataTable rows={products.map(p=>({id:p.id,best:p.best,total:p.total}))} columns={[
 {key:'id',label:'Product',render:v=><button className="text-button" onClick={()=>setSelected(v)}>{v}</button>},
 {key:'best',label:'Model',render:human},{key:'total',label:'Forecast units'}]}/>
 {run.skipped?.length>0&&<details><summary>{run.skipped.length} products skipped</summary>{run.skipped.map(s=><p key={s.product_id}>{s.product_id} · {s.reason} · {s.observed_days} observed days</p>)}</details>}
 </Panel></>}
 </>
}
export function Inventory({dataset,run,onForecast}) {
 const rec=run?.recommendations||[]
 const knownValues=rec.filter(r=>r.inventory_value!=null)
 return !run||!rec.length?<Empty icon="box" title="Inventory plan not available" text="Train a forecast first. Map inventory on hand and lead time in your dataset to support stock decisions. Unknown inputs remain unknown." action={<button className="primary" onClick={onForecast}><Icon name="chart" size={17}/>Open forecasts</button>}/> : <>
 <Kpis items={[[ 'Products assessed',rec.length,'box'],['Reorder now',rec.filter(r=>r.action==='Reorder now').length,'layers'],
 ['High / critical risk',rec.filter(r=>['High','Critical'].includes(r.risk)).length,'alert','', 'amber'],
 ['Forecast demand',rec.reduce((s,r)=>s+r.forecast,0),'activity']]}/>
 {rec.some(r=>r.stock==null)&&<div className="banner warning"><Icon name="alert"/><span>Stock is unknown for {rec.filter(r=>r.stock==null).length} products. Map stock or provide overrides in Forecasts.</span></div>}
 <Panel title="Inventory recommendations" subtitle="Risk and reorder decisions calculated from the saved forecast."
 action={<LinkButton href={'/api/datasets/'+dataset.id+'/results.csv'}>Export inventory results</LinkButton>}>
 <div className="summary-row"><div><small>Known on-hand stock</small><strong>{rec.some(r=>r.stock!=null)?fmt(rec.reduce((s,r)=>s+(r.stock??0),0)):'—'}</strong></div>
 <div><small>Estimated inventory value</small><strong>{knownValues.length?fmt(knownValues.reduce((s,r)=>s+r.inventory_value,0)):'—'}</strong></div>
 <div><small>Unknown stock</small><strong>{rec.filter(r=>r.stock==null).length}</strong></div>
 <div><small>Excess inventory</small><strong>{rec.filter(r=>r.action==='Reduce excess inventory').length}</strong></div></div>
 <p>Inventory position includes incoming orders and backorders when known. Otherwise, planning uses the on-hand proxy.</p>
 </Panel>
 <Panel title="Product inventory plan" subtitle="Filter by risk and sort columns to prioritize decisions."><InventoryTable rows={rec}/></Panel>
 <Panel title="Planning basis" subtitle="Review the inputs and reasons behind each recommendation.">
 {rec.map(r=><details key={r.product_id}><summary>{r.product_id} · {r.action}</summary><p>{r.reason}</p><p>{r.risk_explanation}</p>{r.inventory_warning&&<p className="error">{r.inventory_warning}</p>}
 <div className="source-list">{Object.entries(r.input_sources||{}).map(([k,v])=><span key={k}>{human(k)} · {v}</span>)}</div></details>)}
 </Panel></>
}
