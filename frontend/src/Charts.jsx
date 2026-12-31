import React from 'react'
import {ResponsiveContainer,AreaChart,Area,BarChart,Bar,LineChart,Line,XAxis,YAxis,Tooltip,CartesianGrid,PieChart,Pie,Cell} from 'recharts'
import {fmt,Panel,Icon,Badge,Kpis,DataTable,LinkButton,human} from './ui'

const colors=['#147e72','#35a697','#69bdb0','#91d0c4','#b8ded7','#487d89','#719aa3','#9db9bf']
const axis={fontSize:11,fill:'var(--chart-axis)'}
const short=n=>new Intl.NumberFormat(undefined,{notation:'compact',maximumFractionDigits:1}).format(n)
function Tip({active,payload,label}) {
 if(!active||!payload?.length)return null
 return <div className="chart-tip"><strong>{label}</strong>{payload.map((p,i)=><div key={i}><span style={{background:p.color||p.fill}}/>{p.name}: {fmt(p.value)}</div>)}</div>
}
export function Plot({data=[],x='date',kind='area',dataKey='demand',label='Units sold'}) {
 if(!data.length)return <div className="chart-empty">No chart data available.</div>
 const Chart=kind==='bar'?BarChart:AreaChart
 return <div className="plot"><ResponsiveContainer width="100%" height="100%">
 <Chart data={data} margin={{top:12,right:10,left:0,bottom:0}}>
 {kind==='area'&&<defs><linearGradient id={'fill-'+x+dataKey} x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#36a594" stopOpacity=".32"/><stop offset="100%" stopColor="#36a594" stopOpacity=".025"/></linearGradient></defs>}
 <CartesianGrid stroke="var(--chart-grid)" strokeDasharray="3 4" vertical={false}/>
 <XAxis dataKey={x} tick={axis} axisLine={false} tickLine={false} minTickGap={28} dy={8}/>
 <YAxis tick={axis} axisLine={false} tickLine={false} tickFormatter={short} width={48}/>
 <Tooltip content={<Tip/>} cursor={{stroke:'var(--chart-cursor)',strokeDasharray:'3 3'}}/>
 {kind==='bar'?<Bar dataKey={dataKey} name={label} fill="#258d80" radius={[5,5,0,0]} maxBarSize={34}/>:<Area type="monotone" dataKey={dataKey} name={label} stroke="#168575" strokeWidth={2.5} fill={'url(#fill-'+x+dataKey+')'} dot={false} activeDot={{r:4}}/>}
 </Chart></ResponsiveContainer></div>
}
export function Comparison({data=[]}) {
 if(!data.length)return <div className="chart-empty">No held-out observations available.</div>
 return <><div className="legend"><span><i style={{background:'#168575'}}/>Actual</span><span><i style={{background:'#d18a3d'}}/>Predicted</span></div>
 <div className="plot"><ResponsiveContainer width="100%" height="100%"><LineChart data={data} margin={{top:10,right:12,left:0,bottom:0}}>
 <CartesianGrid stroke="var(--chart-grid)" strokeDasharray="3 4" vertical={false}/><XAxis dataKey="date" tick={axis} minTickGap={28} axisLine={false} tickLine={false}/>
 <YAxis tick={axis} tickFormatter={short} width={48} axisLine={false} tickLine={false}/><Tooltip content={<Tip/>}/>
 <Line name="Actual" dataKey="actual" stroke="#168575" strokeWidth={2.5} dot={false}/><Line name="Predicted" dataKey="predicted" stroke="#d18a3d" strokeWidth={2.5} dot={false}/>
 </LineChart></ResponsiveContainer></div></>
}
function Leaders({data}) {
 const items=data.slice(0,7), max=Math.max(1,...items.map(p=>p.demand))
 return <div className="leaders">{items.map((p,i)=><div className="leader" key={p.product_id}>
 <div><span><em>{String(i+1).padStart(2,'0')}</em>{p.product_id}</span><strong>{fmt(p.demand)}</strong></div>
 <div className="track"><span style={{width:(100*p.demand/max)+'%'}}/></div></div>)}</div>
}
function Mix({data}) {
 const sorted=[...data].sort((a,b)=>b.demand-a.demand)
 const items=sorted.slice(0,7)
 if(sorted.length>7)items.push({category:'Other',demand:sorted.slice(7).reduce((s,p)=>s+p.demand,0)})
 const total=items.reduce((s,p)=>s+p.demand,0)
 if(!total)return <div className="chart-empty">No category demand available.</div>
 return <div className="mix"><div className="donut"><ResponsiveContainer width="100%" height="100%"><PieChart>
 <Pie data={items} dataKey="demand" nameKey="category" innerRadius="62%" outerRadius="91%" paddingAngle={2} stroke="none">
 {items.map((p,i)=><Cell key={i} fill={colors[i%colors.length]}/>)}</Pie><Tooltip content={<Tip/>}/></PieChart></ResponsiveContainer>
 <div className="donut-center"><strong>{fmt(total)}</strong><small>Units</small></div></div>
 <div className="mix-list">{items.map((p,i)=><div key={i}><span><i style={{background:colors[i%colors.length]}}/>{p.category}</span><strong>{(100*p.demand/total).toFixed(1)}%</strong></div>)}</div></div>
}
export function Overview({dataset,run,onLibrary,onInventory,onForecast}) {
 const o=dataset.overview, q=dataset.validation?.quality?.products||[]
 const sparse=q.filter(p=>!p.preliminary_eligible||p.observed_frequency<.5).length
 const leading=o.products[0]
 return <>
 <div className="dataset-strip"><div className="strip-icon"><Icon name="database"/></div><div><small>ACTIVE DATASET</small><strong>{dataset.name}</strong></div>
 <div className="strip-date"><Icon name="calendar" size={17}/>{o.stats.start} <span>–</span> {o.stats.end}</div>
 <button className="text-button" onClick={onLibrary}>View library <Icon name="arrow" size={15}/></button></div>
 <Kpis items={[[ 'Products',o.stats.products,'box','Distinct product IDs'],['Units sold',o.stats.demand,'activity','Total recorded demand'],['Valid records',o.stats.rows,'file','Processed rows'],['Outliers',o.stats.outliers,'alert','Above 99th percentile','amber']]}/>
 {sparse>0&&<div className="banner warning"><Icon name="alert" size={19}/><span><strong>Data coverage needs attention.</strong> {fmt(sparse)} products have sparse or insufficient history.</span><button className="text-button" onClick={onLibrary}>Review data <Icon name="arrow" size={15}/></button></div>}
 <div className="dashboard-grid">
 <Panel title="Historical demand" subtitle="Daily units sold across the active dataset" className="history-panel" action={<Badge tone="good"><i className="dot"/>Daily</Badge>}>
 <Plot data={o.trend}/></Panel>
 <Panel title="Leading products" subtitle="Ranked by total units sold"><Leaders data={o.products}/></Panel>
 <Panel title="Monthly demand" subtitle="Demand by calendar month"><Plot data={o.monthly} x="month" kind="bar"/></Panel>
 <Panel title="Category mix" subtitle="Share of recorded units"><Mix data={o.categories}/></Panel>
 <Panel title="Weekly demand" subtitle="Weekly totals across all products" className="wide"><Plot data={o.weekly} x="week" kind="bar"/></Panel>
 </div>
 <Panel title="Insights" subtitle="Observations from the active dataset" className="insights">
 <div className="insight-row"><span className="icon-tile"><Icon name="spark"/></span><div><strong>Leading product</strong><p>{leading?leading.product_id+' accounts for '+(o.stats.demand?100*leading.demand/o.stats.demand:0).toFixed(1)+'% of recorded units.':'No product demand is available.'}</p></div></div>
 {run&&<div className="insight-row"><span className="icon-tile"><Icon name="box"/></span><div><strong>Inventory planning</strong><p>{run.recommendations.filter(r=>r.action==='Reorder now').length} assessed products are marked for immediate reorder.</p></div><button className="text-button" onClick={onInventory}>View inventory <Icon name="arrow" size={15}/></button></div>}
 </Panel>
 {run&&<Panel title="Forecast and inventory results" subtitle={run.horizon+'-day forecast across '+run.recommendations.length+' assessed products'}
 action={<LinkButton href={'/api/datasets/'+dataset.id+'/forecasts.csv'}>Export forecasts</LinkButton>}>
 {run.evaluation_summary?.selected&&<p>Requested-horizon pooled WAPE {fmt(run.evaluation_summary.selected.wape)}% · MAE {fmt(run.evaluation_summary.selected.mae)} · {fmt(run.evaluation_summary.selected.observations)} observed product-days</p>}
 <p>Selected models · {Object.entries(Object.values(run.products).reduce((a,p)=>{a[p.best]=(a[p.best]||0)+1;return a},{})).map(([name,count])=>human(name)+' ('+count+')').join(' · ')}</p>
 <DataTable rows={run.recommendations} columns={[
 {key:'product_id',label:'Product',render:v=><button className="text-button" onClick={()=>onForecast(v)}>{v}</button>},
 {key:'forecast',label:'Forecast'},{key:'stock',label:'Stock'},{key:'risk',label:'Risk'},{key:'action',label:'Action'}]}/>
 </Panel>}
 </>
}
