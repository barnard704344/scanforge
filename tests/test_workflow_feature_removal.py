"""Saved workspaces tolerate old artefacts while retired operations stay unavailable."""
import json
from unittest.mock import patch
from tribuutscan import frames,view3d
from test_alignment import make_session,hashes
from test_webapp import running_service,client


def test_legacy_sessions_open_without_loading_or_exposing_retired_cad_fits():
    with running_service() as (service,base):
        source=make_session(frames.CAPTURES,'legacy-scan')
        session=json.loads((source/'session.json').read_text());session['surface_fit']={'surface_type':'BSplineSurface','body_available':True}
        (source/'session.json').write_text(json.dumps(session));(source/'fitted.step').write_bytes(b'user saved output')
        before=hashes(source);service.model.file=view3d.FileSource(source);request=client(base)
        info=json.loads(request('/model/info.json')[1])
        assert info['points']>0 and 'surface_fit' not in info and 'surface_fit' not in info['session']
        assert 'fitted' not in info and 'fitted-body' not in info
        for route in ['/model/fitted.step','/model/fitted.bin','/model/fitted-body.stl','/model/surface-fit-tools.js','/api/surface-fit/result?job=old']:
            assert request(route)[0]==404,route
        assert hashes(source)==before


def test_retired_commands_are_rejected_without_starting_a_worker():
    with running_service() as (service,base):
        source=make_session(frames.CAPTURES,'source-scan');service.model.file=view3d.FileSource(source)
        service.demo=False;service.retry_at=float('inf');request=client(base)
        with patch.object(service,'saved_job',side_effect=AssertionError('Retired feature must not start a worker')):
            for operation in ('preview-surface-fit','fit-surface'):
                state=service.state();info=json.loads(request('/model/info.json')[1])
                status,body,_=request('/api/command',dict(action='edit-operation',operation=operation,name=source.name,
                    model_version=info['version'],instance=state['instance'],revision=state['revision']))
                assert status==400 and 'Unknown cleanup operation' in json.loads(body)['error']
        assert not service.processing
