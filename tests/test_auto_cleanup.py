"""Preparation must preserve thin geometry, originals, undo and subsequent rebuilds."""
import json
from pathlib import Path
import tempfile
from unittest.mock import patch

import numpy as np
from tribuutscan import auto_cleanup, alignment, cloud, edit_session, pointcloud, view3d
from test_alignment import hashes, make_session


def point_session(root, name='source-scan', base=True):
    path = root / name; path.mkdir()
    main = np.array([[x, -10, z] for x in range(-20, 21) for z in range(250, 291)], float)
    lip = np.array([[x, -10, 270] for x in range(20, 51)], float)
    dust = np.array([[80 + x * .2, -10, 270] for x in range(5)])
    other = np.array([[-80 + x, -10, 270 + z] for x in range(10) for z in range(10)], float)
    table = np.array([[x, 0, z] for x in range(-20, 21) for z in range(250, 291)], float)
    points = np.concatenate([main, lip, dust, other] + ([table] if base else []))
    pointcloud.write_ply(path / 'cloud.ply', points * [.001, -.001, -.001], np.full(points.shape, 150, np.uint8),
                         normals=np.tile([0, 1., 0], (len(points), 1)), seen=np.full(len(points), 4))
    (path / 'session.json').write_text(json.dumps(dict(mode='still' if base else 'free', preset='small',
        point_distance_mm=.5, min_seen=3, remove_base=False, crop_axes=np.eye(3).tolist())))
    (path / 'scene.json').write_text(json.dumps(dict(mode='still' if base else 'free',
        plane=[[0, -1, 0], 0] if base else None, axis=[0, 0, 270], radius=150, top=50, ball=None)))
    return path, main, lip, dust, other, table


def test_prepare_preserves_original_lip_and_large_parts_and_can_be_undone():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp); source, main, lip, dust, other, table = point_session(root)
        original = hashes(source); out = root / 'prepared-scan'
        auto_cleanup.prepare(source, out, alignment.version(source))
        assert hashes(source) == original
        rec = view3d.read_ply(out / 'cloud.ply'); points = auto_cleanup.xyz(rec)
        assert len(points) == len(main) + len(lip) + len(other)
        policy = auto_cleanup.load(out)
        assert policy['base_points_removed'] == len(table) and policy['removed_fragments'] == 1
        assert policy['review_fragments'] == 1 and auto_cleanup.keep(lip, policy).all()
        assert not auto_cleanup.keep(dust, policy).any()
        assert rec.dtype.names == view3d.read_ply(source / 'cloud.ply').dtype.names
        assert auto_cleanup.working_copy(source) == out
        edit_session.edit(out, 'undo')
        assert (out / 'cloud.ply').read_bytes() == (source / 'cloud.ply').read_bytes()
        assert edit_session.metadata(out)['preparation_done']
        assert auto_cleanup.working_copy(source) == out  # never rerun on reopen after Undo
        edit_session.edit(out, 'redo')
        assert auto_cleanup.load(out)['active']
        edit_session.edit(out, 'restore-preparation')
        assert not auto_cleanup.load(out)['active']
        assert (out / 'cloud.ply').read_bytes() == (source / 'cloud.ply').read_bytes()
        assert hashes(source) == original
        assert auto_cleanup.working_copy(source, [out.name]) is None
        (source / 'session.json').write_text((source / 'session.json').read_text() + '\n')
        assert auto_cleanup.working_copy(source) is None


def test_no_support_plane_does_not_guess_a_base_or_smooth_surface():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp); source, *_ = point_session(root, base=False)
        out = root / 'prepared-scan'; auto_cleanup.prepare(source, out, alignment.version(source))
        assert not auto_cleanup.load(out)['base_detected']
        before = view3d.read_ply(source / 'cloud.ply'); after = view3d.read_ply(out / 'cloud.ply')
        assert after.tobytes() == before[np.r_[np.ones(1712, bool), np.zeros(5, bool), np.ones(100, bool)]].tobytes()


def test_failure_publishes_no_partial_working_copy():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp); source, *_ = point_session(root); before = hashes(source)
        with patch.object(auto_cleanup, 'fragments', side_effect=RuntimeError('simulated failure')):
            try:
                auto_cleanup.prepare(source, root / 'failed-scan', alignment.version(source))
            except RuntimeError:
                pass
            else:
                raise AssertionError('Failed preparation was published')
        assert hashes(source) == before and not (root / 'failed-scan').exists()
        assert not list(root.glob('.prepare-*'))


def test_policy_survives_remerge_crop_and_base_restore_and_filters_mesh_vertices():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp); source = make_session(root, 'source-scan')
        # Add a separated crumb to all archived camera-space frames and the fused state.
        scanner = cloud.Scanner.restore(source, log=lambda *_: None)
        try:
            for index, (points, colours, normals) in scanner.merged_data.items():
                scanner.merged_data[index] = (np.r_[points, [[80, 0, 260]]].astype(np.float32),
                    np.r_[colours, [[150, 150, 150]]].astype(np.uint8),
                    np.r_[normals, [[0, 0, -1]]].astype(np.float32))
            scanner.remerge({}); scanner.save(source)
        finally:
            scanner.discard()
        out = root / 'prepared-scan'; auto_cleanup.prepare(source, out, alignment.version(source))
        initial = len(view3d.read_ply(out / 'cloud.ply'))
        assert auto_cleanup.load(out)['removed_fragments'] == 1
        restored = cloud.Scanner.restore(out, log=lambda *_: None)
        try:
            assert not restored.output_mask(np.array([[80, 0, 260]])).any()
            restored.remerge({}); restored.save(out)
        finally:
            restored.discard()
        assert len(view3d.read_ply(out / 'cloud.ply')) == initial
        assert json.loads((out / 'session.json').read_text())['preparation']['active']
        edit_session.edit(out, 'crop', box=[-1, -100, -400, 7, 100, -100])
        edit_session.edit(out, 'crop-off')
        assert len(view3d.read_ply(out / 'cloud.ply')) == initial
        edit_session.edit(out, 'restore-preparation')
        assert len(view3d.read_ply(out / 'cloud.ply')) == initial + 1


def test_existing_mesh_is_filtered_without_resampling_and_stale_exports_retired():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp); source,*_=point_session(root)
        vertices=np.array([[0, -10, 260], [1, -10, 260], [0, -10, 261],
                           [0, 0, 260], [1, 0, 260], [0, 0, 261],
                           [80, -10, 270], [80.2, -10, 270], [80, -10, 270.2]])
        pointcloud.write_mesh_ply(source/'mesh.ply', vertices*[.001,-.001,-.001],
            np.full(vertices.shape, 150, np.uint8), np.arange(9).reshape(-1,3))
        (source/'mesh.stl').write_bytes(b'old solid'); (source/'solid.ply').write_bytes(b'old solid')
        out=root/'prepared-scan';auto_cleanup.prepare(source,out,alignment.version(source))
        rec,faces=view3d.read_ply(out/'mesh.ply',faces=True)
        assert len(faces)==1 and len(rec)==3
        assert np.allclose(auto_cleanup.xyz(rec), vertices[:3])
        assert not (out/'mesh.stl').exists() and not (out/'solid.ply').exists()
        edit_session.edit(out,'undo')
        assert (out/'mesh.stl').read_bytes()==b'old solid'


def test_open_dispatch_creates_or_reuses_working_copy_and_respects_busy_and_demo():
    from test_webapp import idle_dispatcher, dispatch
    from tribuutscan import frames, webapp
    with idle_dispatcher() as (service, app):
        source,*_=point_session(frames.CAPTURES)
        with patch.object(service, 'saved_job', return_value={'output':'new-scan'}) as job:
            result=dispatch(service,'open',name=source.name)
            assert result['preparing'] and job.call_args.args[1]['operation']=='prepare-open'
        out=frames.CAPTURES/'prepared-scan'; auto_cleanup.prepare(source,out,alignment.version(source))
        with patch.object(service,'saved_job',side_effect=AssertionError('Must reuse prepared copy')):
            assert not dispatch(service,'open',name=source.name)['preparing']
            assert service.model.file.ply.parent==out
            edit_session.edit(out,'undo')
            dispatch(service,'open',name=source.name)
            assert service.model.file.ply.parent==out
        app.scan_state='scanning'
        try: dispatch(service,'open',name=source.name)
        except webapp.Conflict: pass
        else: raise AssertionError('Opened while scanning')
        app.scan_state='idle';service.demo=True
        with patch.object(service,'saved_job',side_effect=AssertionError('Demo must not write')):
            dispatch(service,'open',name=source.name)
            assert service.model.file.ply.parent==source


def test_platform_above_desk_is_detected_without_a_rotation_label_but_flat_parts_and_rims_are_kept():
    disk = np.array([[x, -40, z] for x in range(-100,101,2) for z in range(-100,101,2) if x*x+z*z<10000],float)
    subject = np.array([[x, -48, z] for x in range(-35,36,2) for z in range(-35,36,2) if x*x+z*z<35**2],float)
    support=(np.array([0.,-1,0]),0.)
    refined,found=auto_cleanup.platform_plane(np.r_[disk,subject],support,{'object_turns':True})
    assert found and np.allclose(refined[0],support[0]) and np.isclose(refined[1],-40)
    policy=dict(active=True,support_plane=[refined[0].tolist(),refined[1]])
    assert not auto_cleanup.base_keep(disk,policy).any() and auto_cleanup.base_keep(subject,policy).all()
    assert auto_cleanup.base_keep(disk,policy,False).all()
    assert not auto_cleanup.platform_plane(disk,support,{'object_turns':True})[1]
    assert auto_cleanup.platform_plane(np.r_[disk,subject],support,{'object_turns':False,'mode':'still'})[1]
    assert not auto_cleanup.platform_plane(np.r_[disk,subject],support,{'object_turns':False,'mode':'free'})[1]
    rim=disk[np.linalg.norm(disk[:,[0,2]],axis=1)>88].copy();rim[:,1]=-48
    assert not auto_cleanup.platform_plane(np.r_[disk,rim],support,{'object_turns':True})[1]


def test_legacy_base_restore_keeps_fragment_cleanup_and_supports_undo():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);source,*_=point_session(root);out=root/'prepared-scan'
        auto_cleanup.prepare(source,out,alignment.version(source))
        cleaned=len(view3d.read_ply(out/'cloud.ply'))
        edit_session.edit(out,'base-on')
        restored=len(view3d.read_ply(out/'cloud.ply'))
        assert restored>cleaned and auto_cleanup.load(out)['active']
        assert auto_cleanup.keep(np.array([[80,-10,270]]),auto_cleanup.load(out)).tolist()==[False]
        edit_session.edit(out,'undo');assert len(view3d.read_ply(out/'cloud.ply'))==cleaned


def test_before_endpoint_requires_pairing_and_current_selection():
    from test_webapp import running_service,client
    from tribuutscan import frames
    from urllib.parse import urlencode
    with running_service() as (service,base):
        source,*_=point_session(frames.CAPTURES);out=frames.CAPTURES/'prepared-scan'
        auto_cleanup.prepare(source,out,alignment.version(source));service.model.file=view3d.FileSource(out)
        guest=client(base,paired=False);assert guest('/model/before.bin')[0]==401
        request=client(base);info=json.loads(request('/model/info.json')[1])
        route='/model/before.bin?'+urlencode(dict(name=info['name'],version=info['version']))
        status,body,_=request(route);assert status==200
        assert body==view3d.pack_cloud(view3d.read_ply(source/'cloud.ply'))
        assert request(route.replace('before.bin','base-review.bin'))[0]==200
        assert guest('/model/base-review.bin')[0]==401
        assert request(route.replace(info['version'],'stale'))[0]==409
        with patch.object(service,'processing',__import__('types').SimpleNamespace(poll=lambda:None)):
            assert request(route)[0]==409


def test_separate_copy_of_prepared_scan_keeps_policy_and_is_not_prepared_again():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);source,*_=point_session(root);out=root/'prepared-scan'
        auto_cleanup.prepare(source,out,alignment.version(source));copy=root/'separate-scan'
        edit_session.clone(out,copy,alignment.version(out))
        assert edit_session.metadata(copy)['preparation_done']
        assert (copy/auto_cleanup.CELLS).read_bytes()==(out/auto_cleanup.CELLS).read_bytes()
        assert (copy/auto_cleanup.BEFORE).read_bytes()==(out/auto_cleanup.BEFORE).read_bytes()


def test_regenerated_surface_rejects_fragments_and_solid_does_not_bridge_cleanup():
    from types import SimpleNamespace
    from tribuutscan import fusion,solid
    from tribuutscan.cloud import pack
    vertices=np.array([[0.,0,250],[1.,0,250],[0.,1,250],[80.,0,250],[81.,0,250],[80.,1,250]])
    triangles=np.arange(6).reshape(2,3);colours=np.full(vertices.shape,150,np.uint8)
    keys=np.unique(pack(np.floor(vertices[3:]/3+1e-5).astype(np.int64)))
    policy=dict(active=True,cell_mm=3,keys=keys,support_plane=[[0.,-1,0],-40],platform_detected=True)
    engine=SimpleNamespace(mesh=lambda weight:(vertices,triangles,colours))
    v,t,_=fusion.extract(engine,lambda points:auto_cleanup.keep(points,policy))
    assert len(t)==1 and np.allclose(v,vertices[:3])
    scanner=SimpleNamespace(automatic=policy,remove_base=True,crop=None,scene=SimpleNamespace(mode='still',plane=([0,-1,0],0)),cleanup=[])
    planes=fusion.printing_planes(scanner,vertices)
    assert np.allclose(planes[-1][0],[0,-1,0]) and planes[-1][1]==-40
    with tempfile.TemporaryDirectory() as tmp:
        with patch.object(fusion,'fuse_scan',return_value=(vertices[:3],triangles[:1],colours[:3],{})), \
             patch.object(solid,'close',return_value=(vertices,triangles,colours,{'edges_closed':True})), \
             patch.object(fusion,'write_mesh') as writer:
            report=fusion.make_mesh(tmp,scanner=scanner)
        assert not report['solid']['edges_closed']
        assert writer.call_args.args[-1] is None


def thin_part_on_base(same_colour=False):
    base=np.array([[x,0,z] for x in range(-60,61) for z in range(-60,61) if x*x+z*z<3600],float)
    low=np.array([[x,-.2,z] for x in range(-35,36) for z in range(-35,36) if 15**2<x*x+z*z<35**2],float)
    wall=np.array([[35*np.cos(a),-h,35*np.sin(a)] for a in np.linspace(0,2*np.pi,300,endpoint=False) for h in np.arange(.2,6.1,.4)],float)
    points=np.r_[base,low,wall]
    colour=np.tile([65,75,90],(len(points),1)).astype(np.uint8)
    if not same_colour:colour[len(base):]=[95,90,65]
    import io
    f=io.BytesIO();pointcloud.write_ply(f,points*[.001,-.001,-.001],colour,normals=np.tile([0,1.,0],(len(points),1)))
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'cloud.ply';path.write_bytes(f.getvalue());rec=view3d.read_ply(path)
    return points,rec,len(base),len(low)


def test_surface_evidence_preserves_a_low_flange_that_a_plane_cut_would_destroy():
    points,rec,nbase,nlow=thin_part_on_base()
    mask,base_keys,review_keys,report=auto_cleanup.surface_base(points,rec,(np.array([0.,-1,0]),0),.25)
    assert report['colour_separated']
    assert mask[nbase:nbase+nlow].all(), 'The 0.2 mm high model flange must survive'
    assert (~mask[:nbase]).mean()>.95, 'The surrounding support must still be removed'
    policy=dict(active=True,support_plane=[[0,-1,0],0],base_keys=base_keys,review_keys=review_keys,**report)
    assert np.array_equal(auto_cleanup.base_keep(points,policy),mask)
    assert auto_cleanup.base_keep(points,policy,False).all()


def test_same_colour_contact_is_retained_for_review_instead_of_shaving_the_model():
    points,rec,nbase,nlow=thin_part_on_base(same_colour=True)
    mask,base_keys,review_keys,report=auto_cleanup.surface_base(points,rec,(np.array([0.,-1,0]),0),.25)
    assert not report['colour_separated']
    assert mask[nbase:nbase+nlow].all(), 'Ambiguity must preserve the thin part'
    assert report['uncertain_base_points']>0 and len(review_keys)>0
    policy=dict(active=True,support_plane=[[0,-1,0],0],base_keys=base_keys,review_keys=review_keys,**report)
    assert auto_cleanup.review_mask(points[nbase:nbase+nlow],policy).all()


def test_upgrading_old_base_rule_is_one_undoable_edit_and_keeps_manual_rules():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);source,*_=point_session(root);out=root/'prepared-scan'
        auto_cleanup.prepare(source,out,alignment.version(source))
        path=out/auto_cleanup.POLICY;old=json.loads(path.read_text());old.pop('base_method');path.write_text(json.dumps(old))
        info=json.loads((out/'session.json').read_text());info['preparation']=old;(out/'session.json').write_text(json.dumps(info))
        note=edit_session.metadata(out);note.pop('base_cleanup_version',None);edit_session.write_meta(out,note)
        rules=out/'cleanup.json';rules.write_text(json.dumps([dict(kind='box',center=[1,1,1],half=[.001,.001,.001])]))
        revision=out/edit_session.HISTORY/note['revisions'][note['cursor']]
        for name in (auto_cleanup.POLICY,'session.json','cleanup.json'):
            (revision/name).write_bytes((out/name).read_bytes())
        assert auto_cleanup.needs_upgrade(out)
        original=hashes(source);geometry=(out/'cloud.ply').read_bytes()
        note=edit_session.metadata(out);steps=len(note['revisions'])
        auto_cleanup.prepare(out)
        assert not auto_cleanup.needs_upgrade(out) and len(edit_session.metadata(out)['revisions'])==steps+1
        assert rules.exists() and edit_session.metadata(out)['base_cleanup_version']==2
        edit_session.edit(out,'undo');assert auto_cleanup.needs_upgrade(out)
        assert (out/'cloud.ply').read_bytes()==geometry and hashes(source)==original


def test_undoing_an_upgrade_is_respected_when_the_original_is_reopened():
    from test_webapp import idle_dispatcher,dispatch
    from tribuutscan import frames
    with idle_dispatcher() as (service,app):
        source,*_=point_session(frames.CAPTURES);out=frames.CAPTURES/'prepared-scan'
        auto_cleanup.prepare(source,out,alignment.version(source))
        # Simulate Undo restoring an older geometric rule while the durable
        # upgrade marker records that the user has already seen the correction.
        policy=json.loads((out/auto_cleanup.POLICY).read_text());policy.pop('base_method')
        (out/auto_cleanup.POLICY).write_text(json.dumps(policy))
        assert auto_cleanup.needs_upgrade(out) and edit_session.metadata(out)['base_cleanup_version']==2
        with patch.object(service,'saved_job',side_effect=AssertionError('Do not reapply an undone correction')):
            opened=dispatch(service,'open',name=source.name)
            assert not opened['preparing'] and service.model.file.ply.parent==out


def review_fixture(root):
    from tribuutscan.cloud import pack
    source,*_=point_session(root);out=root/'review-scan'
    vertices=np.array([[0.,-10,270],[1.,-10,270],[0.,-10,271],[10.,-10,270],[11.,-10,270],[10.,-10,271]])
    pointcloud.write_mesh_ply(source/'mesh.ply',vertices*[.001,-.001,-.001],np.full(vertices.shape,150,np.uint8),np.arange(6).reshape(2,3))
    edit_session.clone(source,out,alignment.version(source));auto_cleanup.apply(out)
    policy=auto_cleanup.load(out);rec=view3d.read_ply(out/'cloud.ply');points=auto_cleanup.xyz(rec)
    selected=((points[:,0]>=-.01)&(points[:,0]<=1.01)&(points[:,2]>=269.99)&(points[:,2]<=271.01))|((points[:,0]>=-80.01)&(points[:,0]<=-77.99)&(abs(points[:,2]-270)<.01))
    keys=pack(np.floor(points[ selected ]/policy['base_cell_mm']+1e-5).astype(np.int64))
    np.savez_compressed(out/auto_cleanup.CELLS,keys=policy['keys'],base_keys=policy['base_keys'],review_keys=np.unique(keys))
    policy['uncertain_base_points']=int(selected.sum());report={k:v for k,v in policy.items() if not isinstance(v,np.ndarray)}
    (out/auto_cleanup.POLICY).write_text(json.dumps(report));session=json.loads((out/'session.json').read_text());session['preparation']=report;(out/'session.json').write_text(json.dumps(session))
    (out/'mesh.stl').write_bytes(b'valid export after preparation')
    return source,out


def test_review_keep_resolves_only_the_selected_area_without_changing_geometry_or_exports():
    with tempfile.TemporaryDirectory() as tmp:
        source,out=review_fixture(Path(tmp));original=hashes(source)
        areas,rec,labels=auto_cleanup.review_areas(out);assert len(areas)==2
        area=areas[0];before={name:(out/name).read_bytes() for name in ['cloud.ply','mesh.ply','mesh.stl']}
        edit_session.edit(out,'base-review-keep',{'region':area['id']})
        assert all((out/name).read_bytes()==payload for name,payload in before.items())
        pending,_,_=auto_cleanup.review_areas(out);assert len(pending)==1 and pending[0]['id']!=area['id']
        assert auto_cleanup.load(out)['review_keep_points']==area['points']
        edit_session.edit(out,'undo');assert len(auto_cleanup.review_areas(out)[0])==2
        edit_session.edit(out,'redo');assert len(auto_cleanup.review_areas(out)[0])==1
        assert hashes(source)==original
        snapshot=hashes(out)
        try:edit_session.edit(out,'base-review-keep',{'region':area['id']})
        except ValueError:pass
        else:raise AssertionError('Already resolved region was accepted')
        assert hashes(out)==snapshot


def test_review_remove_filters_cloud_and_mesh_and_persists_through_rebuild_and_base_restore():
    with tempfile.TemporaryDirectory() as tmp:
        source,out=review_fixture(Path(tmp));original=hashes(source)
        areas,rec,labels=auto_cleanup.review_areas(out);area=max(areas,key=lambda a:a['points'])
        before=(out/'cloud.ply').read_bytes();count=len(rec)
        edit_session.edit(out,'base-review-remove',{'region':area['id']})
        assert len(view3d.read_ply(out/'cloud.ply'))==count-area['points']
        assert not (out/'mesh.stl').exists()
        mesh,faces=view3d.read_ply(out/'mesh.ply',faces=True);assert len(faces)==1
        assert auto_cleanup.keep(auto_cleanup.xyz(rec)[labels==area['_label']],auto_cleanup.load(out)).sum()==0
        edit_session.edit(out,'base-on')
        assert auto_cleanup.keep(auto_cleanup.xyz(view3d.read_ply(out/'cloud.ply')),auto_cleanup.load(out)).all()
        assert auto_cleanup.keep(auto_cleanup.xyz(rec)[labels==area['_label']],auto_cleanup.load(out)).sum()==0
        edit_session.edit(out,'undo');edit_session.edit(out,'undo')
        assert (out/'cloud.ply').read_bytes()==before and (out/'mesh.stl').exists()
        edit_session.edit(out,'redo');assert len(view3d.read_ply(out/'cloud.ply'))==count-area['points']
        assert hashes(source)==original


def test_keep_all_review_areas_is_explicit_and_does_not_allow_remove_all():
    with tempfile.TemporaryDirectory() as tmp:
        source,out=review_fixture(Path(tmp));geometry=(out/'cloud.ply').read_bytes();mesh=(out/'mesh.ply').read_bytes()
        edit_session.edit(out,'base-review-keep',{'region':'all'})
        assert auto_cleanup.review_areas(out)[0]==[] and auto_cleanup.load(out)['uncertain_base_points']==0
        assert (out/'cloud.ply').read_bytes()==geometry and (out/'mesh.ply').read_bytes()==mesh
        edit_session.edit(out,'undo');assert len(auto_cleanup.review_areas(out)[0])==2
        try:auto_cleanup.review_rule({'region':'all'},allow_all=False)
        except ValueError:pass
        else:raise AssertionError('Remove all was accepted')


def test_review_api_serves_selected_area_and_saves_fresh_choices_with_busy_guards():
    from test_webapp import running_service,client
    from tribuutscan import frames,webapp
    from urllib.parse import urlencode
    from types import SimpleNamespace
    import time,struct
    with running_service() as (service,base):
        source,out=review_fixture(frames.CAPTURES);original=hashes(source)
        service.demo=False;service.retry_at=float('inf');service.model.file=view3d.FileSource(out)
        request=client(base);guest=client(base,paired=False)
        info=json.loads(request('/model/info.json')[1]);query=urlencode(dict(name=info['name'],version=info['version']))
        assert guest('/model/base-review.json?'+query)[0]==401
        status,body,_=request('/model/base-review.json?'+query);assert status==200
        review=json.loads(body);assert len(review['areas'])==2 and review['points']==7
        area=review['areas'][0];route='/model/base-review.bin?'+query+'&region='+area['id']
        status,body,_=request(route);assert status==200 and struct.unpack('<I',body[:4])[0]==area['points']
        assert request(route.replace(area['id'],'f'*24))[0]==409
        def command(operation,rule,version=info['version']):
            state=service.state();return request('/api/command',dict(action='edit-operation',operation=operation,rule=rule,name=out.name,model_version=version,instance=state['instance'],revision=state['revision']))
        assert command('base-review-remove',{'region':'all'})[0]==400
        assert command('base-review-keep',{'region':area['id']},version='stale')[0]==409
        with patch.object(service,'processing',SimpleNamespace(poll=lambda:None)):
            assert command('base-review-keep',{'region':area['id']})[0]==409
        before=(out/'cloud.ply').read_bytes()
        assert command('base-review-keep',{'region':area['id']})[0]==200
        for _ in range(100):
            state=service.state()
            if not state['processing']:break
            time.sleep(.1)
        assert not state['job_failed'],state.get('job_result')
        assert (out/'cloud.ply').read_bytes()==before and hashes(source)==original
        assert request('/model/base-review.json?'+query)[0]==409
        current=json.loads(request('/model/info.json')[1]);query=urlencode(dict(name=out.name,version=current['version']))
        review=json.loads(request('/model/base-review.json?'+query)[1]);assert len(review['areas'])==1
        assert current['session']['preparation']['uncertain_base_points']==review['points']


def test_kept_low_model_material_survives_legacy_refilter_and_native_capture_floor():
    points,rec,nbase,nlow=thin_part_on_base(same_colour=True)
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);source=root/'source-scan';source.mkdir()
        pointcloud.write_ply(source/'cloud.ply',points*[.001,-.001,-.001],np.column_stack([rec[k] for k in ('red','green','blue')]),normals=np.tile([0,1.,0],(len(rec),1)))
        (source/'session.json').write_text(json.dumps(dict(mode='still',preset='small',point_distance_mm=.25,remove_base=False,crop_axes=np.eye(3).tolist())))
        scene=dict(mode='still',plane=[[0,-1,0],0],axis=[0,0,0],radius=80,top=15,ball=None)
        (source/'scene.json').write_text(json.dumps(scene));out=root/'review-scan'
        auto_cleanup.prepare(source,out,alignment.version(source))
        initial=len(view3d.read_ply(out/'cloud.ply'));assert auto_cleanup.review_areas(out)[0]
        edit_session.edit(out,'base-review-keep',{'region':'all'})
        edit_session.edit(out,'base-off');assert len(view3d.read_ply(out/'cloud.ply'))==initial
        scanner=cloud.Scanner(mode='still',log=lambda *_:None)
        try:
            scanner.scene.load(scene);scanner.automatic=auto_cleanup.load(out);scanner.remove_base=True
            assert scanner.output_mask(points)[nbase:nbase+nlow].all(), 'Accepted low flanges must not be shaved by the original 3 mm capture floor'
            assert not scanner.output_mask(np.array([[50.,0,0]])).any(), 'Protecting the model must not bring the outer base back'
        finally:scanner.discard()


def test_reopening_meshed_editing_copy_does_not_prepare_or_drop_exports():
    from test_webapp import idle_dispatcher,dispatch
    from tribuutscan import frames
    with idle_dispatcher() as (service,app):
        source,*_=point_session(frames.CAPTURES,base=False)
        out=frames.CAPTURES/'meshed-edit-scan';version=alignment.version(source)
        edit_session.clone(source,out,version)
        assert edit_session.metadata(out)['source_version']==version
        for name in ['mesh.ply','mesh.stl','solid.ply','mesh.json']:(out/name).write_bytes(b'finished saved export')
        before=hashes(out)
        with patch.object(service,'saved_job',side_effect=AssertionError('Opening must not run preparation or meshing')):
            assert not dispatch(service,'open',name=out.name)['preparing']
            assert service.model.file.ply.parent==out
            assert not dispatch(service,'open',name=source.name)['preparing']
            assert service.model.file.ply.parent==out
            assert hashes(out)==before
        assert auto_cleanup.working_copy(source,[out.name]) is None
        (source/'session.json').write_text((source/'session.json').read_text()+'\n')
        assert auto_cleanup.working_copy(source) is None


def test_legacy_meshed_copy_is_reused_only_with_matching_preserved_origin():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);source,*_=point_session(root,base=False);out=root/'old-edit-scan'
        edit_session.clone(source,out,alignment.version(source))
        note=edit_session.metadata(out);note.pop('source_version');revision='a'*32
        edit_session.copy_files(out,out/edit_session.HISTORY/revision)
        note.update(revisions=[revision],cursor=0);edit_session.write_meta(out,note)
        (out/'mesh.ply').write_bytes(b'existing generated surface')
        (out/'cloud.ply').write_bytes(b'changed geometry after a user edit')
        assert auto_cleanup.working_copy(source)==out
        (out/edit_session.HISTORY/revision/'session.json').write_text('{}')
        assert auto_cleanup.working_copy(source) is None
