import React from 'react'
import {Panel,DataTable,LinkButton,Badge,fmt} from './ui'

export default function QualityReport({quality, datasetId}) {
 if (!quality) return null
 return <Panel title="Data quality" subtitle={quality.date_start+' to '+quality.date_end}
 action={datasetId&&!quality.source_unavailable&&<LinkButton href={'/api/datasets/'+datasetId+'/adjustments.csv'}>Export adjustments</LinkButton>}>
 {quality.source_unavailable?<p>Original source diagnostics are unavailable for this older workspace.</p>:
 <p>Source duplicates: {quality.source_duplicates} · Invalid dates: {quality.invalid_dates} · Invalid quantities: {quality.invalid_quantities} · Cancelled or returned: {quality.cancelled_or_return_rows} · Negative quantities: {quality.negative_rows}</p>}
 <p>Missing days are unknown. Recorded zero days are scored as zero. Large sales are retained.</p>
 <DataTable rows={(quality.products||[]).map(p=>({...p,coverage:100*p.observed_frequency}))} columns={[
 {key:'product_id',label:'Product'},{key:'observed_days',label:'Observed days'},{key:'missing_days',label:'Missing days'},
 {key:'zero_days',label:'Zero days'},{key:'large_days',label:'Large days'},
 {key:'coverage',label:'Coverage',render:v=><div className="coverage"><span className="track"><span style={{width:v+'%'}}/></span>{fmt(v)}%</div>},
 {key:'preliminary_eligible',label:'Forecast eligibility',render:v=><Badge tone={v?'good':'warning'}>{v?'Preliminary':'Insufficient'}</Badge>}
 ]}/>
 </Panel>
}
