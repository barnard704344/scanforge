// Source-bound MeshLab previews. No edit is committed merely by inspecting a proposal.
export function installMeshTools(api){
 const {THREE,$,scene}=api;let preview=null,object=null,lines=null,epoch=0;
 const identity=()=>JSON.stringify([api.state().lastInfo?.name,api.state().lastInfo?.version,api.state().lastInfo?.mesh]);
 function clear(){
  epoch++;preview=null;
  for(const item of [object,lines])if(item){scene.remove(item);item.geometry.dispose();item.material.dispose();}
  object=lines=null;api.restore();refresh();
 }
 function rule(){
  const kind=$('mesh-tool-kind').value,info=api.state().lastInfo;
  if(!info?.mesh)throw Error('Generate the scanned surface first.');
  const value={kind,mesh_version:info.mesh};
  if(kind==='repair'){
   value.max_hole_mm=Number($('mesh-hole-mm').value);
   if(!Number.isFinite(value.max_hole_mm)||value.max_hole_mm<.1||value.max_hole_mm>10)throw Error('Choose a hole diameter from 0.1 to 10 mm.');
  }
  if(kind==='simplify'){
   value.target_faces=Number($('mesh-target-faces').value);value.max_error_mm=Number($('mesh-max-error').value);
   if(!Number.isInteger(value.target_faces)||value.target_faces<1000||value.target_faces>2000000)throw Error('Choose 1,000–2,000,000 target triangles.');
   if(!Number.isFinite(value.max_error_mm)||value.max_error_mm<.01||value.max_error_mm>1)throw Error('Choose a deviation limit from 0.01 to 1 mm.');
  }
  return value;
 }
 function refresh(){
  const s=api.state(),enabled=!s.busy&&s.lastInfo?.phase==='done'&&!!s.lastInfo?.mesh;
  if(preview&&(!s.busy&&identity()!==preview.identity||s.tool!=='mesh')){clear();return;}
  $('mesh-tool-preview').disabled=!enabled;
  $('mesh-tool-apply').disabled=!enabled||!preview||preview.rule.kind==='quality'||preview.report.kind==='repair'&&!preview.report.added_triangles;
  $('mesh-tool-clear').disabled=s.busy||!preview;
  $('mesh-solid').disabled=!enabled;
  for(const id of ['mesh-tool-kind','mesh-hole-mm','mesh-target-faces','mesh-max-error'])$(id).disabled=s.busy;
  $('mesh-hole-settings').hidden=$('mesh-tool-kind').value!=='repair';$('mesh-reduce-settings').hidden=$('mesh-tool-kind').value!=='simplify';
 }
 function display(){if(object&&api.state().tool==='mesh')api.hideBase();}
 function summary(r){
  if(r.kind==='quality')return `${r.boundary_edges.toLocaleString()} open boundary edges · ${r.nonmanifold_edges} non-manifold edges · ${r.nonmanifold_vertices} non-manifold vertices · ${r.components} components. Orange marks open boundaries; red marks invalid edge connections. ${r.repaired_triangles?' Magenta: '+r.repaired_triangles+' previously repaired triangles.':''} Missing side-wall geometry needs more capture.`;
  if(r.kind==='repair')return `${r.added_triangles} repair triangles · ${r.filled_holes||0} holes filled (${r.eligible_holes} eligible). Magenta marks repairs; measured vertices and protected boundaries stay fixed. Inspect intentional openings before applying.`;
  return `${r.source_triangles.toLocaleString()} → ${r.triangles.toLocaleString()} triangles. Sampled deviation: p95 ${r.deviation.p95_mm.toFixed(3)} mm, max ${r.deviation.sampled_max_mm.toFixed(3)} mm. Original boundary max ${r.deviation.boundary_max_mm.toFixed(3)} mm. Inspect all sides before applying.`;
 }
 $('mesh-tool-preview').onclick=async()=>{
  if(api.state().busy)return;clear();let token;
  try{
   const value=rule(),key=identity();api.prepare();api.setBusy(true);token=epoch;
   api.status('Preparing mesh preview on the host…');
   const job=await api.command('preview-mesh-tool',{rule:value});await api.waitJob();
   if(token!==epoch)return;
   if(identity()!==key)throw Error('The scan or surface changed; preview again.');
   const result=await api.host('/api/mesh-tools/result?job='+job.job);
   if(value.kind==='quality'){
    const response=await fetch('/api/mesh-tools/lines.bin?job='+job.job);if(!response.ok)throw Error('Could not load quality overlay');
    const bytes=await response.arrayBuffer();if(token!==epoch||identity()!==key)return;
    const n=new Uint32Array(bytes,0,2)[0],g=new THREE.BufferGeometry();
    g.setAttribute('position',new THREE.BufferAttribute(new Float32Array(bytes,8,n*3),3));
    g.setAttribute('color',new THREE.BufferAttribute(Float32Array.from(new Uint8Array(bytes,8+n*12,n*3),v=>v/255),3));
    lines=new THREE.LineSegments(g,new THREE.LineBasicMaterial({vertexColors:true,depthTest:false}));lines.renderOrder=10;scene.add(lines);api.showMesh();
   }else{
    const response=await fetch('/api/mesh-tools/mesh.bin?job='+job.job);if(!response.ok)throw Error('Could not load mesh preview');
    const bytes=await response.arrayBuffer();if(token!==epoch||identity()!==key)return;
    const [n,m]=new Uint32Array(bytes,0,2),g=new THREE.BufferGeometry(),at=8+n*12+n*3+((4-n*3%4)%4);
    g.setAttribute('position',new THREE.BufferAttribute(new Float32Array(bytes,8,n*3),3));g.setAttribute('color',new THREE.BufferAttribute(Float32Array.from(new Uint8Array(bytes,8+n*12,n*3),v=>v/255),3));g.setIndex(new THREE.BufferAttribute(new Uint32Array(bytes,at,m*3),1));g.computeVertexNormals();
    object=new THREE.Mesh(g,new THREE.MeshStandardMaterial({vertexColors:true,roughness:.8,side:THREE.DoubleSide}));scene.add(object);api.hideBase();
   }
   preview={job:job.job,identity:key,rule:value,report:result.report};$('mesh-tool-report').textContent=summary(result.report);api.status('Preview ready. Inspect it; Apply saves with Undo.');
  }catch(error){clear();api.status(error.message,true);}
  finally{api.setBusy(false);refresh();}
 };
 $('mesh-tool-apply').onclick=async()=>{
  if(!preview||api.state().busy||preview.identity!==identity())return;
  const chosen=preview;clear();await api.action('mesh-tool-apply',{job:chosen.job});
 };
 $('mesh-tool-clear').onclick=clear;
 $('mesh-solid').onclick=async()=>{if(api.state().busy)return;clear();await api.action('mesh-solid');};
 for(const id of ['mesh-tool-kind','mesh-hole-mm','mesh-target-faces','mesh-max-error'])$(id).addEventListener('change',()=>{clear();$('mesh-tool-report').textContent='Preview the selected mesh operation. Existing files stay unchanged until Apply.';refresh();});
 refresh();return {refresh,clear,display};
}
