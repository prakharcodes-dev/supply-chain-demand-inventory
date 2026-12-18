import React, {useState} from 'react'

const groups = ['Identification','Forecasting target','Potential forecasting features','Inventory inputs','Descriptive attributes']
const labels = {demand:'Demand target (units sold)', date:'Date', product_id:'Product ID',
 unit_price:'Unit price', inventory_on_hand:'Inventory on hand', lead_time_days:'Lead time days',
 ordering_cost:'Ordering cost', holding_cost_per_unit_year:'Annual holding cost per unit',
 supplier_id:'Supplier ID', category:'Category'}

export default function DataConfiguration({inspection, initialMapping, pending, onConfirm, onCancel, busy, overview, validation}) {
 const [mapping,setMapping] = useState(initialMapping || inspection?.mapping || {})
 if (!inspection) return <section><h2>Dataset understanding</h2><p>Upload a dataset to inspect its columns.</p></section>
 const stats = overview?.stats
 return <>
 <section><h2>Dataset understanding</h2><p>{inspection.name || 'UCI Online Retail sample'}</p>
 <div className="cards">{[['Source rows',inspection.rows],['Source columns',inspection.column_count],
 ['Unique products',stats?.products ?? 'After mapping'],['Duplicate rows',inspection.duplicates]].map(([k,v])=>
 <div className="card" key={k}><small>{k}</small><strong>{v}</strong></div>)}</div>
 {stats&&<p>Date range · {stats.start} to {stats.end}</p>}
 {inspection.warnings.map(w=><p className="error" key={w}>{w}</p>)}
 {validation&&<><p>Removed rows · {validation.removed_rows} · Repeated product dates · {validation.repeated_product_dates}</p>
 <p>Missing product days within observed ranges · {validation.missing_product_days}. Missing targets are excluded from scoring. Past values are carried forward for lag features.</p>
 {validation.warnings?.map(w=><p className="error" key={w}>{w}</p>)}</>}
 </section>
 <section><h2>Column mapping</h2><p>Review each role. Select the matching source column or leave optional roles unused.</p>
 {groups.map(group=><div key={group}><h3 className="mapping-title">{group}</h3><div className="fields">
 {Object.entries(inspection.roles).filter(([,s])=>s.group===group).map(([role,s])=><label key={role}>
 {labels[role]||role}{s.required?' *':''}
 <select disabled={!pending||busy} value={mapping[role]||''} onChange={e=>setMapping({...mapping,[role]:e.target.value||null})}>
 <option value="">{s.required?'Select column':'Unused'}</option>
 {inspection.columns.map(c=><option key={c} value={c}>{c}</option>)}
 </select></label>)}</div></div>)}
 <p>Demand is the target. Inventory and cost fields are used for planning. Price is recorded for inspection and excluded from forecasting because future prices are unknown.</p>
 {pending?<><button className="primary" disabled={busy} onClick={()=>onConfirm(mapping)}>Confirm mapping and validate</button><button onClick={onCancel}>Cancel</button></>:<p>Mapping confirmed. Upload the file again to change it.</p>}
 </section>
 <section><h2>Source column quality</h2><div className="scroll"><table><thead><tr><th>Column</th><th>Missing</th><th>Example values</th></tr></thead>
 <tbody>{inspection.column_stats.map(c=><tr key={c.name}><td>{c.name}</td><td>{c.missing}</td><td>{c.examples.join(' · ')}</td></tr>)}</tbody></table></div></section>
 </>
}
