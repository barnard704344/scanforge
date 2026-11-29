"""Headless FreeCAD construction of fitted analytic/B-spline STEP geometry."""
import json
from pathlib import Path
import sys


def build(model, output, mm=0, direction='backward'):
    import FreeCAD as App
    import Part
    output=Path(output);output.mkdir(parents=True,exist_ok=True)
    poles=[[App.Vector(*p) for p in row] for row in model['poles_mm']]
    surface=Part.BSplineSurface()
    surface.buildFromPolesMultsKnots(poles,model['multiplicities'],model['multiplicities'],
                                   model['knots'],model['knots'],False,False,model['degree'],model['degree'])
    hull=model['outline_uv']
    if model['kind']=='plane':
        corners=[surface.value(*p) for p in hull]
        face=Part.Face(Part.makePolygon(corners+[corners[0]]))
    else:
        edges=[Part.Geom2d.Line2dSegment(App.Base.Vector2d(*a),App.Base.Vector2d(*b)).toShape(surface)
               for a,b in zip(hull,hull[1:]+hull[:1])]
        face=Part.Face(surface,Part.Wire(edges))
    if not face.isValid() or len(face.Faces)!=1 or face.Area<=1e-6:
        raise ValueError('The fitted patch did not form a valid CAD face; use a smaller selection')
    normal=face.normalAt(.5,.5)
    target=App.Vector(*model['normal'])
    if normal.dot(target)<0:face.reverse()
    face.exportStep(str(output/'fitted.step'))
    imported=Part.Shape();imported.read(str(output/'fitted.step'))
    if not imported.isValid() or len(imported.Faces)!=1 or abs(imported.Area-face.Area)>max(.001,face.Area*1e-6):
        raise ValueError('Fitted surface STEP round-trip failed')
    report=dict(backend='FreeCAD',version='.'.join(App.Version()[:3]),surface_valid=True,
                surface_type=type(imported.Faces[0].Surface).__name__,area_mm2=face.Area,body_available=False)
    def tessellate(shape,name):
        vertices,triangles=shape.tessellate(.02)
        (output/name).write_text(json.dumps(dict(vertices_mm=[[v.x,v.y,v.z] for v in vertices],triangles=triangles)))
    tessellate(face,'surface-tessellation.json')
    if mm:
        if direction=='symmetric':
            raise ValueError('Choose an inward or outward offset for this fitted patch')
        offset=mm if direction=='forward' else -mm
        solid=face.makeOffsetShape(offset,.001,fill=True)
        if solid.Volume<0:solid.reverse()
        if not solid.isValid() or len(solid.Solids)!=1 or not solid.isClosed() or solid.Volume<=1e-9:
            raise ValueError('The fitted surface could not be thickened safely; reverse direction or reduce thickness')
        solid.exportStep(str(output/'fitted-body.step'))
        check=Part.Shape();check.read(str(output/'fitted-body.step'))
        if (not check.isValid() or len(check.Solids)!=1 or not check.isClosed()
                or abs(check.Volume-solid.Volume)>max(.001,solid.Volume*1e-6)):
            raise ValueError('Fitted cutting-body STEP round-trip failed')
        tessellate(solid,'body-tessellation.json')
        report.update(body_available=True,body_valid=True,volume_mm3=solid.Volume,body_faces=len(solid.Faces))
    return report


def main():
    spec=json.load(sys.stdin);sys.path.insert(0,spec['library'])
    try:
        # FreeCAD must initialise before Part is imported.
        import FreeCAD
        report=build(spec['model'],spec['output'],spec.get('mm',0),spec.get('direction','backward'))
        print('FIT_CAD_RESULT '+json.dumps(report),flush=True)
    except Exception as error:
        print(str(error),flush=True);raise SystemExit(1)


if __name__=='__main__':main()
