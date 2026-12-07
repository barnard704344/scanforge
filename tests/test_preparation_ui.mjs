// Actual before/after handlers: read-only comparison, camera preservation and stale responses.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const THREE=await import('../tribuutscan/web/three.module.min.js');
const html=fs.readFileSync(new URL('../tribuutscan/web/index.html',import.meta.url),'utf8');
const source=html.slice(html.indexOf('function closeBefore(){'),html.indexOf('async function poll()'));
function fixture(){
 const elements=new Map(),messages=[];
 const $=id=>{if(!elements.has(id))elements.set(id,{dataset:{},children:[],replaceChildren(){this.children=[];},append(node){this.children.push(node);}});return elements.get(id);};
 const n=3,buf=new ArrayBuffer(8+n*12+n*3+3);new Uint32Array(buf,0,2).set([n,0]);new Float32Array(buf,8,9).set([0,0,0,1,0,0,0,1,0]);new Uint8Array(buf,44,9).fill(150);
 const context={THREE,Float32Array,Uint32Array,Uint8Array,URLSearchParams,Error,Array,scene:new THREE.Scene(),material:new THREE.PointsMaterial(),beforeView:null,comparisonKind:null,baseReview:null,reviewLoading:false,reviewEpoch:0,busy:false,
 document:{createElement:()=>({})},camera:new THREE.PerspectiveCamera(),controls:{target:new THREE.Vector3(),update(){}},lastInfo:{name:'working-scan',version:'v1',before:'before-v1',phase:'done'},clearLasso(){},closeCrop(){},showWhich(){},updateTools(){},status:(message,error)=>messages.push({message,error}),$,
 cleanupAction:operation=>operation,runAction:operation=>operation,host:async()=>({areas:[{id:'a'.repeat(24),points:3,center:[0,0,0],bounds:[[0,0,0],[1,1,0]]},{id:'b'.repeat(24),points:3,center:[0,0,0],bounds:[[0,0,0],[1,1,0]]}]}),fetch:async()=>({ok:true,arrayBuffer:async()=>buf})};
 vm.createContext(context);vm.runInContext(source,context);return {context,$,messages};
}
{
 const {context:c,$,messages}=fixture();const original=c.lastInfo;
 await $('preparation-before').onclick();assert.equal(c.busy,true);assert.ok(c.beforeView);assert.equal(c.beforeView.geometry.attributes.position.count,3);
 assert.equal(c.lastInfo,original);assert.match(messages.at(-1).message,/read-only/);
 const geometry=c.beforeView.geometry;let disposed=false;geometry.addEventListener('dispose',()=>disposed=true);
 await $('preparation-before').onclick();assert.equal(c.beforeView,null);assert.equal(c.busy,false);assert.ok(disposed);
 assert.equal($('preparation-undo').onclick(),'restore-preparation');assert.equal($('preparation-base').onclick(),'base-on');
}
{
 const {context:c,$,messages}=fixture();c.fetch=async()=>{c.lastInfo={...c.lastInfo,name:'another-scan'};return {ok:true,arrayBuffer:async()=>new ArrayBuffer(8)};};
 await $('preparation-before').onclick();assert.equal(c.beforeView,null);assert.equal(c.busy,false);assert.equal(messages.at(-1).error,true);
}
{
 const {context:c,$}=fixture();c.lastInfo.phase='optimising';c.fetch=()=>{throw Error('Must not compare while processing');};
 await $('preparation-before').onclick();assert.equal(c.beforeView,null);assert.equal(c.busy,false);
}
{
 const {context:c,$,messages}=fixture();await $('preparation-review').onclick();
 assert.equal(c.comparisonKind,'review');assert.equal(c.busy,true);assert.equal(c.beforeView.material.depthTest,false);
 assert.match(messages.at(-1).message,/choose Keep as model or Remove as base/);await $('preparation-review').onclick();assert.equal(c.beforeView,null);assert.equal(c.busy,false);
}
{
 const {context:c,$}=fixture();await $('preparation-review').onclick();assert.equal(c.baseReview.index,0);
 await $('base-review-next').onclick();assert.equal(c.baseReview.index,1);
 await $('base-review-prev').onclick();assert.equal(c.baseReview.index,0);
 let chosen;
 c.cleanupAction=async(operation,rule,expected)=>{chosen={operation,rule,expected};return '';};
 await $('base-review-keep').onclick();assert.equal(chosen.operation,'base-review-keep');assert.equal(chosen.rule.region,'a'.repeat(24));
 assert.equal(chosen.expected.name,'working-scan');assert.equal(chosen.expected.version,'v1');assert.equal(c.busy,false);assert.equal(c.beforeView,null);
}
{
 const {context:c,$}=fixture();await $('preparation-review').onclick();let chosen;
 c.cleanupAction=async(operation,rule)=>{chosen={operation,rule};return '';};
 await $('base-review-remove').onclick();assert.equal(chosen.operation,'base-review-remove');assert.equal(chosen.rule.region,'a'.repeat(24));
 await $('preparation-review').onclick();await $('base-review-keep-all').onclick();assert.equal(chosen.operation,'base-review-keep');assert.equal(chosen.rule.region,'all');
}
{
 const {context:c,$}=fixture();await $('preparation-review').onclick();let saved=false;
 c.cleanupAction=async()=>{saved=true;};c.lastInfo={...c.lastInfo,version:'another-version'};
 await $('base-review-keep').onclick();assert.equal(saved,false,'Do not apply an old review to changed geometry');assert.equal(c.beforeView,null);
}
{
 const {context:c,$}=fixture();let finish;
 c.host=()=>new Promise(resolve=>{finish=resolve;});const loading=$('preparation-review').onclick();
 c.closeBefore();finish({areas:[{id:'a'.repeat(24),points:3}]});await loading;
 assert.equal(c.beforeView,null);assert.equal(c.busy,false,'Closing a pending review must cancel its display');
}
{
 const {context:c,$}=fixture();await $('preparation-review').onclick();c.updateBaseReviewTools();
 assert.equal(c.busy,true);assert.equal($('base-review-actions').hidden,false);
 assert.equal($('base-review-keep').disabled,false,'Review must allow decisions while other editing is locked');
 assert.equal($('base-review-remove').disabled,false);assert.equal($('base-review-area').children.length,2);
 assert.equal($('base-review-prev').disabled,true);assert.equal($('base-review-next').disabled,false);
 c.reviewLoading=true;c.updateBaseReviewTools();assert.equal($('base-review-keep').disabled,true);
 c.reviewLoading=false;c.camera.position.set(0,0,10);$('base-review-focus').onclick();assert.equal(c.controls.target.x,.5);
}
{
 const {context:c,$,messages}=fixture();let areas=(await c.host()).areas;
 c.host=async()=>({areas});await $('preparation-review').onclick();let revision=1;
 c.cleanupAction=async()=>{areas=areas.slice(1);c.lastInfo={...c.lastInfo,version:'v'+(++revision)};return 'Saved review';};
 await $('base-review-keep').onclick();assert.equal(c.comparisonKind,'review');assert.equal(c.baseReview.areas.length,1);assert.equal(c.baseReview.version,'v2');
 await $('base-review-remove').onclick();assert.equal(c.beforeView,null);assert.equal(c.busy,false);assert.match(messages.at(-1).message,/All uncertain base areas are resolved/);
}
console.log('Before/after read-only comparison, disposal, processing guards and stale-scan checks passed');
