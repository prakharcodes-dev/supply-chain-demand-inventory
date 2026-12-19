import React from 'react'

const columns = ['product_id','stock','available_inventory','incoming_orders','backorders','inventory_position',
 'forecast','lead_demand','reorder_point','safety_stock','eoq','quantity','coverage_days','stockout_exposure',
 'inventory_value','risk','action','reason']
const titles = ['Product','On hand','Available','Incoming','Backorders','Position','Forecast','Lead demand',
 'ROP','Safety','EOQ','Order qty','Coverage days','Exposure','Inventory value','Risk','Action','Reason']
export default function InventoryTable({rows}) {
 if (!rows.length) return <p>No inventory recommendations are available.</p>
 return <div className="scroll"><table><thead><tr>{titles.map(t=><th key={t}>{t}</th>)}</tr></thead>
 <tbody>{rows.map(r=><tr key={r.product_id}>{columns.map(k=><td key={k}>
 {r[k]==null?'—':typeof r[k]==='number'?r[k].toLocaleString(undefined,{maximumFractionDigits:1}):r[k]}
 </td>)}</tr>)}</tbody></table></div>
}
