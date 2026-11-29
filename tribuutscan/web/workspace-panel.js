// CAD-style palette, contextual properties and one fixed task action area.
const paths={
 view:'<path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/>',
 frames:'<rect x="7" y="3" width="14" height="14" rx="2"/><path d="M17 21H5a2 2 0 0 1-2-2V7M10 7h7M10 11h5"/>',
 align:'<path d="M12 2v20M2 12h20M9 5l3-3 3 3M19 9l3 3-3 3M9 19l3 3 3-3M5 9l-3 3 3 3"/>',
 brush:'<path d="m9 14 9-11 3 3-11 9M9 14c-4-2-6 2-5 4-1 1-2 1-2 1 5 3 10-1 7-5Z"/>',
 lasso:'<path d="M9 18c-5-1-7-4-6-7 1-4 6-7 11-6s8 4 7 8c-1 4-5 6-10 5"/><path d="M9 17c-2 1-1 5 2 5 4 0 3-5 0-5-3 0-4 3-1 4"/>',
 cut:'<path d="m4 5 8-3 8 3v14l-8 3-8-3ZM4 5l8 4 8-4M12 9v13M2 13l20-4"/>',
 crop:'<path d="M6 2v16h16M2 6h16v16M10 10h4v4h-4Z"/>',
 smooth:'<path d="M2 17c5 0 4-10 10-10s5 10 10 10M4 4h.01M20 4h.01M12 20h.01"/><circle cx="12" cy="7" r="2"/>',
 islands:'<path d="m3 13 5-3 5 3v6l-5 3-5-3ZM3 13l5 3 5-3M8 16v6m6-18 3-2 4 2v4l-4 2-3-2Z"/>',
 regions:'<path d="M3 5h6l2 3h10v12H3Z"/><path d="m8 13 2 2 5-5"/>',
 restore:'<path d="M3 10a9 9 0 1 1 2 9M3 3v7h7"/>',
 mesh:'<path d="m3 18 8-15 10 15H3Zm0 0 9-6 9 6M11 3l1 9"/><circle cx="3" cy="18" r="1.5"/><circle cx="11" cy="3" r="1.5"/><circle cx="21" cy="18" r="1.5"/>',
 fit:'<path d="M3 5c6-6 12 6 18 0v14c-6 6-12-6-18 0ZM3 12c6-6 12 6 18 0M9 3v15M15 6v15"/>',
 thicken:'<path d="m3 8 9-5 9 5-9 5-9-5Zm0 5 9 5 9-5M3 18l9 5 9-5"/>',
 rebuild:'<path d="M20 7a9 9 0 0 0-15-2L2 8m0-6v6h6m-4 9a9 9 0 0 0 15 2l3-3m0 6v-6h-6"/>',
 statistics:'<path d="M4 20V4m0 16h17M8 16v-5m5 5V7m5 9V3"/>',
 export:'<path d="M12 3v12m-4-4 4 4 4-4M4 15v6h16v-6"/>',
 undo:'<path d="m8 4-6 6 6 6M2 10h12c5 0 8 3 8 8"/>',
 redo:'<path d="m16 4 6 6-6 6m6-6H10c-5 0-8 3-8 8"/>',
 preview:'<path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/>',
 check:'<path d="m4 12 5 5L20 5"/>',
 close:'<path d="m6 6 12 12M18 6 6 18"/>',
 save:'<path d="M4 3h13l4 4v14H3V3h1Zm3 0v7h10V3M7 21v-7h10v7"/>',
 remove:'<path d="M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7"/>',
 file:'<path d="M5 2h9l5 5v15H5ZM14 2v6h5M8 13h8M8 17h6"/>',
 front:'<rect x="4" y="4" width="16" height="16" rx="1"/><path d="M8 16V8h8M8 12h6"/>',
 right:'<path d="m5 5 14-3v18L5 22ZM9 17V9h4a2 2 0 0 1 0 4H9m4 0 3 4"/>',
 top:'<path d="m3 9 9-6 9 6-9 7-9-7Zm9 7v6M3 9v7l9 6 9-6V9"/>',
};
const icon=name=>`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths[name]||paths.view}</svg>`;
export function installWorkspacePanel(api){
 const {$}=api;let active=null;
 const selected={view:'display',cleanup:'brush',mesh:'build'};
 const tools={
  display:{group:'view',label:'Display',icon:'view',note:'Model appearance and standard views'},
  statistics:{group:'view',label:'Scan info',icon:'statistics',note:'Saved geometry and capture information'},
  brush:{group:'cleanup',label:'Brush',icon:'brush',button:'brush-start',note:'Paint a depth-local selection'},
  lasso:{group:'cleanup',label:'Lasso',icon:'lasso',button:'lasso-start',note:'Draw a selection through the model'},
  cut:{group:'cleanup',label:'Cut',icon:'cut',note:'Plane, box and cylinder selections'},
  crop:{group:'cleanup',label:'Crop / base',icon:'crop',button:'crop-open',note:'Keep a volume and control the support plane'},
  smooth:{group:'cleanup',label:'Smooth',icon:'smooth',note:'Smooth only the selected mesh region'},
  islands:{group:'cleanup',label:'Islands',icon:'islands',note:'Remove small disconnected mesh components'},
  regions:{group:'cleanup',label:'Regions',icon:'regions',note:'Store and recall reusable selections'},
  restore:{group:'cleanup',label:'Restore',icon:'restore',note:'Restore regions removed by geometric cleanup'},
  build:{group:'mesh',label:'Build mesh',icon:'mesh',note:'Generate a surface from the saved scan'},
  fit:{group:'mesh',label:'Fit CAD',icon:'fit',note:'Fit a smooth CAD patch to selected points'},
  thicken:{group:'mesh',label:'Thicken',icon:'thicken',note:'Create a closed cutting shell from the mesh'},
  rebuild:{group:'mesh',label:'Rebuild',icon:'rebuild',note:'Point spacing and alignment optimisation'},
 };
 const actions={
  brush:[['brush-finish','Finish','check'],['lasso-delete','Delete','remove','danger'],['lasso-cancel','Clear','close']],
  lasso:[['selection-finish','Finish','check'],['lasso-delete','Delete','remove','danger'],['lasso-cancel','Clear','close']],
  cut:[['cut-preview','Preview','preview'],['lasso-delete','Delete','remove','danger'],['lasso-cancel','Clear','close']],
  smooth:[['smooth-preview','Preview','preview'],['smooth-apply','Apply','check','primary'],['lasso-cancel','Clear','close']],
  islands:[['island-preview','Preview','preview'],['island-apply','Remove','remove','danger'],['island-cancel','Cancel','close']],
  crop:[['crop-apply','Apply crop','check','primary'],['crop-cancel','Cancel','close']],
  regions:[['region-save','Store','save','primary'],['region-load','Select','regions'],['region-remove','Remove','remove','danger']],
  restore:[['cleanup-clear','Restore regions','restore','primary']],
  build:[['build-apply','Generate mesh','mesh','primary']],
  fit:[['fit-preview','Preview','preview'],['fit-apply','Save fit','save','primary'],['fit-cancel','Cancel','close']],
  thicken:[['thickness-preview','Preview','preview'],['thickness-apply','Save shell','save','primary'],['thickness-cancel','Cancel','close']],
  rebuild:[['rebuild-apply','Rebuild points','rebuild','primary'],['rebuild-optimise','Optimise poses','align']],
 };
 function markButton(button,label,name){
  if(!button)return;
  if(label)button.dataset.caption=label;
  const caption=button.dataset.caption||button.textContent.trim();
  // Some tools intentionally update their label as interaction modes change.
  const dynamic=button.textContent.trim();
  const text=button.id==='brush-finish'?(dynamic.includes('Cancel')?'Cancel':'Finish'):caption;
  if(button.id==='brush-finish'){button.title=dynamic.includes('Cancel')?'Cancel centre placement':'Finish painting and orbit the selection';button.setAttribute('aria-label',button.title);}
  if(button.dataset.drawn!==text||!button.querySelector('svg')){button.innerHTML=icon(name)+`<span></span>`;button.querySelector('span').textContent=text;button.dataset.drawn=text;}
 }
 // The existing command handlers remain attached to these same button elements.
 const meshButton=document.querySelector('#panel-mesh [data-action="mesh"]');meshButton.id='build-apply';
 const optimise=document.querySelector('#panel-mesh [data-action="optimise"]');optimise.id='rebuild-optimise';
 const spacing=document.createElement('label');spacing.textContent='Point spacing';
 const spacingChoice=document.createElement('select');spacingChoice.id='rebuild-spacing';
 for(const [value,label] of [['small','0.5 mm'],['medium','1 mm'],['large','2 mm']]){const option=document.createElement('option');option.value=value;option.textContent=label;spacingChoice.append(option);}
 spacingChoice.value='medium';spacing.append(spacingChoice);
 const rebuild=document.querySelector('[data-inspector="rebuild"]');rebuild.insertBefore(spacing,rebuild.firstChild);
 const rebuildApply=document.createElement('button');rebuildApply.id='rebuild-apply';rebuildApply.onclick=()=>document.querySelector(`[data-action="${spacingChoice.value}"]`).click();rebuild.append(rebuildApply);
 for(const value of ['small','medium','large'])$('panel-command-rack').append(document.querySelector(`#panel-mesh [data-action="${value}"]`));
 const paletteGroups={};
 for(const group of ['view','cleanup','mesh']){
  const palette=document.createElement('div');palette.className='tool-palette';palette.setAttribute('role','toolbar');palette.setAttribute('aria-label',group+' tools');palette.hidden=true;palette.dataset.workflow=group;
  for(const [name,tool] of Object.entries(tools))if(tool.group===group){
   const button=tool.button?$(tool.button):document.createElement('button');
   if(!button.id)button.id='tool-'+name;
   button.className='palette-tool';button.dataset.inspector=name;button.title=tool.note;button.setAttribute('aria-label',tool.label+' · '+tool.note);button.setAttribute('aria-pressed','false');
   markButton(button,tool.label,tool.icon);palette.append(button);
   button.addEventListener('click',()=>activate(group,name),true);
  }
  $('tool-palette-mount').append(palette);paletteGroups[group]=palette;
 }
 const actionButtons=new Set(Object.values(actions).flat().map(item=>item[0]));
 for(const id of actionButtons){const button=$(id);if(button)$('panel-command-rack').append(button);}
 // Standard views are compact viewport commands, not separate task saves.
 for(const button of document.querySelectorAll('[data-direction]')){button.classList.add('view-command');markButton(button,null,button.dataset.direction);}
 markButton($('reset'),'Fit view','view');markButton($('edit-undo'),'Undo','undo');markButton($('edit-redo'),'Redo','redo');
 markButton($('fit-selected'),'Fit CAD','fit');markButton($('selection-store'),'Store region','regions');
 for(const [id,label,name] of [['fit-inspect','Inspect','view'],['fit-edit','Edit settings','fit'],['thickness-inspect','Inspect shell','view'],['copy-scan','Save separate copy','save']])markButton($(id),label,name);
 for(const tab of document.querySelectorAll('[data-tool]'))markButton(tab,null,{view:'view',frames:'frames',align:'align',cleanup:'brush',mesh:'mesh',export:'export'}[tab.dataset.tool]);
 const exportGroups=[];
 const downloadList=document.querySelector('#panel-export .downloads');
 const exportList=document.createElement('div');exportList.className='export-groups';
 for(const [title,ids] of [['Scan geometry',['dl-ply','dl-mesh','dl-stl','dl-solid']],['CAD & cutting tools',['dl-thickness-stl','dl-thickness-step','dl-fit-surface','dl-fit-body','dl-fit-stl']],['Image',['dl-png']]]){
  const block=document.createElement('div');block.className='export-group';
  const heading=document.createElement('h3');heading.textContent=title;block.append(heading);
  const list=document.createElement('div');list.className='downloads';for(const id of ids)list.append($(id));block.append(list);exportList.append(block);exportGroups.push(block);
 }
 downloadList.replaceWith(exportList);
 function renderActions(name){
  const mount=$('tool-action-mount');for(const button of mount.querySelectorAll('button'))$('panel-command-rack').append(button);
  mount.replaceChildren();
  for(const [id,label,iconName,style] of actions[name]||[]){const button=$(id);button.classList.remove('primary','danger');if(style)button.classList.add(style);button.classList.add('task-command');markButton(button,label,iconName);mount.append(button);}
 }
 function activate(group,name){
  if(!tools[name])return;
  if(api.state().tool!==group){api.selectWorkflow(group);}
  if(active!==name){const old=active;active=name;selected[group]=name;if(old)api.leave(old,name);renderActions(name);}
  for(const panel of document.querySelectorAll('[data-inspector]'))if(panel.tagName==='SECTION')panel.hidden=panel.dataset.inspector!==name;
  for(const button of document.querySelectorAll('.palette-tool'))button.setAttribute('aria-pressed',String(button.dataset.inspector===name));
  $('active-tool-title').textContent=tools[name].label;$('active-tool-note').textContent=tools[name].note;$('active-tool-icon').innerHTML=icon(tools[name].icon);
  const content=document.querySelector('.tool-content');content.scrollTop=0;
  refresh();
 }
 function workflow(group){
  for(const [name,palette] of Object.entries(paletteGroups))palette.hidden=name!==group;
  if(selected[group])activate(group,selected[group]);
  else{
   if(active){const old=active;active=null;api.leave(old,null);}renderActions(null);
   $('active-tool-title').textContent=group==='export'?'Export & copies':'';$('active-tool-note').textContent=group==='export'?'Download the geometry available for this scan':'';$('active-tool-icon').innerHTML=icon('export');
  }
  refresh();
 }
 // Actions that can be invoked from code also reveal their corresponding property panel.
 for(const [id,name] of [['cut-preview','cut'],['smooth-preview','smooth'],['island-preview','islands'],['fit-preview','fit'],['fit-edit','fit'],['thickness-preview','thicken']]){
  $(id).addEventListener('click',()=>{if(active!==name)activate(tools[name].group,name);},true);
 }
 for(const id of ['cut-shape','cut-axis','fit-kind'])$(id).addEventListener('change',refresh);
 $('selection-finish').onclick=()=>{api.finishSelection();refresh();};
 $('selection-store').onclick=()=>activate('cleanup','regions');
 for(const palette of Object.values(paletteGroups))palette.addEventListener('keydown',event=>{
  const buttons=[...palette.querySelectorAll('button:not(:disabled)')],i=buttons.indexOf(document.activeElement);
  const columns=palette.dataset.workflow==='view'?2:4;
  const next={ArrowRight:(i+1)%buttons.length,ArrowLeft:(i+buttons.length-1)%buttons.length,ArrowDown:(i+columns)%buttons.length,ArrowUp:(i+buttons.length-columns)%buttons.length,Home:0,End:buttons.length-1}[event.key];
  if(next!==undefined&&buttons.length){event.preventDefault();buttons[next].focus();}
 });
 function exports(s){
  const info=s.lastInfo||{};
  const available={'dl-ply':!!s.data?.n,'dl-mesh':!!info.mesh,'dl-stl':!!info.mesh||!!info.stl,'dl-solid':!!info.solid,'dl-thickness-stl':!!info.thickening,'dl-thickness-step':!!info.thickening?.step_available,'dl-fit-surface':!!info.surface_fit,'dl-fit-body':!!info.surface_fit?.body_available,'dl-fit-stl':!!info.surface_fit?.body_available,'dl-png':!!s.data?.n};
  const formats={'dl-ply':'PLY','dl-mesh':'PLY','dl-stl':'STL','dl-solid':'PLY','dl-thickness-stl':'STL','dl-thickness-step':'STEP','dl-fit-surface':'STEP','dl-fit-body':'STEP','dl-fit-stl':'STL','dl-png':'PNG'};
  const names={'dl-ply':'Point cloud','dl-mesh':'Surface mesh','dl-stl':info.stl?'Printable mesh':'Surface mesh','dl-solid':'Coloured solid','dl-thickness-stl':'Thickened scan','dl-thickness-step':'Thickened scan','dl-fit-surface':'Fitted CAD surface','dl-fit-body':'Smooth cutting body','dl-fit-stl':'Smooth cutting body','dl-png':'Current viewport'};
  for(const [id,on] of Object.entries(available)){$(id).hidden=!on;$(id).dataset.format=formats[id];$(id).textContent=names[id];}
  for(const group of exportGroups)group.hidden=[...group.querySelectorAll('button')].every(button=>button.hidden);
 }
 function refresh(){
  const s=api.state(),nested=s.tool==='frames'||s.tool==='align',ready=s.lastInfo?.phase==='done'&&!!s.data?.n;
  $('active-task-heading').hidden=nested;$('tool-task-footer').hidden=nested||s.tool==='view'||s.tool==='export';
  $('selection-strip').hidden=s.tool!=='cleanup'||!s.selectedRegion;
  $('task-save-note').hidden=!actions[active]||s.tool==='view';
  $('task-save-note').textContent=s.lastInfo?.editing?'Changes save here. Undo restores the previous edit.':'The first edit creates a separate working copy.';
  if(s.tool==='cleanup'&&['brush','lasso','cut','smooth','regions'].includes(active))$('selection-shortcuts').hidden=!s.selectedRegion;
  else $('selection-shortcuts').hidden=true;
  for(const button of document.querySelectorAll('.palette-tool'))if(!['brush-start','lasso-start','crop-open'].includes(button.id))button.disabled=s.busy||button.closest('[data-workflow]').dataset.workflow!=='view'&&!ready;
  $('selection-finish').disabled=s.busy||!s.selectedRegion;$('selection-store').disabled=s.busy||!s.selectedRegion;
  $('rebuild-spacing').disabled=s.busy||!ready;$('rebuild-apply').disabled=s.busy||!ready;
  if(active==='crop'){$('crop-apply').disabled ||= $('cropbox').hidden;$('crop-cancel').disabled=s.busy||$('cropbox').hidden;}
  const cutKind=$('cut-shape').value,axis=$('cut-axis').value;
  $('cut-axis').closest('label').hidden=cutKind==='box';
  for(const coordinate of ['x','y','z']){const label=$('cut-'+coordinate).closest('label');label.hidden=cutKind==='plane'&&coordinate!==axis;label.firstChild.nodeValue=coordinate.toUpperCase()+(cutKind==='plane'?' offset · mm':'');}
  $('cut-x').closest('.coordinate-grid').style.gridTemplateColumns=cutKind==='plane'?'1fr':'repeat(3,minmax(0,1fr))';
  for(const id of ['fit-controls','fit-smoothness'])$(id).closest('label').hidden=$('fit-kind').value==='plane';
  $('fit-saved-result').hidden=!s.lastInfo?.surface_fit;$('thicken-saved-result').hidden=!s.lastInfo?.thickening;
  // Preserve dynamic interaction labels supplied by the brush and host modules.
  if(active==='brush')markButton($('brush-finish'),null,'check');
  exports(s);
 }
 workflow(api.state().tool||'view');
 return {workflow,activate,refresh};
}
