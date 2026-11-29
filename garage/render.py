# DRAFT - engineering analysis, not validated for safety-critical use.
"""Off-screen shaded render of a part mesh (VTK, installed with CadQuery)."""
import numpy as np
import vtk
from vtk.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray

from . import HEADER


def render(mesh, path, title=""):
    """Write a two-view PNG: rib side (left) and flat load/gauge side (right)."""
    pts = vtk.vtkPoints()
    pts.SetData(numpy_to_vtk(np.asarray(mesh.vertices), deep=True))
    cells = np.hstack([np.full((len(mesh.faces), 1), 3), mesh.faces]).astype(np.int64).ravel()
    tris = vtk.vtkCellArray()
    tris.ImportLegacyFormat(numpy_to_vtkIdTypeArray(cells, deep=True))
    poly = vtk.vtkPolyData()
    poly.SetPoints(pts)
    poly.SetPolys(tris)
    normals = vtk.vtkPolyDataNormals()
    normals.SetInputData(poly)
    normals.SetFeatureAngle(25)
    mapper = vtk.vtkPolyDataMapper()
    mapper.SetInputConnection(normals.GetOutputPort())

    win = vtk.vtkRenderWindow()
    win.SetOffScreenRendering(1)
    win.SetMultiSamples(8)
    win.SetSize(1600, 620)
    for i, (direction, up) in enumerate([((0.45, -1.0, 0.9), (0, 0, 1)), ((0.45, -1.0, -0.9), (0, 0, -1))]):
        actor = vtk.vtkActor()
        actor.SetMapper(mapper)
        actor.GetProperty().SetColor(0.42, 0.55, 0.66)
        ren = vtk.vtkRenderer()
        ren.SetBackground(1, 1, 1)
        ren.SetViewport(i / 2, 0, (i + 1) / 2, 1)
        ren.AddActor(actor)
        for text, y in ((title if i == 0 else "flat side (up in test)", 0.92), (HEADER if i == 0 else "", 0.03)):
            t = vtk.vtkTextActor()
            t.SetInput(text)
            t.GetTextProperty().SetColor(0.1, 0.1, 0.1)
            t.GetTextProperty().SetFontSize(18)
            t.GetPositionCoordinate().SetCoordinateSystemToNormalizedViewport()
            t.SetPosition(0.03, y)
            ren.AddViewProp(t)
        cam = ren.GetActiveCamera()
        cam.SetFocalPoint(0, 0, 0)
        cam.SetPosition(*direction)
        cam.SetViewUp(*up)
        ren.ResetCamera()
        cam.Zoom(1.2)
        ren.ResetCameraClippingRange()
        win.AddRenderer(ren)
    win.Render()
    grab = vtk.vtkWindowToImageFilter()
    grab.SetInput(win)
    png = vtk.vtkPNGWriter()
    png.SetFileName(str(path))
    png.SetInputConnection(grab.GetOutputPort())
    png.Write()
