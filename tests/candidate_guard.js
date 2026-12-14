// Exercise the Web import handler without touching persistent storage.
const assert = require('node:assert/strict');
const html = require('node:fs').readFileSync('index.html','utf8');
const section = (a,b) => html.slice(html.indexOf(a),html.indexOf(b,html.indexOf(a)));
const code = section('function ticks(', 'function pack(') +
 section('function missingMaterial(', 'function bundleLimit(') +
 section('function addFound(', "$('manualOCR').onclick");
const run = new Function('found','st','replace',code+`
 let writes=0, asks=0, message='';
 const save=v=>{writes++;st=v;return true}, confirm=()=>{asks++;return true},
 alert=v=>message=v, $=()=>({}), msg=()=>{}, drawImp=msg, drawParts=msg, drawSpecs=msg, calc=msg;
 addFound(replace);
 return {writes,asks,message,st};
`);
const initial={parts:[{s:'S',n:'old',q:2,l:100}],specs:{S:{mat:'M'}},units:2,inventory:[],history:[]};
const row={spec:'S',material:'M',length:'100.125',qty:3,add:'0.001',use:true,verified:true};
for(const replace of [true,false]){
 const legacy={...initial,parts:[],specs:{S:{mat:"",rem:"1500"}}};
 const blocked=run([{...row}],structuredClone(legacy),replace);
 assert.equal(blocked.writes,0);
 assert.deepEqual(blocked.st,legacy);
 for(const patch of [{length:'0.0001'},{add:'1.2345'},{add:''},{material:'N'},{verified:false},{qty:0},{qty:9998}]){
  const result=run([{...row},{...row,...patch}],structuredClone(initial),replace);
  assert.equal(result.asks,0,JSON.stringify(patch));
  assert.equal(result.writes,0);
  assert.ok(result.message);
  assert.deepEqual(result.st,initial);
 }
 const result=run([{...row,qty:replace?10000:9998}],structuredClone(initial),replace);
 assert.equal(result.writes,1);
 assert.equal(result.st.parts.length,replace?1:2);
 assert.equal(result.st.parts.at(-1).a,0.001);
 assert.equal(result.st.parts.at(-1).l,100.125);
}
console.log('PASS 18 candidate import cases');
