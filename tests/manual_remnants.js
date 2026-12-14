// Run from repo root: node tests/manual_remnants.js
const assert=require('node:assert/strict');
const html=require('node:fs').readFileSync('index.html','utf8');
const section=(a,b)=>{const i=html.indexOf(a),j=html.indexOf(b,i);assert(i>=0&&j>i);return html.slice(i,j)};
const logic=section('function ticks(','function nestTable(')+section('function reading(','function showReading(')+section('$("remCommit").onclick',"$('backup').onclick");
const nodes={}, $=key=>nodes[key]??={};
const noop=()=>{}, review={open:true};
let st={parts:[{s:'A',n:'P',q:2,l:1000}],units:1,kerf:3,trim:1,minrem:300,reuse:true,
 specs:{A:{stock:6000,mat:'M',b:1,max:6,mode:'mix',rem:'1500.5×2, 1500.5, 800'}},
 inventory:[{id:'other',spec:'A',mat:'N',len:1500.5,qty:1}],history:[]};
let fail=true,draft;
const plan=new Function('$','review','canFinalize','getState','saveState','noop','uid',
 'let st=getState(),draft=getState(true);const save=v=>{if(!saveState(v))return false;st=v;return true},discardReview=()=>review.open=false,drawParts=noop,drawSpecs=noop,renderInventory=noop,calc=noop,syncTop=noop,sheet=()=>"report",confirm=()=>true,ids=[];'+logic+
 ';return ()=>{draft=getState(true);return plan("A")}')($,review,()=>true,isDraft=>isDraft?draft:st,v=>{if(fail)return false;st=v;return true},noop,(()=>{let id=0;return ()=>String(++id)})());
const original=JSON.stringify(st), result=plan();
assert.equal(result.total,2);
assert.equal(result.newLen,0);
draft={original,minimum:300,groups:result.pats.map(p=>({spec:'A',mat:'M',count:1,source:p.source,stock:p.stock,planned:p.left}))};
$('remRows').children=draft.groups.map(g=>({querySelectorAll:()=>[{value:String(g.planned),dataset:{}}]}));
plan();
$('remCommit').onclick();
assert.equal(JSON.stringify(st),original);
fail=false;
$('remCommit').onclick();
$('remCommit').onclick();
assert.equal(st.history.length,1);
assert.equal(st.inventory[0].qty,1);
assert.equal(st.inventory.filter(r=>r.len===496.5).length,2);
assert.equal(st.history[0].snapshot.specs.A.rem,'1500.5×2, 1500.5, 800');
assert.equal(st.specs.A.rem,'1500.5, 800');
$('history').onclick({target:{dataset:{load:'0'}}});
assert.equal(st.specs.A.rem,'1500.5, 800');
assert.equal(plan().newLen,6000);
console.log('PASS manual remnant consumption, retry, repeated commit and recall');
let edit;
$('spec').addEventListener=(_,fn)=>edit=(k,value)=>fn({target:{dataset:{s:'A',k},value}});
new Function('$','st','save','calc',section('$("spec").addEventListener("input"','$("spec").addEventListener("click"'))($,st,noop,noop);
edit('mat','');
edit('mat','N');
assert.match(plan().err,/手入力残材の材質/);
edit('rem','1500.5, 800, 900');
assert.match(plan().err,/手入力残材の材質/);
edit('mat','M');
assert.equal(plan().newLen,6000);
edit('mat','N');
edit('rem','');
edit('rem','1500.5×2');
assert.equal(plan().newLen,0);
edit('mat','M');
$('history').onclick({target:{dataset:{load:'0'}}});
assert.match(plan().err,/手入力残材の材質/);
console.log('PASS material change, partial edit, restore, re-entry and history');
