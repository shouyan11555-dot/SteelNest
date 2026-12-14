const assert=require('node:assert/strict');
const html=require('node:fs').readFileSync('index.html','utf8');
const code=html.slice(html.indexOf('function updateCandidateStatus('),html.indexOf('function addFound('));
let input;
const body={}, status={}, box={checked:true};
const nodes={imp:{tBodies:[body],addEventListener:(name,fn)=>{input=fn}},impres:{},candidateStatus:status};
const rows=[{use:false,verified:true},{use:false,verified:false}];
const draw=new Function('$','found','esc',code+';return drawImp')(k=>nodes[k],rows,String);
const change=(i,k,checked)=>input({target:{dataset:{i,k},checked,value:'300.25',closest:()=>({querySelector:()=>box})}});
function check(n,p){
 assert.ok(status.textContent.includes('選択 '+n+'・選択中の未照合 '+p));
 assert.ok(status.textContent.includes('已选 '+n+'・已选未核对 '+p));
}
draw();check(0,0);
change(0,'use',true);check(1,0);
change(1,'use',true);check(2,1);
change(0,'length');check(2,2);
assert.equal(box.checked,false);
change(1,'verified',true);check(2,1);
change(0,'use',false);check(1,0);
rows.length=0;draw();
assert.equal(status.textContent,'');
assert.equal(nodes.impres.hidden,true);
console.log('PASS bilingual review counters, edit resets, deselect and clear');
