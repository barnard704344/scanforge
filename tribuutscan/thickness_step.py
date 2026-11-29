"""Optional FreeCAD subprocess: millimetre STL -> validated faceted STEP solid.

Invoked using the host system Python and FreeCAD's installed module directory.
No GUI, project document, arbitrary Python payload or application control is used.
"""
import json
from pathlib import Path
import sys


def convert(source, output):
    import FreeCAD
    import Mesh
    import Part
    mesh = Mesh.Mesh(str(source))
    if mesh.CountFacets > 30000:
        raise ValueError('CAD STEP is limited to 30,000 shell triangles; choose a lower CAD detail')
    shape = Part.Shape()
    shape.makeShapeFromMesh(mesh.Topology, .0001)
    body = Part.Solid(shape)
    if body.Volume < 0:
        body.reverse()
    if not body.isValid() or not body.isClosed() or len(body.Solids) != 1 or body.Volume <= 1e-9:
        raise ValueError('FreeCAD could not form a valid closed cutting solid')
    body.exportStep(str(output))
    # Validate what a receiving CAD program will import, rather than just the source shape.
    imported = Part.Shape()
    imported.read(str(output))
    if (not imported.isValid() or len(imported.Solids) != 1 or not imported.isClosed()
            or abs(imported.Volume-body.Volume) > max(.001,body.Volume*1e-6)):
        raise ValueError('STEP round-trip validation failed')
    return dict(backend='FreeCAD', version='.'.join(FreeCAD.Version()[:3]),
                faces=len(imported.Faces), volume_mm3=imported.Volume, valid=True, faceted=True)


def main():
    spec=json.load(sys.stdin)
    sys.path.insert(0,spec['library'])
    try:
        result=convert(Path(spec['source']),Path(spec['output']))
        print('STEP_RESULT '+json.dumps(result),flush=True)
    except Exception as error:
        print(str(error),flush=True)
        raise SystemExit(1)


if __name__ == '__main__':
    main()
