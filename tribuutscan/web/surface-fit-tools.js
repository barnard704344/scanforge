// Smooth CAD fitting uses explicit scan selections, bounded host jobs and measured residuals.
export function installSurfaceFitTools(api){
  const {THREE,$,scene,camera,controls}=api;
  let current=null,serial=0,listKey='',preview=null,group=null,surface=null,errorPoints=null,backend=false,checked=false;
  const identity=s=>JSON.stringify([s.lastInfo?.name,s.lastInfo?.version]);
  const cloud=s=>s.lastInfo?.cloud_version||s.lastInfo?.version?.split('-')[0];
  const source=s=>JSON.stringify([s.lastInfo?.name,cloud(s)]);
  function clearPreview(){
    preview=null;
    if(group){scene.remove(group);group.traverse(obj=>{obj.geometry?.dispose();obj.material?.dispose();});group=null;surface=null;errorPoints=null;api.restore();}
  }
  function display(){
    if(!group||api.state().tool!=='mesh')return;
    api.hideBase();const mode=$('fit-display').value;
    surface.visible=mode!=='error';errorPoints.visible=mode!=='surface';
    surface.material.transparent=mode==='overlay';surface.material.opacity=mode==='overlay'?.4:1;surface.material.depthWrite=mode!=='overlay';
  }
  function summary(report){
    const v=report.validation;
    return `${report.kind==='plane'?'Plane':'B-spline'} · ${report.source_selected_points.toLocaleString()} selected points. Held-out height RMS ${v.rms_mm.toFixed(3)} mm, p95 ${v.p95_mm.toFixed(3)} mm, max ${v.max_mm.toFixed(3)} mm; ${v.within_percent.toFixed(1)}% within ±${report.tolerance_mm} mm. `+
      (report.body_available?`Smooth ${report.thickness_mm} mm cutting body · ${report.body_faces} CAD faces.`:'Smooth STEP surface.');
  }
  function refresh(){
    const s=api.state(),enabled=!s.busy&&s.lastInfo?.phase==='done'&&location.pathname.startsWith('/model/'),saved=s.lastInfo?.surface_fit;
    if(current&&!s.busy&&current.source!==source(s)){current=null;serial++;}
    if(preview&&(!s.busy&&identity(s)!==preview.identity||s.tool!=='mesh'))clearPreview();
    const key=JSON.stringify([s.lastInfo?.name,s.lastInfo?.session?.saved_regions,serial]);
    if(key!==listKey){
      listKey=key;const old=$('fit-region').value,items=[{id:'whole',name:'Whole scan'}];
      if(current)items.unshift({id:'current',name:'Selected brush / lasso region'});
      for(const item of s.lastInfo?.session?.saved_regions||[])items.push({id:'saved:'+item.id,name:item.name});
      $('fit-region').replaceChildren(...items.map(item=>{const option=document.createElement('option');option.value=item.id;option.textContent=item.name;return option;}));
      $('fit-region').value=items.some(item=>item.id===old)?old:current?'current':'whole';
    }
    $('fit-selected').disabled=!enabled||!s.selectedRegion;
    $('fit-preview').disabled=!enabled||!backend||!s.points;
    $('fit-apply').disabled=!enabled||!preview;$('fit-cancel').disabled=s.busy||!preview;$('fit-display').disabled=s.busy||!preview;
    $('fit-inspect').disabled=!enabled||!saved;$('fit-edit').disabled=!enabled||!saved;
    for(const id of ['fit-region','fit-kind','fit-controls','fit-smoothness','fit-tolerance','fit-thicken','fit-mm','fit-direction'])$(id).disabled=s.busy;
    $('fit-controls').disabled ||= $('fit-kind').value==='plane';$('fit-smoothness').disabled ||= $('fit-kind').value==='plane';
    $('fit-body-options').hidden=!$('fit-thicken').checked;
    for(const [id,body] of [['dl-fit-surface',false],['dl-fit-body',true],['dl-fit-stl',true]]){$(id).hidden=!saved||body&&!saved.body_available;$(id).disabled=!enabled||!saved||body&&!saved.body_available;}
    if(preview)$('fit-status').textContent=summary(preview.report)+' Preview only; inspect error before saving.';
    else if(saved)$('fit-status').textContent=summary(saved);
    else $('fit-status').textContent=checked&&!backend?'FreeCAD libraries are required on the host for fitted STEP.':'Select a scan patch or choose a named region. Convex boundaries bridge holes and gaps; inspect the fitted skin.';
    $('fit-legend').hidden=!preview||$('fit-display').value==='surface';display();
  }
  function number(id,lo,hi){const value=Number($(id).value);if(!Number.isFinite(value)||value<lo||value>hi)throw Error(`Choose ${id.replaceAll('-',' ')} from ${lo} to ${hi}.`);return value;}
  async function rule(){
    const s=api.state(),id=$('fit-region').value;let region;
    if(id==='current'){
      if(!current||current.source!==source(s))throw Error('Select the scan region again.');region=current.region;
    }else if(id.startsWith('saved:')){
      const values=await api.host('regions.json');
      if(values.name!==s.lastInfo.name||values.version!==s.lastInfo.version)throw Error('The selected scan changed.');
      region=values.regions.find(item=>item.id===id.slice(6))?.region;if(!region)throw Error('This named region was removed.');
    }else region={kind:'plane',normal:[1,0,0],offset:10};
    const control=number('fit-controls',4,10);if(!Number.isInteger(control))throw Error('Choose a whole number of controls.');
    return {region,kind:$('fit-kind').value,controls:control,smoothness:number('fit-smoothness',0,1),
      tolerance_mm:number('fit-tolerance',.001,5),cloud_version:cloud(s),mm:$('fit-thicken').checked?number('fit-mm',.1,20):0,direction:$('fit-direction').value};
  }
  function mesh(buffer){
    const [n,m]=new Uint32Array(buffer,0,2),rgbAt=8+n*12,indexAt=rgbAt+n*3+(-n*3&3);
    if(!n||!m||buffer.byteLength!==indexAt+m*12)throw Error('Invalid fitted surface preview.');
    const geometry=new THREE.BufferGeometry();geometry.setAttribute('position',new THREE.BufferAttribute(new Float32Array(buffer,8,n*3),3));
    geometry.setAttribute('color',new THREE.BufferAttribute(Float32Array.from(new Uint8Array(buffer,rgbAt,n*3),v=>v/255),3));
    geometry.setIndex(new THREE.BufferAttribute(new Uint32Array(buffer,indexAt,m*3),1));geometry.computeVertexNormals();
    return new THREE.Mesh(geometry,new THREE.MeshStandardMaterial({vertexColors:true,roughness:.8,side:THREE.DoubleSide}));
  }
  function errors(buffer){
    const n=new Uint32Array(buffer,0,2)[0],rgbAt=8+n*12;
    if(!n||buffer.byteLength<rgbAt+n*3)throw Error('Invalid fit error preview.');
    const geometry=new THREE.BufferGeometry();geometry.setAttribute('position',new THREE.BufferAttribute(new Float32Array(buffer,8,n*3),3));
    geometry.setAttribute('color',new THREE.BufferAttribute(Float32Array.from(new Uint8Array(buffer,rgbAt,n*3),v=>v/255),3));
    const points=new THREE.Points(geometry,new THREE.PointsMaterial({size:Math.max(.0003,(api.state().lastInfo?.session?.point_distance_mm||.5)/1000*1.5),vertexColors:true}));points.renderOrder=2;return points;
  }
  async function binary(path){const response=await fetch(path,{signal:AbortSignal.timeout(60000)});if(!response.ok)throw Error('This fit preview changed. Preview again.');return response.arrayBuffer();}
  $('fit-selected').onclick=()=>{
    const s=api.state();if(s.busy||!s.selectedRegion)return;
    current={region:JSON.parse(JSON.stringify(s.selectedRegion)),source:source(s)};serial++;refresh();$('fit-region').value='current';api.open();api.status('Selection ready for CAD fitting. Set the surface and preview.');
  };
  $('fit-preview').onclick=async()=>{
    const s=api.state();if(s.busy||s.lastInfo?.phase!=='done'||!backend)return;
    const before=identity(s);let selected;
    try{selected=await rule();if(identity(api.state())!==before)throw Error('The selected scan changed.');}catch(e){api.status(e.message,true);return;}
    clearPreview();api.prepare();api.setBusy(true);api.status('Fitting scan points and building smooth CAD on the host…');
    try{
      const job=await api.command('edit-operation',{operation:'preview-surface-fit',rule:selected});await api.waitJob();
      const result=await api.host('/api/surface-fit/result?job='+encodeURIComponent(job.job));
      if(result.job!==job.job||identity(api.state())!==before)throw Error('The scan changed. Preview the surface again.');
      const buffers=await Promise.all([binary('/api/surface-fit/'+(result.report.body_available?'body':'surface')+'.bin?job='+job.job),binary('/api/surface-fit/error.bin?job='+job.job)]);
      if(identity(api.state())!==before)throw Error('The scan changed. Preview the surface again.');
      surface=mesh(buffers[0]);errorPoints=errors(buffers[1]);group=new THREE.Group();group.add(surface,errorPoints);scene.add(group);
      preview={identity:before,report:result.report,rule:selected};display();
      const bounds=new THREE.Box3().setFromObject(surface),sphere=bounds.getBoundingSphere(new THREE.Sphere()),r=Math.max(.001,sphere.radius),direction=camera.position.clone().sub(controls.target).normalize();
      controls.target.copy(sphere.center);camera.position.copy(sphere.center).addScaledVector(direction,r*2.8);camera.near=r/100;camera.far=r*100;camera.updateProjectionMatrix();controls.update();
      api.status('CAD fit ready. Inspect held-out error and inferred boundaries before saving.');
    }catch(e){clearPreview();api.status(e.message,true);}finally{api.setBusy(false);refresh();}
  };
  $('fit-cancel').onclick=()=>{clearPreview();refresh();api.status('Fit preview cancelled; source scan unchanged.');};
  $('fit-display').onchange=refresh;
  for(const id of ['fit-region','fit-kind','fit-controls','fit-smoothness','fit-tolerance','fit-thicken','fit-mm','fit-direction'])$(id).addEventListener('change',()=>{clearPreview();refresh();});
  async function inspectSaved(){
    const initial=api.state().lastInfo,kind=initial?.surface_fit?.body_available?'fitted-body':'fitted';
    for(let i=0;i<100;i++){
      const s=api.state();if(!s.lastInfo?.surface_fit||s.busy)return;
      if(s.shapes[kind]?.obj&&s.shapes[kind].version===s.lastInfo[kind]){clearPreview();api.showSaved(kind);return;}
      await new Promise(resolve=>setTimeout(resolve,100));
    }
    api.status('Fit saved; its display is loading. Use View → Fitted CAD surface shortly.');
  }
  $('fit-inspect').onclick=inspectSaved;
  $('fit-edit').onclick=async()=>{
    const s=api.state(),saved=s.lastInfo?.surface_fit;if(s.busy||!saved)return;
    const before=identity(s);api.setBusy(true);
    try{
      const result=await api.host('fitted.json?'+new URLSearchParams({name:s.lastInfo.name,version:saved.version}));
      if(identity(api.state())!==before)throw Error('The fitted scan changed. Reload its settings again.');
      const selected=result.rule;clearPreview();current={region:selected.region,source:source(s)};serial++;
      for(const [id,value] of [['fit-kind',selected.kind],['fit-controls',selected.controls],['fit-smoothness',selected.smoothness],['fit-tolerance',selected.tolerance_mm],['fit-mm',selected.mm||5],['fit-direction',selected.direction]])$(id).value=value;
      $('fit-thicken').checked=selected.mm>0;refresh();$('fit-region').value='current';api.open();
      api.status('Saved fit settings loaded. Adjust and preview before replacing the fit.');
    }catch(e){api.status(e.message,true);}finally{api.setBusy(false);refresh();}
  };
  $('fit-apply').onclick=async()=>{
    const s=api.state();if(s.busy||!preview||preview.identity!==identity(s))return;
    const selected={...preview.rule,source_hash:preview.report.source_hash},before=s.lastInfo.surface_fit?.version;
    await api.action('fit-surface',selected);
    if(api.state().lastInfo?.surface_fit?.version&&api.state().lastInfo.surface_fit.version!==before)await inspectSaved();
  };
  for(const [id,name] of [['dl-fit-surface','fitted.step'],['dl-fit-body','fitted-body.step'],['dl-fit-stl','fitted-body.stl']])$(id).onclick=()=>{
    const s=api.state(),report=s.lastInfo?.surface_fit;if(s.busy||!report||name.startsWith('fitted-body')&&!report.body_available)return;
    location.href=name+'?'+new URLSearchParams({name:s.lastInfo.name,version:report.version});
  };
  api.host('/api/state').then(state=>{checked=true;backend=!!state.cad_step_available;refresh();}).catch(()=>{checked=true;refresh();});
  return {refresh,clearPreview,display};
}
