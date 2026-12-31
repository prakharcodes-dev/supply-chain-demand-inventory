import React, {useMemo, useState} from 'react'

const paths = {
 overview: <><rect x="3" y="3" width="8" height="8" rx="2"/><rect x="13" y="3" width="8" height="8" rx="2"/><rect x="3" y="13" width="8" height="8" rx="2"/><rect x="13" y="13" width="8" height="8" rx="2"/></>,
 database: <><ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v7c0 4 16 4 16 0V5M4 12v6c0 4 16 4 16 0v-6"/></>,
 sliders: <><path d="M4 6h9m4 0h3M4 12h3m4 0h9M4 18h10m4 0h2"/><circle cx="15" cy="6" r="2"/><circle cx="9" cy="12" r="2"/><circle cx="16" cy="18" r="2"/></>,
 chart: <><path d="M3 20h18M5 16l5-6 4 3 6-9"/><path d="M15 4h5v5"/></>,
 box: <><path d="m12 3 9 5-9 5-9-5 9-5Zm-9 5v9l9 5 9-5V8M12 13v9M7.5 5.5l9 5"/></>,
 upload: <><path d="M12 16V4m-5 5 5-5 5 5M4 16v4h16v-4"/></>,
 calendar: <><rect x="3" y="5" width="18" height="16" rx="3"/><path d="M7 3v4m10-4v4M3 10h18"/></>,
 layers: <><path d="m12 3 9 5-9 5-9-5 9-5Zm-9 9 9 5 9-5M3 16l9 5 9-5"/></>,
 activity: <path d="M2 12h5l3-8 4 16 3-8h5"/>,
 file: <><path d="M6 3h8l5 5v13H6zM14 3v6h5M9 13h7m-7 4h7"/></>,
 alert: <><path d="m12 3 10 18H2L12 3Z"/><path d="M12 9v5m0 3v1"/></>,
 check: <><circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/></>,
 search: <><circle cx="10" cy="10" r="6"/><path d="m15 15 5 5"/></>,
 download: <><path d="M12 3v12m-5-5 5 5 5-5M4 17v4h16v-4"/></>,
 spark: <><path d="m12 2 2.5 7.5L22 12l-7.5 2.5L12 22l-2.5-7.5L2 12l7.5-2.5L12 2Z"/></>,
 shield: <><path d="m12 3 8 3v6c0 5-4 8-8 10-4-2-8-5-8-10V6l8-3Z"/><path d="m8 12 3 3 5-6"/></>,
 arrow: <path d="M4 12h16m-6-6 6 6-6 6"/>,
 menu: <path d="M3 6h18M3 12h18M3 18h18"/>,
 clock: <><circle cx="12" cy="12" r="9"/><path d="M12 7v5l4 2"/></>,
 sun: <><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M4.93 4.93l1.42 1.42m11.3 11.3 1.42 1.42M2 12h2m16 0h2M4.93 19.07l1.42-1.42m11.3-11.3 1.42-1.42"/></>,
 moon: <path d="M20.5 14.5A8.5 8.5 0 0 1 9.5 3.5 8.5 8.5 0 1 0 20.5 14.5Z"/>,
 filter: <><path d="M3 5h18l-7 8v6l-4 2v-8L3 5Z"/></>
}
export function Icon({name, size=20, className=''}) {
 return <svg className={className} width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{paths[name]||paths.file}</svg>
}
export const fmt = n => n==null?'—':Number(n).toLocaleString(undefined,{maximumFractionDigits:1})
export const human = s => String(s||'').replaceAll('_',' ').replace(/^./,c=>c.toUpperCase())
export function Badge({children, tone='neutral'}) {return <span className={'badge '+tone}>{children}</span>}
export function Panel({title, subtitle, action, children, className=''}) {
 return <section className={'panel '+className}><div className="panel-head"><div><h2>{title}</h2>{subtitle&&<p>{subtitle}</p>}</div>{action}</div>{children}</section>
}
export function Kpis({items}) {
 return <div className="kpi-grid">{items.map(([label,value,icon,detail,tone],i)=><div className="kpi" key={label}>
  <div className="kpi-top"><span className={'icon-tile '+(tone||'tone-'+i)}><Icon name={icon}/></span><span className="kpi-index">0{i+1}</span></div>
  <div className="kpi-label">{label}</div><div className="kpi-value">{typeof value==='number'?fmt(value):value}</div>
  {detail&&<div className="kpi-detail">{detail}</div>}
 </div>)}</div>
}
export function Empty({icon='database', title, text, action}) {
 return <div className="empty"><span className="empty-icon"><Icon name={icon} size={26}/></span><h2>{title}</h2><p>{text}</p>{action}</div>
}
export function LinkButton({href,children}) {return <a className="button secondary" href={href}><Icon name="download" size={16}/>{children}</a>}
export function RiskBadge({risk}) {
 const tone={Critical:'danger',High:'danger',Medium:'warning',Low:'good',Unknown:'neutral'}[risk]||'neutral'
 return <Badge tone={tone}>{risk||'Unknown'}</Badge>
}
export function DataTable({columns, rows=[], pageSize=10, searchable=true, empty='No records to display.'}) {
 const [query,setQuery]=useState(''),[page,setPage]=useState(0),[sort,setSort]=useState(null)
 const filtered=useMemo(()=>{
  let result=rows.filter(r=>!query||columns.some(c=>String(r[c.key]??'').toLowerCase().includes(query.toLowerCase())))
  if(sort){const {key,dir}=sort;result=[...result].sort((a,b)=>{
   if(a[key]==null)return b[key]==null?0:1
   if(b[key]==null)return -1
   return (typeof a[key]==='number'&&typeof b[key]==='number'?a[key]-b[key]:String(a[key]).localeCompare(String(b[key]),undefined,{numeric:true}))*dir
  })}
  return result
 },[rows,columns,query,sort])
 const pages=Math.max(1,Math.ceil(filtered.length/pageSize)), current=Math.min(page,pages-1)
 return <div className="data-table">
 {searchable&&<div className="table-toolbar"><label className="search"><Icon name="search" size={17}/><input aria-label="Search table" placeholder="Search records…" value={query} onChange={e=>{setQuery(e.target.value);setPage(0)}}/></label><span className="muted">{fmt(filtered.length)} records</span></div>}
 <div className="scroll"><table><thead><tr>{columns.map(c=><th key={c.key} aria-sort={sort?.key===c.key?(sort.dir===1?'ascending':'descending'):'none'}>
 <button className="sort" onClick={()=>{setSort({key:c.key,dir:sort?.key===c.key?-sort.dir:1});setPage(0)}}>{c.label}<span>{sort?.key===c.key?(sort.dir===1?'↑':'↓'):'↕'}</span></button></th>)}</tr></thead>
 <tbody>{filtered.slice(current*pageSize,(current+1)*pageSize).map((r,i)=><tr key={(r.product_id||r.name||'row')+'-'+(current*pageSize+i)}>{columns.map(c=><td key={c.key}>{c.render?c.render(r[c.key],r):r[c.key]==null?'—':typeof r[c.key]==='number'?fmt(r[c.key]):String(r[c.key])}</td>)}</tr>)}</tbody></table></div>
 {!filtered.length&&<p className="table-empty">{empty}</p>}
 {pages>1&&<div className="pagination"><span>Page {current+1} of {pages}</span><div><button disabled={!current} onClick={()=>setPage(current-1)}>Previous</button><button disabled={current>=pages-1} onClick={()=>setPage(current+1)}>Next</button></div></div>}
 </div>
}
