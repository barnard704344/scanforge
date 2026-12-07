import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const THREE=await import('../tribuutscan/web/three.module.min.js');
const source=fs.readFileSync(new URL('../tribuutscan/web/mesh-tools.js',import.meta.url),'utf8').replace('export function','function');
function fixture(){
 const elements=new Map(),commands=[],actions=[],messages=[];
 const defaults={'mesh-tool-kind':'quality','mesh-hole-mm':'1','mesh-target-faces':'500000','mesh-max-error':'.15'};
 const $=id=>{if(!elements.has(id))elements.set(id,{value:defaults[id]||'',disabled:false,hidden:false,textContent:'',listeners:{},addEventListener(type,handler){this.listeners[type]=handler;}});return elements.get(id);};
 const state={lastInfo:{name:'a-scan',version:'v1',mesh:'m1',phase:'done'},busy:false,tool:'mesh'};
 const report={kind:'quality',boundary_edges:3,nonmanifold_edges:0,nonmanifold_vertices:0,components:1,added_triangles:2,eligible_holes:1};
 const line=new ArrayBuffer(8+2*12+2*3);new Uint32Array(line,0,2).set([2,0]);new Float32Array(line,8,6).set([0,0,0,.01,0,0]);new Uint8Array(line,32,6).fill(150);
 const mesh=new ArrayBuffer(8+36+12+12);new Uint32Array(mesh,0,2).set([3,1]);new Float32Array(mesh,8,9).set([0,0,0,.01,0,0,0,.01,0]);new Uint8Array(mesh,44,9).fill(150);new Uint32Array(mesh,56,3).set([0,1,2]);
 const scene=new THREE.Scene();let tools,hidden=false,wait=async()=>{},fetchHook=null;
 const context={THREE,console,Uint32Array,Uint8Array,Float32Array,fetch:async path=>{if(fetchHook)fetchHook();return {ok:true,arrayBuffer:async()=>path.includes('lines')?line:mesh};}};
 vm.createContext(context);vm.runInContext(source,context);
 const api={THREE,$,scene,state:()=>state,restore(){hidden=false;},hideBase(){hidden=true;},showMesh(){},prepare(){},setBusy(value){state.busy=value;tools?.refresh();},command:async(...args)=>{commands.push(args);return {job:'job'};},waitJob:()=>wait(),host:async()=>({report}),status:(...args)=>messages.push(args),action:async(...args)=>actions.push(args)};
 tools=context.installMeshTools(api);
 return {$,state,scene,report,tools,commands,actions,messages,get hidden(){return hidden;},wait(value){wait=value;},fetchHook(value){fetchHook=value;}};
}
{
 const f=fixture();await f.$('mesh-tool-preview').onclick();assert.equal(f.commands[0][0],'preview-mesh-tool');assert.equal(f.scene.children.length,1);assert.equal(f.$('mesh-tool-apply').disabled,true);assert.match(f.$('mesh-tool-report').textContent,/3 open boundary/);
 f.tools.clear();assert.equal(f.scene.children.length,0);
 f.$('mesh-tool-kind').value='repair';f.report.kind='repair';await f.$('mesh-tool-preview').onclick();assert.equal(f.hidden,true);assert.equal(f.$('mesh-tool-apply').disabled,false);
 await f.$('mesh-tool-apply').onclick();assert.equal(f.actions[0][0],'mesh-tool-apply');assert.equal(f.actions[0][1].job,'job');assert.equal(f.scene.children.length,0);
 await f.$('mesh-solid').onclick();assert.equal(f.actions[1][0],'mesh-solid');
}
{
 const f=fixture();f.$('mesh-tool-kind').value='repair';f.report.kind='repair';await f.$('mesh-tool-preview').onclick();
 f.state.lastInfo={...f.state.lastInfo,mesh:'m2'};f.tools.refresh();assert.equal(f.scene.children.length,0);assert.equal(f.$('mesh-tool-apply').disabled,true);
 await f.$('mesh-tool-preview').onclick();f.state.tool='view';f.tools.refresh();assert.equal(f.scene.children.length,0);
}
{
 const f=fixture();f.wait(async()=>{f.state.lastInfo={...f.state.lastInfo,version:'v2'};});await f.$('mesh-tool-preview').onclick();assert.equal(f.scene.children.length,0);assert.match(f.messages.at(-1)[0],/changed/);
}
{
 const f=fixture();f.fetchHook(()=>{f.state.lastInfo={...f.state.lastInfo,mesh:'other'};});await f.$('mesh-tool-preview').onclick();assert.equal(f.scene.children.length,0,'Late binary response must not attach to a changed mesh');
}
{
 const f=fixture();f.$('mesh-tool-kind').value='simplify';f.$('mesh-target-faces').value='NaN';await f.$('mesh-tool-preview').onclick();assert.equal(f.commands.length,0);assert.match(f.messages.at(-1)[0],/target/);
 f.state.busy=true;f.tools.refresh();assert.equal(f.$('mesh-solid').disabled,true);
}
console.log('Mesh quality/repair preview, source freshness, disposal, guarded Apply and separate solid controls passed');
