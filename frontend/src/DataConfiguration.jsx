import React, {useState} from 'react'
import QualityReport from './QualityReport'
import {Panel,Kpis,Badge,DataTable,Empty,Icon,human} from './ui'

const groups = ['Identification','Forecasting target','Potential forecasting features','Inventory inputs','Descriptive attributes','Transaction handling']
const labels = {demand:'Demand target (units sold)', date:'Date', product_id:'Product ID',
 location_id:'Warehouse / location',
 unit_price:'Unit price', inventory_on_hand:'Inventory on hand', lead_time_days:'Lead time days',
 ordering_cost:'Ordering cost', holding_cost_per_unit_year:'Annual holding cost per unit',
 incoming_orders:'Incoming orders',backorders:'Backorders',available_inventory:'Available inventory',unit_cost:'Unit cost',
 supplier_id:'Supplier ID', category:'Category'}

export default function DataConfiguration({inspection, initialMapping, pending, onConfirm, onCancel, busy, overview, validation, datasetId}) {
 const [mapping,setMapping] = useState(initialMapping || inspection?.mapping || {})
 const [policy,setPolicy] = useState('unknown')
 if (!inspection) return <Empty title="No dataset to configure" text="Upload a CSV or XLSX file to inspect and map its columns."/>
 const stats = overview?.stats
 const missing=Object.entries(inspection.roles).filter(([role,s])=>s.required&&!mapping[role])
 const duplicates=Object.values(mapping).filter(Boolean).filter((v,i,a)=>a.indexOf(v)!==i)
 const required=Object.entries(inspection.roles).filter(([,s])=>s.required)
 const needsReview=!!inspection.review_required||missing.length>0||duplicates.length>0
 const prep=inspection.preparation||{}
 const mappedName=role=>mapping[role]||'not identified'
 function useSuggestion(role,column) {
  if (Object.entries(mapping).some(([key,value])=>key!==role&&value===column)) return
  setMapping(current=>({...current,[role]:column}))
 }
 return <>
 {pending&&<Panel title="SupplyIQ understands this file" subtitle="We identified the fields for demand forecasting and inventory planning. You do not need to rename the columns in your file."
 action={<Badge tone={missing.length?'warning':'good'}>{required.length-missing.length} of {required.length} required fields identified</Badge>}>
 <p>We’ll forecast <strong>{mappedName('demand')}</strong> by date using <strong>{mappedName('product_id')}</strong>{mapping.location_id?` at each ${labels.location_id.toLowerCase()}`:''}. Forecast and baseline columns are ignored as targets so the model learns from historical demand.</p>
 {prep.location_column&&prep.locations?.length>0&&<p><strong>Locations found:</strong> {prep.locations.join(', ')}. SupplyIQ will keep each product and location as its own planning series, and combine same-day rows within that series.</p>}
 {!prep.location_column&&prep.will_roll_up&&<p>We found multiple rows for some product and date combinations. SupplyIQ will add their demand together so the forecast uses one daily total per product.</p>}
 {!prep.will_roll_up&&<p>We found one record per product and date. No daily demand roll-up is needed.</p>}
 <p><strong>Optional planning data:</strong> {mapping.inventory_on_hand?`stock from ${mapping.inventory_on_hand}`:'no stock column identified'}{mapping.lead_time_days?`, lead time from ${mapping.lead_time_days}`:''}. You can still run demand forecasts if stock information is missing.</p>
 {needsReview&&<p className="banner warning">A required field or a column match needs your attention below before this file can be analyzed.</p>}
 {inspection.warnings.map(w=><p className="banner warning" key={w}>{w}</p>)}
 {inspection.source?.sheet&&<p>Worksheet · {inspection.source.sheet} · Header row {inspection.source.header_row}</p>}
 {needsReview&&<div className="review-fields">{required.map(([role])=>{
  const suggestion=inspection.suggestions?.[role]?.[0], selected=mapping[role]
  return <div className="review-field" key={role}><strong>{labels[role]||human(role)}</strong>
  <Badge tone={selected?'good':'warning'}>{selected?'Mapped':'Needs review'}</Badge>
  <p>{selected||suggestion?.column||'No match detected'}</p>
  {!selected&&suggestion&&<button className="text-button" onClick={()=>useSuggestion(role,suggestion.column)}>Use suggestion · {suggestion.reason}</button>}
  </div>
 })}</div>}
 </Panel>}
 <Panel title="Dataset understanding" subtitle={inspection.name || 'UCI Online Retail sample'}>
 <Kpis items={[[ 'Source rows',inspection.rows,'file'],['Source columns',inspection.column_count,'layers'],
 ['Unique products',stats?.products ?? 'After mapping','box'],['Duplicate rows',inspection.duplicates,'database']]}/>
 {stats&&<p>Date range · {stats.start} to {stats.end}</p>}
 {inspection.warnings.filter(w=>!pending||missing.length>0||w.startsWith('Multiple columns')).map(w=><p className="banner warning" key={w}>{w}</p>)}
 {validation&&<><p>Prepared {validation.input_rows} source rows into {validation.mapped_rows} valid mapped rows. Combined {validation.rolled_up_rows||0} same-day rows; final repeated product dates · {validation.repeated_product_dates}.</p>
 {validation.location_count>0&&<p>Planning locations · {validation.location_count}. Each location remains a separate product series.</p>}
 {Object.values(validation.conflicting_inventory_snapshots||{}).some(Boolean)&&<p className="banner warning">Some same-day stock snapshots disagree. SupplyIQ marked those stock values unknown so it will not make a recommendation from conflicting inventory data.</p>}
 <p>Missing product days within observed ranges · {validation.missing_product_days}. Missing targets are excluded from scoring. Past values are carried forward for lag features.</p>
 {validation.warnings?.map(w=><p className="error" key={w}>{w}</p>)}</>}
 </Panel>
 {validation&&<QualityReport quality={validation.quality} datasetId={datasetId}/>}
 <details className="mapping-group" open={needsReview}>
 <summary className="mapping-title"><span>↗</span>{needsReview?'Review fields that need attention':'Change or review column matches'}</summary>
 <Panel title="Column matches" subtitle="SupplyIQ selected these fields automatically. Change a selection only if the description above does not match your data."
 action={<Badge tone={missing.length||duplicates.length?'warning':'good'}>{missing.length||duplicates.length?'Needs attention':'Ready'}</Badge>}>
 {groups.map((group,i)=><details className="mapping-group" key={group} open={i<2}><summary className="mapping-title"><span>{String(i+1).padStart(2,'0')}</span>{group}</summary><div className="fields">
 {Object.entries(inspection.roles).filter(([,s])=>s.group===group).map(([role,s])=><label key={role}>
 <span>{labels[role]||human(role)} <small>{s.required?'Required':'Optional'}</small></span>
 <select disabled={!pending||busy} value={mapping[role]||''} onChange={e=>setMapping({...mapping,[role]:e.target.value||null})}>
 <option value="">{s.required?'Select column':'Unused'}</option>
 {inspection.columns.map(c=><option key={c} value={c}>{c}</option>)}
 </select>
 {pending&&mapping[role]&&<small className="field-hint">
 {inspection.suggestions?.[role]?.find(c=>c.column===mapping[role])?.reason||'Manually selected'} ·
 {' '}{inspection.column_stats.find(c=>c.name===mapping[role])?.examples.join(' · ')||'No sample values'}</small>}
 {pending&&!mapping[role]&&inspection.suggestions?.[role]?.length>0&&<small className="field-hint">Suggested · {inspection.suggestions[role].map(c=>c.column+' ('+c.reason+')').join(' · ')}</small>}
 </label>)}</div></details>)}
 <p>Demand is the target. Inventory and cost fields are used for planning. Price is recorded for inspection and excluded from forecasting because future prices are unknown.</p>
 {pending?<><label className="policy">Missing inventory
 <select value={policy} onChange={e=>setPolicy(e.target.value)}>
 <option value="unknown">Keep unknown and omit stock decisions</option>
 <option value="assume">Use configured default stock</option></select></label>
 {duplicates.length>0&&<p className="error">Each source column can only be assigned once.</p>}
 <div className="actions"><button className="primary" aria-label="Confirm mapping and validate the dataset" disabled={busy||!!missing.length||!!duplicates.length} onClick={()=>onConfirm(mapping,policy)}>{needsReview?'Use selected fields and analyze':'Use this setup and analyze'}</button><button onClick={onCancel}>Cancel</button></div></>:<p>Mapping confirmed. Upload the file again to change it.</p>}
 </Panel></details>
 <Panel title="Source column quality" subtitle="Inspect missing values and examples from the source file.">
 <DataTable rows={inspection.column_stats.map(c=>({...c,examples:c.examples.join(' · ')}))} columns={[{key:'name',label:'Column'},{key:'missing',label:'Missing'},{key:'examples',label:'Example values'}]}/></Panel>
 </>
}
