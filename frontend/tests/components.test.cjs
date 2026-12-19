const {test,after}=require('node:test')
const assert=require('node:assert/strict')
const React=require('react')
const {renderToStaticMarkup}=require('react-dom/server')
const {createServer}=require('vite')
const react=require('@vitejs/plugin-react').default
let server
async function component(path) {
 if (!server) server=await createServer({configFile:false,plugins:[react()],
  server:{middlewareMode:true},optimizeDeps:{disabled:true}})
 return (await server.ssrLoadModule(path)).default
}
after(async()=>{if(server) await server.close()})
test('mapping review shows unknown inventory policy',async()=>{
 const Component=await component('/src/DataConfiguration.jsx')
 const inspection={name:'fixture.csv',rows:2,column_count:3,duplicates:0,
 columns:['date','product_id','units_sold'],mapping:{date:'date',product_id:'product_id',demand:'units_sold'},
 roles:{date:{group:'Identification',required:true},product_id:{group:'Identification',required:true},
 demand:{group:'Forecasting target',required:true}},warnings:[],column_stats:[]}
 const html=renderToStaticMarkup(React.createElement(Component,{inspection,pending:true}))
 assert.match(html,/Confirm mapping and validate/)
 assert.match(html,/Keep unknown and omit stock decisions/)
})
test('inventory display distinguishes unknown from zero',async()=>{
 const Component=await component('/src/InventoryTable.jsx')
 const html=renderToStaticMarkup(React.createElement(Component,{rows:[
  {product_id:'A',stock:0,quantity:null,risk:'Unknown',action:'Insufficient information'}]}))
 assert.match(html,/Insufficient information/)
 assert.match(html,/>0<\/td>/)
 assert.match(html,/—/)
})
test('quality report distinguishes missing and zero days',async()=>{
 const Component=await component('/src/QualityReport.jsx')
 const html=renderToStaticMarkup(React.createElement(Component,{quality:{
  date_start:'2024-01-01',date_end:'2024-02-01',source_duplicates:2,invalid_dates:1,
  invalid_quantities:0,cancelled_or_return_rows:1,negative_rows:1,
  products:[{product_id:'A',observed_days:20,missing_days:12,zero_days:3,
   large_days:1,observed_frequency:.625,preliminary_eligible:true}]}}))
 assert.match(html,/62.5%/)
 assert.match(html,/Recorded zero days are scored as zero/)
 assert.match(html,/Source duplicates: 2/)
})
