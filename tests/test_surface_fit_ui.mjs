import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const THREE=await import('../tribuutscan/web/three.module.min.js');
const source=fs.readFileSync(new URL('../tribuutscan/web/surface-fit-tools.js',import.meta.url),'utf8').replace('export function','function');
function fixture(available=true){
 const elements=new Map(),messages=[],commands=[],actions=[];
 const defaults={'fit-region':'whole','fit-kind':'bspline','fit-controls':'6','fit-smoothness':'.05','fit-tolerance':'.1','fit-mm':'5','fit-direction':'backward','fit-display':'overlay'};
 function element(id){if(!elements.has(id))elements.set(id,{value:defaults[id]||'',checked:false,disabled:false,hidden:false,textContent:'',listeners:{},addEventListener(type,handler){this.listeners[type]=handler;},replaceChildren(...children){this.children=children;this.value=children[0]?.value||'';}});return elements.get(id);}
 const selected={kind:'box',center:[0,0,0],half:[.02,.02,.02]};
 const state={lastInfo:{name:'source-scan',version:'v1',cloud_version:'123',phase:'done',session:{}},busy:false,tool:'cleanup',selectedRegion:selected,points:{},shapes:{}};
 const report={kind:'bspline',source_selected_points:1000,validation:{rms_mm:.01,p95_mm:.03,max_mm:.05,within_percent:99},tolerance_mm:.1,source_hash:'a'.repeat(64),body_available:false};
 const meshBuffer=new ArrayBuffer(68);new Uint32Array(meshBuffer,0,2).set([3,1]);new Float32Array(meshBuffer,8,9).set([0,0,0,.01,0,0,0,.01,0]);new Uint8Array(meshBuffer,44,9).fill(160);new Uint32Array(meshBuffer,56,3).set([0,1,2]);
 const errorBuffer=meshBuffer.slice(0,56);new Uint32Array(errorBuffer,0,2).set([3,0]);
 const context={THREE,console,setTimeout,URLSearchParams,AbortSignal,Uint32Array,Float32Array,Uint8Array,location:{pathname:'/model/',href:''},document:{createElement:()=>({})},fetch:async path=>({ok:true,arrayBuffer:async()=>path.includes('error.bin')?errorBuffer:meshBuffer})};
 vm.createContext(context);vm.runInContext(source,context);
 const camera=new THREE.PerspectiveCamera(45,1,.001,10);camera.position.z=1;
 let tools;
 const api={THREE,$:element,scene:new THREE.Scene(),camera,controls:{target:new THREE.Vector3(),update(){}},state:()=>state,setBusy(value){state.busy=value;tools.refresh();},prepare(){state.selectedRegion=null;},restore(){},hideBase(){},showSaved(){},open(){state.tool='mesh';state.selectedRegion=null;tools.refresh();},status(...v){messages.push(v);},command:async(action,data)=>{commands.push([action,data]);return {job:'abc'};},waitJob:async()=>{},host:async path=>path==='/api/state'?{cad_step_available:available}:{job:'abc',report},action:async(...args)=>actions.push(args)};
 tools=context.installSurfaceFitTools(api);return {state,element,messages,commands,actions,api,tools,context,report};
}
{
 const f=fixture();await new Promise(r=>setTimeout(r,0));f.element('fit-selected').onclick();assert.equal(f.element('fit-region').value,'current');
 await f.element('fit-preview').onclick();assert.equal(f.commands[0][1].rule.region.kind,'box','selection survives leaving Cleanup');
 assert.equal(f.element('fit-apply').disabled,false);assert.match(f.element('fit-status').textContent,/Held-out height RMS/);
 for(const mode of ['surface','error','overlay']){f.element('fit-display').value=mode;f.element('fit-display').onchange();}
 await f.element('fit-apply').onclick();assert.equal(f.actions[0][0],'fit-surface');assert.equal(f.actions[0][1].source_hash,'a'.repeat(64));
 f.element('fit-thicken').checked=true;f.element('fit-thicken').listeners.change();assert.equal(f.element('fit-apply').disabled,true);
 await f.element('fit-preview').onclick();assert.equal(f.commands.at(-1)[1].rule.mm,5);
 f.state.lastInfo={...f.state.lastInfo,version:'v2'};f.tools.refresh();assert.equal(f.element('fit-apply').disabled,true);
}
{
 const f=fixture();await new Promise(r=>setTimeout(r,0));f.state.tool='mesh';f.element('fit-controls').value='6.5';await f.element('fit-preview').onclick();assert.match(f.messages.at(-1)[0],/whole number/);
 f.element('fit-controls').value='6';f.api.waitJob=async()=>{f.state.lastInfo={...f.state.lastInfo,version:'changed'};};await f.element('fit-preview').onclick();assert.match(f.messages.at(-1)[0],/scan changed/);
 f.state.lastInfo.surface_fit={...f.report,version:'789',body_available:true,thickness_mm:5,body_faces:6};f.tools.refresh();f.element('dl-fit-body').onclick();assert.match(f.context.location.href,/fitted-body.step\?name=source-scan&version=789/);
 f.api.host=async()=>({rule:{region:{kind:'plane',normal:[1,0,0],offset:1},kind:'plane',controls:4,smoothness:.2,tolerance_mm:.15,mm:5,direction:'forward'}});
 await f.element('fit-edit').onclick();assert.equal(f.element('fit-kind').value,'plane');assert.equal(f.element('fit-mm').value,5);assert.equal(f.element('fit-region').value,'current');
}
{
 const f=fixture(false);await new Promise(r=>setTimeout(r,0));f.tools.refresh();assert.equal(f.element('fit-preview').disabled,true);assert.match(f.element('fit-status').textContent,/FreeCAD libraries/);
}
console.log('Brush-to-fit handoff, fitted/error display, 5 mm body settings, source-bound save/export, saved editing and stale/backend guards passed');
