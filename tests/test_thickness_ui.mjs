import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const THREE=await import('../tribuutscan/web/three.module.min.js');
const source=fs.readFileSync(new URL('../tribuutscan/web/thickness-tools.js',import.meta.url),'utf8').replace('export function','function');
function fixture(available=true){
 const elements=new Map(),messages=[],commands=[],actions=[];
 const defaults={'thickness-mm':'5','thickness-detail':'5000','thickness-direction':'backward'};
 function element(id){if(!elements.has(id))elements.set(id,{value:defaults[id]||'',checked:false,disabled:false,textContent:'',listeners:{},addEventListener(type,handler){this.listeners[type]=handler;}});return elements.get(id);}
 const state={lastInfo:{name:'source-scan',version:'v1',mesh:'123',phase:'done'},busy:false,tool:'mesh',shapes:{thickened:{obj:null}}};
 const report={mm:5,triangles:12,deviation:{p95_mm:0,sampled_max_mm:0},direction:'backward',source_hash:'a'.repeat(64),reduced:false};
 const bytes=new ArrayBuffer(8+36+12+12),u=new Uint32Array(bytes,0,2);u.set([3,1]);new Float32Array(bytes,8,9).set([0,0,0,.01,0,0,0,.01,0]);new Uint8Array(bytes,44,9).fill(200);new Uint32Array(bytes,56,3).set([0,1,2]);
 const context={THREE,console,setTimeout,URLSearchParams,AbortSignal,Uint32Array,Float32Array,Uint8Array,location:{pathname:'/model/',href:''},fetch:async()=>({ok:true,arrayBuffer:async()=>bytes})};
 vm.createContext(context);vm.runInContext(source,context);
 let tools;
 const api={THREE,$:element,scene:new THREE.Scene(),state:()=>state,setBusy(value){state.busy=value;tools.refresh();},prepare(){},restore(){},hideBase(){},showSaved(){},status(...v){messages.push(v);},command:async(action,data)=>{commands.push([action,data]);return {job:'abc'};},waitJob:async()=>{},host:async path=>path==='/api/state'?{cad_step_available:available}:{job:'abc',report},action:async(...args)=>actions.push(args)};
 tools=context.installThicknessTools(api);
 return {state,element,messages,commands,actions,api,tools,context};
}
{
 const f=fixture(false);await new Promise(r=>setTimeout(r,0));f.tools.refresh();assert.equal(f.element('thickness-step').disabled,true);
 await f.element('thickness-preview').onclick();assert.equal(f.commands[0][1].rule.mm,5);assert.equal(f.element('thickness-apply').disabled,false);
 await f.element('thickness-apply').onclick();assert.equal(f.actions[0][0],'thicken');assert.equal(f.actions[0][1].step,false);assert.equal(f.actions[0][1].source_hash,'a'.repeat(64));
 f.element('thickness-mm').value='7';f.element('thickness-mm').listeners.change();assert.equal(f.element('thickness-apply').disabled,true);
 f.element('thickness-mm').value='NaN';await f.element('thickness-preview').onclick();assert.match(f.messages.at(-1)[0],/0.1 to 20/);
}
{
 const f=fixture();await new Promise(r=>setTimeout(r,0));assert.equal(f.element('thickness-step').checked,true);
 await f.element('thickness-preview').onclick();f.state.lastInfo={...f.state.lastInfo,version:'v2'};f.tools.refresh();assert.equal(f.element('thickness-apply').disabled,true);
 f.api.waitJob=async()=>{f.state.lastInfo={...f.state.lastInfo,version:'v3'};};await f.element('thickness-preview').onclick();assert.equal(f.element('thickness-apply').disabled,true);assert.match(f.messages.at(-1)[0],/source scan changed/);
 f.state.lastInfo.thickening={mm:5,triangles:12,deviation:{p95_mm:0,sampled_max_mm:0},direction:'backward',version:'789',step_available:true};f.tools.refresh();f.element('dl-thickness-step').onclick();assert.match(f.context.location.href,/thickened.step\?name=source-scan&version=789/);
}
console.log('Thickness defaults, STL-only fallback, source-bound save/download, invalid settings and stale preview checks passed');
