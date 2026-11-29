// World-space selectors shared by brush painting, primitive cuts and named regions.
export function regionMask(xyz, rule) {
  const mask=new Uint8Array(xyz.length/3),kind=rule.kind||'lasso';
  for(let i=0;i<mask.length;i++){
    const x=xyz[i*3],y=xyz[i*3+1],z=xyz[i*3+2];let inside=false;
    if(kind==='brush'){
      for(const [a,b,c,r] of rule.stamps)if((x-a)**2+(y-b)**2+(z-c)**2<=r*r)inside=r>0;
    }else if(kind==='box')inside=[x,y,z].every((v,j)=>Math.abs(v-rule.center[j])<=rule.half[j]);
    else if(kind==='cylinder'){
      const d=[x,y,z].map((v,j)=>v-rule.center[j]),along=d.reduce((sum,v,j)=>sum+v*rule.axis[j],0);
      inside=Math.abs(along)<=rule.half_length&&d.reduce((sum,v,j)=>sum+(v-along*rule.axis[j])**2,0)<=rule.radius**2;
    }else if(kind==='plane')inside=x*rule.normal[0]+y*rule.normal[1]+z*rule.normal[2]<=rule.offset;
    else{
      const q=rule.matrix.map(row=>row[0]*x+row[1]*y+row[2]*z+row[3]);
      if(q[3]<=0||q[2]/q[3]<-1||q[2]/q[3]>1)continue;
      const px=q[0]/q[3],py=q[1]/q[3],p=rule.polygon;
      for(let a=0,b=p.length-1;a<p.length;b=a++)if((p[a][1]>py)!==(p[b][1]>py)&&px<(p[b][0]-p[a][0])*(py-p[a][1])/(p[b][1]-p[a][1])+p[a][0])inside=!inside;
    }
    mask[i]=(rule.invert?!inside:inside)?1:0;
  }
  return mask;
}

export function installRegionTools(api){
  const {THREE,$,canvas,camera,controls,scene}=api;
  let painting=false,picking=false,pointer=null,stamps=[],paintMask=null,stampAt=0,lastStamp=null,helper=null,surfacePreview=null,snapshot=null,listKey='',pending=false;
  const ray=new THREE.Raycaster(),mouse=new THREE.Vector2();
  const number=(id,min,max)=>{const n=Number($(id).value);if(!Number.isFinite(n)||n<min||n>max)throw Error(`Choose ${id.replaceAll('-',' ')} between ${min} and ${max}.`);return n;};
  const rounded=n=>Number(n.toFixed(6));
  const signature=s=>JSON.stringify([s.lastInfo?.name,s.lastInfo?.version,s.lastInfo?.mesh]);
  function remember(){snapshot=signature(api.state());}
  function unlock(){painting=false;picking=false;const id=pointer;pointer=null;if(id!==null&&canvas.hasPointerCapture(id))canvas.releasePointerCapture(id);controls.enabled=true;controls.enableDamping=true;}
  function dropHelper(){if(helper){scene.remove(helper);helper.geometry.dispose();helper.material.dispose();helper=null;}}
  function restoreSurface(){if(surfacePreview){surfacePreview.obj.geometry.setAttribute('color',surfacePreview.color);surfacePreview=null;}}
  function clear(){unlock();stamps=[];paintMask=null;lastStamp=null;snapshot=null;dropHelper();restoreSurface();}
  function ready(){const s=api.state();return !s.busy&&s.tool==='cleanup'&&s.lastInfo?.phase==='done'&&s.data?.n&&location.pathname.startsWith('/model/');}
  function refresh(){
    const s=api.state(),enabled=!!ready(),selected=!!s.selectedRegion;
    if(snapshot&&signature(s)!==snapshot&&!s.busy){api.clear();return;}
    for(const id of ['brush-start','cut-preview','cut-pick'])$(id).disabled=!enabled;
    $('brush-finish').textContent=picking?'Cancel placement':'Finish painting';
    $('brush-finish').disabled=!enabled||(!painting&&!picking);
    for(const id of ['smooth-preview','smooth-apply'])$(id).disabled=!enabled||!selected||!s.lastInfo?.mesh||pending;
    $('smooth-preview').disabled ||= !s.mesh||s.meshVersion!==s.lastInfo?.mesh;
    $('region-save').disabled=!enabled||!selected;
    for(const id of ['region-load','region-remove'])$(id).disabled=!enabled||!$('region-list').value||pending;
    for(const id of ['brush-radius','cut-shape','cut-axis','cut-side','cut-x','cut-y','cut-z','cut-width','cut-height','cut-depth','cut-radius','cut-length','region-name','region-list','smooth-iterations','smooth-strength','smooth-limit'])$(id).disabled=s.busy;
    const key=JSON.stringify([s.lastInfo?.name,s.lastInfo?.session?.saved_regions]);
    if(key!==listKey){
      listKey=key;const old=$('region-list').value;
      const items=s.lastInfo?.session?.saved_regions||[];
      $('region-list').replaceChildren(...(items.length?items:[{id:'',name:'No saved regions'}]).map(item=>{const option=document.createElement('option');option.value=item.id;option.textContent=item.name;return option;}));
      if(items.some(item=>item.id===old))$('region-list').value=old;
      for(const id of ['region-load','region-remove'])$(id).disabled=!enabled||!$('region-list').value||pending;
    }
  }
  function hint(text){$('view-hint').textContent=text;}
  function finish(){unlock();$('selection-count').textContent=$('selection-count').textContent.replace('Finish painting to orbit.','Orbit to inspect.');hint('Drag to orbit · pink selection remains · apply an edit or clear selection');api.refresh();}
  function hit(event){
    const s=api.state(),rect=canvas.getBoundingClientRect();if(!s.points||!s.data)return null;
    mouse.set((event.clientX-rect.left)/rect.width*2-1,-(event.clientY-rect.top)/rect.height*2+1);
    camera.updateMatrixWorld(true);s.points.updateMatrixWorld(true);
    ray.params.Points.threshold=Math.max(.0003,camera.position.distanceTo(controls.target)*Math.tan(camera.fov*Math.PI/360)*16/rect.height);
    ray.setFromCamera(mouse,camera);
    const pick=ray.intersectObject(s.points,false)[0];
    return pick?s.data.xyz.slice(pick.index*3,pick.index*3+3):null;
  }
  function showHelper(rule){
    dropHelper();let geometry;
    if(rule.kind==='brush'){
      const [x,y,z,r]=rule.stamps.at(-1);geometry=new THREE.SphereGeometry(Math.abs(r),20,12);helper=new THREE.Mesh(geometry,new THREE.MeshBasicMaterial({color:r>0?0x73dbb0:0xffc45c,wireframe:true,transparent:true,opacity:.5,depthWrite:false}));helper.position.set(x,y,z);
    }else{
      if(rule.kind==='box')geometry=new THREE.BoxGeometry(...rule.half.map(v=>v*2));
      else if(rule.kind==='cylinder')geometry=new THREE.CylinderGeometry(rule.radius,rule.radius,rule.half_length*2,32,1,true);
      else{const s=api.state(),a=new THREE.Box3().setFromBufferAttribute(s.points.geometry.getAttribute('position')).getSize(new THREE.Vector3()).length();geometry=new THREE.PlaneGeometry(Math.max(.02,a),Math.max(.02,a));}
      helper=new THREE.Mesh(geometry,new THREE.MeshBasicMaterial({color:0x73dbb0,wireframe:true,transparent:true,opacity:.5,depthWrite:false,side:THREE.DoubleSide}));
      if(rule.center)helper.position.set(...rule.center);
      if(rule.kind==='cylinder')helper.quaternion.setFromUnitVectors(new THREE.Vector3(0,1,0),new THREE.Vector3(...rule.axis));
      if(rule.kind==='plane'){helper.quaternion.setFromUnitVectors(new THREE.Vector3(0,0,1),new THREE.Vector3(...rule.normal));helper.position.copy(new THREE.Vector3(...rule.normal).multiplyScalar(rule.offset));}
    }
    scene.add(helper);
  }
  function choose(rule,caption){
    const s=api.state();restoreSurface();remember();api.showCloud();api.select(rule,regionMask(s.data.xyz,rule),caption);showHelper(rule);
  }
  $('brush-start').onclick=()=>{
    if(!ready())return;
    api.clear();painting=true;paintMask=new Uint8Array(api.state().data.n);controls.enableDamping=false;controls.update();controls.enabled=false;api.showCloud();remember();
    hint('Paint with left-drag · Shift erases selection · Finish painting to orbit');api.status('Paint the scan, then finish painting to inspect your selection.');api.refresh();
  };
  $('brush-finish').onclick=finish;
  function paint(event){
    if(performance.now()-stampAt<35&&event.type==='pointermove')return;
    const center=hit(event);if(!center)return;
    let radius;try{radius=number('brush-radius',.5,100)/1000;}catch(e){api.status(e.message,true);return;}
    const sign=event.shiftKey?-1:1;
    if(lastStamp&&lastStamp[3]===sign*radius&&Math.hypot(...center.map((v,j)=>v-lastStamp[j]))<radius*.3)return;
    if(stamps.length>=96){finish();api.status('Brush stroke limit reached. Save this region or apply the edit, then paint another selection.');return;}
    stampAt=performance.now();lastStamp=[...Array.from(center,rounded),rounded(sign*radius)];stamps.push(lastStamp);
    const s=api.state(),[a,b,c,r]=lastStamp;
    for(let i=0;i<s.data.n;i++)if((s.data.xyz[i*3]-a)**2+(s.data.xyz[i*3+1]-b)**2+(s.data.xyz[i*3+2]-c)**2<=r*r)paintMask[i]=r>0?1:0;
    const rule={kind:'brush',stamps:stamps.map(v=>v.slice())};remember();
    api.select(rule,paintMask,`${stamps.length}/96 brush stamps. Finish painting to orbit.`);showHelper(rule);
  }
  canvas.addEventListener('pointerdown',event=>{
    if(!ready()||(!painting&&!picking)||event.button!==0||pointer!==null)return;
    event.preventDefault();event.stopImmediatePropagation();
    if(picking){const center=hit(event);if(center){['x','y','z'].forEach((v,j)=>$('cut-'+v).value=rounded(center[j]*1000));finish();$('cut-preview').onclick();}return;}
    pointer=event.pointerId;canvas.setPointerCapture(pointer);paint(event);
  },true);
  canvas.addEventListener('pointermove',event=>{if(!painting||!ready()||event.pointerId!==pointer)return;event.preventDefault();event.stopImmediatePropagation();paint(event);},true);
  function release(event){if(pointer===null||event.pointerId!==pointer)return;const id=pointer;pointer=null;if(canvas.hasPointerCapture(id))canvas.releasePointerCapture(id);}
  canvas.addEventListener('pointerup',event=>{if(pointer===null||event.pointerId!==pointer)return;event.preventDefault();event.stopImmediatePropagation();paint(event);release(event);},true);
  for(const type of ['pointercancel','lostpointercapture'])canvas.addEventListener(type,release);
  window.addEventListener('blur',()=>{if(painting||picking)finish();});
  window.addEventListener('keydown',event=>{if(event.key==='Escape'&&!api.state().busy&&(painting||picking||snapshot))api.clear();});
  function primitive(){
    const kind=$('cut-shape').value,axis=['x','y','z'].map(v=>v===$('cut-axis').value?1:0),center=['x','y','z'].map(v=>number('cut-'+v,-10000,10000)/1000),invert=$('cut-side').value==='outside';
    if(kind==='plane')return {kind,normal:axis,offset:center[axis.indexOf(1)],invert};
    if(kind==='box')return {kind,center,half:['width','height','depth'].map(v=>number('cut-'+v,.2,10000)/2000),invert};
    return {kind,center,axis,radius:number('cut-radius',.1,5000)/1000,half_length:number('cut-length',.2,10000)/2000,invert};
  }
  $('cut-preview').onclick=()=>{if(!ready())return;try{const rule=primitive();api.clear();choose(rule,'Geometric cut preview. Inspect before deleting.');api.status('Pink points will be removed by Delete selected region.');}catch(e){api.status(e.message,true);}};
  $('cut-shape').onchange=()=>{$('cut-box-fields').hidden=$('cut-shape').value!=='box';$('cut-cylinder-fields').hidden=$('cut-shape').value!=='cylinder';};
  $('cut-pick').onclick=()=>{if(!ready())return;api.clear();picking=true;controls.enableDamping=false;controls.update();controls.enabled=false;api.showCloud();remember();hint('Click the scan to place the cutting shape. Finish painting or Escape cancels.');api.refresh();};
  $('region-list').onchange=refresh;
  $('region-save').onclick=async()=>{
    const s=api.state();if(!ready()||!s.selectedRegion)return;
    const name=$('region-name').value.trim();if(!name){api.status('Enter a name for this selection.',true);return;}
    await api.action('save-region',{name,region:s.selectedRegion});
  };
  $('region-load').onclick=async()=>{
    if(!ready()||!$('region-list').value||pending)return;
    const before=api.state(),key=signature(before),id=$('region-list').value;pending=true;refresh();
    try{
      const values=await api.host('regions.json');
      if(signature(api.state())!==key||values.name!==before.lastInfo.name||values.version!==before.lastInfo.version)throw Error('The scan changed. Select the region again.');
      const item=values.regions.find(v=>v.id===id);if(!item)throw Error('This region was removed. Reload the scan.');
      api.clear();$('region-name').value=item.name;choose(item.region,'Saved region: '+item.name);api.status('Selected saved region: '+item.name);
    }catch(e){api.status(e.message,true);}finally{pending=false;refresh();}
  };
  $('region-remove').onclick=async()=>{if(ready()&&$('region-list').value)await api.action('remove-region',{id:$('region-list').value});};
  $('smooth-preview').onclick=()=>{
    const s=api.state();if(!ready()||!s.selectedRegion||!s.mesh||s.meshVersion!==s.lastInfo.mesh)return;
    finish();restoreSurface();remember();const geometry=s.mesh.geometry,color=geometry.getAttribute('color');surfacePreview={obj:s.mesh,color:color.clone()};
    const rgb=color.array.slice(),mask=regionMask(geometry.getAttribute('position').array,s.selectedRegion);let count=0;
    for(let i=0;i<mask.length;i++)if(mask[i]){rgb.set([1,.25,.4],i*3);count++;}
    geometry.setAttribute('color',new THREE.BufferAttribute(rgb,3));api.showMesh();api.status(`${count.toLocaleString()} surface vertices selected. Boundaries and sharp edges stay anchored during smoothing.`);
  };
  $('smooth-apply').onclick=async()=>{
    const s=api.state();if(!ready()||!s.selectedRegion||!s.lastInfo.mesh)return;
    try{
      const iterations=number('smooth-iterations',1,20);if(!Number.isInteger(iterations))throw Error('Choose a whole number of passes.');
      const rule={region:s.selectedRegion,mesh_version:s.lastInfo.mesh,iterations,strength:number('smooth-strength',.05,.5),max_mm:number('smooth-limit',.01,5)};
      finish();await api.action('smooth-region',rule);
    }catch(e){api.status(e.message,true);}
  };
  return {clear,refresh,remember};
}
