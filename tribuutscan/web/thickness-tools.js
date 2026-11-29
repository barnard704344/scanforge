// Host-generated, validated shell preview and source-bound CAD/mesh downloads.
export function installThicknessTools(api){
  const {THREE,$,scene}=api;
  let preview=null,object=null,backend=false,checkedBackend=false;
  const identity=s=>JSON.stringify([s.lastInfo?.name,s.lastInfo?.version,s.lastInfo?.mesh]);
  function rule(){
    const mm=Number($('thickness-mm').value),detail_faces=Number($('thickness-detail').value),direction=$('thickness-direction').value;
    if(!Number.isFinite(mm)||mm<.1||mm>20)throw Error('Choose a thickness from 0.1 to 20 mm.');
    if(![0,1000,5000,10000].includes(detail_faces)||!['forward','backward','symmetric'].includes(direction))throw Error('Choose a thickness direction and detail.');
    return {mm,detail_faces,direction,mesh_version:api.state().lastInfo.mesh};
  }
  function clear(){
    preview=null;
    if(object){scene.remove(object);object.geometry.dispose();object.material.dispose();object=null;api.restore();}
  }
  function display(){if(object&&api.state().tool==='mesh')api.hideBase();}
  function summary(report){
    const d=report.deviation;
    return `${report.mm} mm · ${report.triangles.toLocaleString()} shell triangles · closed. `+
      (report.reduced?`Reduced reference: sampled deviation p95 ${d.p95_mm.toFixed(3)} mm, max ${d.sampled_max_mm.toFixed(3)} mm. `:'Full-detail reference. ')+
      (report.direction==='symmetric'?'Both skins moved.':'One reference skin stays fixed.')+
      ' Green/blue show the two skins; orbit to inspect the side walls.';
  }
  function refresh(){
    const s=api.state(),enabled=!s.busy&&s.lastInfo?.phase==='done'&&location.pathname.startsWith('/model/'),saved=s.lastInfo?.thickening;
    if(preview&&(!s.busy&&identity(s)!==preview.identity||s.tool!=='mesh'))clear();
    $('thickness-preview').disabled=!enabled||!s.lastInfo?.mesh;
    $('thickness-apply').disabled=!enabled||!preview;
    $('thickness-cancel').disabled=s.busy||!preview;
    $('thickness-inspect').disabled=!enabled||!saved;
    $('dl-thickness-stl').disabled=!enabled||!saved;
    $('dl-thickness-step').disabled=!enabled||!saved?.step_available;
    for(const id of ['thickness-mm','thickness-detail','thickness-direction'])$(id).disabled=s.busy;
    const supported=backend&&(!preview||preview.report.triangles<=30000);
    $('thickness-step').disabled=s.busy||!supported;
    if(!supported)$('thickness-step').checked=false;
    if(checkedBackend)$('thickness-backend').textContent=!backend?'STEP needs FreeCAD libraries on the host. Closed STL remains available.':preview&&preview.report.triangles>30000?'Choose CAD detail for STEP: this shell exceeds 30,000 triangles.':'FreeCAD available · STEP is checked and reimported as a CAD solid.';
    if(preview)$('thickness-status').textContent=summary(preview.report)+' Preview only; save to enable export.';
    else $('thickness-status').textContent=saved?summary(saved):s.lastInfo?.mesh?'Choose thickness and direction, then preview. CAD detail reduces dense surfaces; check the reported deviation.':'Generate a surface mesh first.';
    display();
  }
  function render(buffer){
    const [n,m]=new Uint32Array(buffer,0,2),rgbAt=8+n*12,indexAt=rgbAt+n*3+(-n*3&3);
    if(!n||!m||buffer.byteLength!==indexAt+m*12)throw Error('Invalid thickness preview payload.');
    const geometry=new THREE.BufferGeometry();geometry.setAttribute('position',new THREE.BufferAttribute(new Float32Array(buffer,8,n*3),3));
    const rgb=new Uint8Array(buffer,rgbAt,n*3);geometry.setAttribute('color',new THREE.BufferAttribute(Float32Array.from(rgb,v=>v/255),3));
    geometry.setIndex(new THREE.BufferAttribute(new Uint32Array(buffer,indexAt,m*3),1));geometry.computeVertexNormals();
    object=new THREE.Mesh(geometry,new THREE.MeshStandardMaterial({vertexColors:true,roughness:.85,side:THREE.DoubleSide}));scene.add(object);display();
  }
  $('thickness-preview').onclick=async()=>{
    const s=api.state();if(s.busy||s.lastInfo?.phase!=='done'||!s.lastInfo.mesh)return;
    let selected;try{selected=rule();}catch(e){api.status(e.message,true);return;}
    clear();api.prepare();const before=identity(s);api.setBusy(true);api.status('Building and checking the thickness preview on the host…');
    try{
      const job=await api.command('edit-operation',{operation:'preview-thickness',rule:selected});await api.waitJob();
      const result=await api.host('/api/thickness/result?job='+encodeURIComponent(job.job));
      if(result.job!==job.job||identity(api.state())!==before)throw Error('The source scan changed. Preview again.');
      const response=await fetch('/api/thickness/mesh.bin?job='+encodeURIComponent(job.job),{signal:AbortSignal.timeout(60000)});
      if(!response.ok)throw Error('The thickness preview changed. Preview again.');
      const buffer=await response.arrayBuffer();if(identity(api.state())!==before)throw Error('The source scan changed. Preview again.');
      preview={identity:before,report:result.report,rule:selected};render(buffer);
      api.status('Thickness preview validated. Orbit to inspect, then save the cutting shell.');
    }catch(e){clear();api.status(e.message,true);}finally{api.setBusy(false);refresh();}
  };
  $('thickness-cancel').onclick=()=>{clear();refresh();api.status('Thickness preview cancelled; scan unchanged.');};
  for(const id of ['thickness-mm','thickness-detail','thickness-direction'])$(id).addEventListener('change',()=>{clear();refresh();});
  async function inspectSaved(){
    for(let i=0;i<100;i++){
      const s=api.state();if(s.shapes.thickened?.obj&&s.shapes.thickened.version===s.lastInfo?.thickened){clear();api.showSaved();return;}
      if(!s.lastInfo?.thickening||s.busy)return;
      await new Promise(resolve=>setTimeout(resolve,100));
    }
    api.status('Cutting shell saved; its display is still loading. Use View → Cutting shell shortly.');
  }
  $('thickness-apply').onclick=async()=>{
    const s=api.state();if(s.busy||!preview||identity(s)!==preview.identity)return;
    const selected={...preview.rule,source_hash:preview.report.source_hash,step:$('thickness-step').checked},before=s.lastInfo.thickening?.version;
    await api.action('thicken',selected);
    if(api.state().lastInfo?.thickening?.version&&api.state().lastInfo.thickening.version!==before)await inspectSaved();
  };
  $('thickness-inspect').onclick=inspectSaved;
  for(const [id,extension] of [['dl-thickness-stl','stl'],['dl-thickness-step','step']])$(id).onclick=()=>{
    const s=api.state(),report=s.lastInfo?.thickening;if(s.busy||!report||extension==='step'&&!report.step_available)return;
    location.href='thickened.'+extension+'?'+new URLSearchParams({name:s.lastInfo.name,version:report.version});
  };
  api.host('/api/state').then(state=>{backend=!!state.cad_step_available;checkedBackend=true;$('thickness-step').checked=backend;refresh();}).catch(()=>{checkedBackend=true;refresh();});
  return {clear,refresh,display};
}
