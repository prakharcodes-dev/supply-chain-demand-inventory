import React,{useState} from 'react'
import {DataTable,RiskBadge} from './ui'

const columns = [['product_id','Product'],['risk','Risk'],['action','Action'],['quantity','Order quantity'],
 ['stock','On hand'],['available_inventory','Available'],['forecast','Expected demand'],['lead_days','Lead days'],
 ['reorder_point','Reorder point'],['safety_stock','Safety stock'],['incoming_orders','Incoming'],['backorders','Backorders'],['inventory_position','Position'],
 ['lead_demand','Lead demand'],['eoq','EOQ'],['coverage_days','Coverage days'],['stockout_exposure','Exposure'],['inventory_value','Inventory value'],['reason','Reason']]
export default function InventoryTable({rows}) {
 const [risk,setRisk]=useState('All risks')
 const cols=columns.map(([key,label])=>({key,label,...(key==='risk'?{render:v=><RiskBadge risk={v}/>}:{})}))
 return <><div className="filter-line"><label><span>Risk severity</span><select value={risk} onChange={e=>setRisk(e.target.value)}>
 {['All risks','Critical','High','Medium','Low','Unknown'].map(v=><option key={v}>{v}</option>)}</select></label></div>
 <DataTable columns={cols} rows={risk==='All risks'?rows:rows.filter(r=>r.risk===risk)} empty="No matching inventory recommendations."/></>
}
