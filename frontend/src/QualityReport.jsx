import React from 'react'

export default function QualityReport({quality, datasetId}) {
 if (!quality) return null
 return <section><h2>Data quality</h2><p>{quality.date_start} to {quality.date_end}</p>
 {quality.source_unavailable?<p>Original source diagnostics are unavailable for this older workspace.</p>:
 <p>Source duplicates: {quality.source_duplicates} · Invalid dates: {quality.invalid_dates} · Invalid quantities: {quality.invalid_quantities} · Cancelled or returned: {quality.cancelled_or_return_rows} · Negative quantities: {quality.negative_rows}</p>}
 <p>Missing days are unknown. Recorded zero days are scored as zero. Large sales are retained.</p>
 {datasetId&&!quality.source_unavailable&&<a className="primary" href={'/api/datasets/'+datasetId+'/adjustments.csv'}>Export adjustments</a>}
 <div className="scroll"><table><thead><tr>{['Product','Observed days','Missing days','Zero days','Large days','Coverage','Forecast eligibility'].map(t=><th key={t}>{t}</th>)}</tr></thead>
 <tbody>{quality.products.map(p=><tr key={p.product_id}><td>{p.product_id}</td><td>{p.observed_days}</td><td>{p.missing_days}</td><td>{p.zero_days}</td><td>{p.large_days}</td><td>{(100*p.observed_frequency).toFixed(1)}%</td><td>{p.preliminary_eligible?'Preliminary':'Insufficient'}</td></tr>)}</tbody></table></div>
 </section>
}
