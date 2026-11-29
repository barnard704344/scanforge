import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const THREE=await import('../tribuutscan/web/three.module.min.js');
const source=fs.readFileSync(new URL('../tribuutscan/web/region-tools.js',import.meta.url),'utf8').replaceAll('export function','function');
const context={console,Uint8Array,Float32Array,JSON,Number,Math,performance};vm.createContext(context);vm.runInContext(source,context);
const xyz=new Float64Array([0,0,0,.01,0,0,.03,0,0,0,.02,0,0,0,.02]);
for(const [rule,expected] of [
 [{kind:'brush',stamps:[[0,0,0,.011],[0,0,0,-.002]]},[0,1,0,0,0]],
 [{kind:'box',center:[0,0,0],half:[.015,.01,.01]},[1,1,0,0,0]],
 [{kind:'cylinder',center:[0,0,0],axis:[0,1,0],radius:.015,half_length:.03},[1,1,0,1,0]],
 [{kind:'plane',normal:[0,0,1],offset:.01},[1,1,1,1,0]],
 [{matrix:[[1,0,0,0],[0,1,0,0],[0,0,1,0],[0,0,0,1]],polygon:[[-1,-1],[.015,-1],[.015,1],[-1,1]]},[1,1,0,1,1]]
]){
 assert.deepEqual([...context.regionMask(xyz,rule)],expected);
 if(rule.kind&&rule.kind!=='brush')assert.deepEqual([...context.regionMask(xyz,{...rule,invert:true})],expected.map(v=>1-v));
}
function fixture(){
 const elements=new Map(),listeners=new Map(),captures=new Set(),messages=[],actions=[];
 const defaults={'brush-radius':'10','cut-shape':'plane','cut-axis':'x','cut-x':'0','cut-y':'0','cut-z':'-1000','cut-side':'inside','region-name':'Face','smooth-iterations':'5','smooth-strength':'.3','smooth-limit':'1'};
 function element(id){if(!elements.has(id))elements.set(id,{value:defaults[id]||'',textContent:'',disabled:false,replaceChildren(...children){this.children=children;this.value=children[0]?.value||'';}});return elements.get(id);}
 const geometry=new THREE.BufferGeometry(),positions=new Float32Array([0,0,-1,.015,0,-1,0,0,-1.05]);
 geometry.setAttribute('position',new THREE.BufferAttribute(positions,3));geometry.setAttribute('color',new THREE.BufferAttribute(new Float32Array(9).fill(.5),3));
 const camera=new THREE.PerspectiveCamera(45,1,.01,10);camera.updateMatrixWorld(true);
 const points=new THREE.Points(geometry,new THREE.PointsMaterial()),scene=new THREE.Scene();scene.add(points);
 const state={data:{xyz:positions,n:3},points,lastInfo:{name:'source-scan',version:'v1',mesh:'123',phase:'done',session:{}},busy:false,tool:'cleanup',selectedRegion:null,meshVersion:'123',mesh:new THREE.Mesh(geometry.clone(),new THREE.MeshBasicMaterial())};
 const canvas={getBoundingClientRect:()=>({left:0,top:0,width:200,height:200}),addEventListener(type,fn){listeners.set(type,fn);},setPointerCapture(id){captures.add(id);},hasPointerCapture(id){return captures.has(id);},releasePointerCapture(id){captures.delete(id);listeners.get('lostpointercapture')?.({pointerId:id});}};
 const controls={enabled:true,enableDamping:true,target:new THREE.Vector3(0,0,-1),update(){}};
 let tools;
 const api={THREE,$:element,canvas,camera,controls,scene,state:()=>state,clear(){tools.clear();state.selectedRegion=null;},showCloud(){},showMesh(){},select(rule,mask){state.selectedRegion=rule;state.mask=[...mask];},refresh(){tools.refresh();},status(...v){messages.push(v);},action:async(...args)=>actions.push(args),host:async()=>({name:'source-scan',version:'v1',regions:[{id:'abc',name:'Face',region:{kind:'plane',normal:[1,0,0],offset:0}}]})};
 context.location={pathname:'/model/'};context.window={addEventListener(){}};context.document={createElement:()=>({})};
 tools=context.installRegionTools(api);tools.refresh();
 function pointer(type,x=100,y=100,shiftKey=false,id=1){listeners.get(type)?.({type,pointerId:id,button:0,clientX:x,clientY:y,shiftKey,preventDefault(){},stopImmediatePropagation(){}});}
 return {state,element,controls,tools,pointer,messages,actions,api};
}
{
 const f=fixture();f.element('brush-start').onclick();assert.equal(f.controls.enabled,false);
 f.pointer('pointerdown');f.pointer('pointerup');assert.deepEqual(f.state.mask,[1,0,0],'spherical brush must not select the rear surface');
 f.pointer('pointerdown',100,100,true);f.pointer('pointerup',100,100,true);assert.deepEqual(f.state.mask,[0,0,0],'Shift erases previous stamps');
 f.element('brush-finish').onclick();assert.equal(f.controls.enabled,true);assert.equal(f.state.selectedRegion.stamps.length,2);
 f.state.lastInfo={...f.state.lastInfo,version:'v2'};f.tools.refresh();assert.equal(f.state.selectedRegion,null,'external edits invalidate a painted selection');
}
{
 const f=fixture();f.element('cut-preview').onclick();assert.deepEqual(f.state.mask,[1,0,1]);
 await f.element('region-save').onclick();assert.equal(f.actions[0][0],'save-region');assert.equal(f.actions[0][1].name,'Face');
 f.element('smooth-preview').onclick();assert.match(f.messages.at(-1)[0],/surface vertices selected/);
 await f.element('smooth-apply').onclick();assert.equal(f.actions.at(-1)[0],'smooth-region');assert.equal(f.actions.at(-1)[1].mesh_version,'123');
 f.element('smooth-iterations').value='1.5';await f.element('smooth-apply').onclick();assert.match(f.messages.at(-1)[0],/whole number/);
}
{
 const f=fixture();f.state.lastInfo.session.saved_regions=[{id:'abc',name:'Face'}];f.tools.refresh();
 await f.element('region-load').onclick();assert.deepEqual(f.state.mask,[1,0,1]);
 f.api.host=async()=>{f.state.lastInfo={...f.state.lastInfo,version:'v2'};return {name:'source-scan',version:'v1',regions:[]};};
 await f.element('region-load').onclick();assert.match(f.messages.at(-1)[0],/scan changed/);
}
console.log('Region mask parity, depth-local brush/erase, primitives, named regions, smoothing handoff and stale selection checks passed');
