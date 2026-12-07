// Exercise the actual alignment page handlers with real Three.js transforms and a fake host.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const THREE=await import('../tribuutscan/web/three.module.min.js');
const html=fs.readFileSync(new URL('../tribuutscan/web/alignment.html',import.meta.url),'utf8');
const source=fs.readFileSync(new URL('../tribuutscan/web/alignment.js',import.meta.url),'utf8').replace(/^import .*;\n/gm,'');
async function fixture(restore=false){
 const elements=new Map(),commands=[],attributes=new Map();
 function $(id){
  if(!elements.has(id))elements.set(id,{id,value:({'auto-engine':'auto','auto-overlap':'40','match-distance':'10','visibility':'both'})[id]||'',style:{},options:[],hidden:false,disabled:false,textContent:'',
   setAttribute(k,v){attributes.set(id+':'+k,v);},removeAttribute(){},addEventListener(){},hasPointerCapture(){return false;},reportValidity(){return true;},checkValidity(){return true;},getBoundingClientRect(){return {width:800,height:600,left:0,top:0};},
   replaceChildren(...options){this.options=options;this.value=options[0]?.value||'';},closest(){return {hidden:false};},parentElement:{getBoundingClientRect(){return {width:800,height:600};}}});
  return elements.get(id);
 }
 const bytes=new ArrayBuffer(8+3*12);new Uint32Array(bytes,0,2).set([3,0]);new Float32Array(bytes,8,9).set([0,0,0,.02,0,0,0,.03,0]);
 const transform=[[1,0,0,.04],[0,1,0,.01],[0,0,1,0],[0,0,0,1]];
 let pending=false,scenario='success',pollHook=null;
 const state=()=>({instance:scenario==='restart'&&pending?'new-host':'host',revision:1,scans:['a-scan','b-scan'],selected:'a-scan',processing:false,
  alignment_refinement:{job:scenario==='replaced'?'other':'job',pending:false,...(scenario==='failure'?{error:'Surface shape is ambiguous'}:{result:scenario==='profile'?{transform,kind:'opposite-faces',method:'Opposite faces',profile_error_mm:.8,rim_rmse_mm:.4,alternatives:[{transform:[[1,0,0,-.04],[0,1,0,.01],[0,0,1,0],[0,0,0,1]],profile_error_mm:.9,rim_rmse_mm:.45}]}:{transform,...(restore?{reference:'a-scan',moving:'b-scan',versions:restore==='stale'?['old','old']:['version','version']}:{}),method:'Open3D + ICP',symmetric_rmse_mm:.12,after_overlap:.8,reference_overlap:.75,max_distance_mm:5,warnings:[]}})}});
 class Renderer{setPixelRatio(){}setAnimationLoop(){}setSize(){}render(){}}
 class Controls{constructor(){this.target=new THREE.Vector3();this.mouseButtons={};this.touches={};}update(){}}
 const context={THREE:{...THREE,WebGLRenderer:Renderer},OrbitControls:Controls,console,devicePixelRatio:1,URLSearchParams,AbortSignal,Uint32Array,Float32Array,Float64Array,Uint8Array,ArrayBuffer,
  setTimeout:callback=>setTimeout(callback,0),location:{search:'',origin:'http://scanner'},window:{addEventListener(){}},document:{getElementById:$,querySelector(){return null;},createElement(){return {};}},
  Option:class{constructor(text,value){this.textContent=text;this.value=value;}},ResizeObserver:class{observe(){}},
  fetch:async(path,options)=>{
   if(path.startsWith('/api/alignment/cloud'))return {ok:true,arrayBuffer:async()=>bytes,headers:{get:()=> 'version'}};
   if(path==='/api/command'){
    const data=JSON.parse(options.body);commands.push(data);assert.equal($('mode-manual').disabled,true);pending=true;
    if(pollHook){pollHook();pollHook=null;}
    return {ok:true,json:async()=>({job:'job'})};
   }
   assert.equal(path,'/api/state');return {ok:true,json:async()=>state()};
  }};
 vm.createContext(context);
 await vm.runInContext(`(async()=>{${source}\nglobalThis.test={load,matrix,apply,getState:()=>({epoch,awaiting,alignmentMode}),stale:()=>epoch++};})()`,context);
 if(!restore){$('moving').value='b-scan';await context.test.load();}
 return {$,commands,attributes,context,transform,scenario(value){scenario=value;},onPoll(callback){pollHook=callback;}};
}
{
 const f=await fixture();assert.equal(f.$('manual-panel').hidden,true);assert.equal(f.$('auto-panel').hidden,false);
 assert.equal(f.attributes.get('mode-auto:aria-pressed'),'true');assert.equal(f.$('auto-align').disabled,false);
 f.$('mode-manual').onclick();assert.equal(f.$('manual-panel').hidden,false);assert.equal(f.$('auto-panel').hidden,true);
 f.$('tool-move').onclick();assert.equal(f.attributes.get('tool-move:aria-pressed'),'true');
 f.$('mode-auto').onclick();assert.equal(f.attributes.get('tool-orbit:aria-pressed'),'true');
 const before=f.context.test.matrix().clone();await f.$('auto-align').onclick();
 assert.equal(f.commands[0].action,'alignment-auto');assert.equal(f.commands[0].overlap,.4);assert.equal(f.commands[0].engine,'auto');assert.deepEqual(f.commands[0].versions,['version','version']);
 assert.equal(f.context.test.matrix().elements[12],.04);assert.match(f.$('auto-report').textContent,/0.12 mm RMS/);
 assert.equal(f.$('undo').disabled,false);f.$('undo').onclick();assert.ok(f.context.test.matrix().equals(before));
 f.$('redo').onclick();assert.equal(f.context.test.matrix().elements[12],.04);
 f.$('mode-manual').onclick();assert.equal(f.context.test.matrix().elements[12],.04,'Mode switching preserves the proposal');
}
{
 const f=await fixture();f.scenario('profile');await f.$('auto-align').onclick();
 assert.equal(f.context.test.matrix().elements[12],.04);assert.match(f.$('auto-report').textContent,/Top and bottom detected/);
 assert.equal(f.$('auto-other').hidden,false);assert.equal(f.$('auto-other').disabled,false);
 f.$('auto-other').onclick();assert.equal(f.context.test.matrix().elements[12],-.04);assert.match(f.$('auto-report').textContent,/0.45 mm RMS/);
 f.$('auto-other').onclick();assert.equal(f.context.test.matrix().elements[12],.04);
 f.$('undo').onclick();assert.equal(f.context.test.matrix().elements[12],-.04);assert.equal(f.$('auto-other').hidden,true,'Manual changes and undo invalidate the orientation chooser');
}
{
 const f=await fixture(true);assert.equal(f.$('moving').value,'b-scan');assert.equal(f.context.test.matrix().elements[12],.04);
 assert.match(f.$('status').textContent,/Restored the last auto/);
 const stale=await fixture('stale');assert.equal(stale.context.test.matrix().elements[12],0,'Reload must not restore a proposal after either source changes');
}
for(const scenario of ['failure','restart','replaced','stale']){
 const f=await fixture();const before=new THREE.Matrix4().makeTranslation(.02,0,0);f.context.test.apply(before);
 if(scenario==='stale')f.onPoll(()=>f.context.test.stale());else f.scenario(scenario);
 await f.$('auto-align').onclick();assert.ok(f.context.test.matrix().equals(before),scenario+' must preserve previous transform');
 assert.equal(f.context.test.getState().awaiting,false);assert.equal(f.$('mode-manual').disabled,false);
 if(scenario!=='stale')assert.match(f.$('auto-report').textContent,/not applied/);
}
assert.match(html,/id="auto-align"/);assert.match(html,/id="manual-panel" hidden/);
console.log('Auto/Manual switching, async previews, Undo/Redo and failure/stale-result preservation passed');
