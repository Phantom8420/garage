# DRAFT - engineering analysis, not validated for safety-critical use.
"""The 10-node (quadratic) isoparametric tetrahedron: nodes, quadrature, gradients, validity."""
import numpy as np

# Gmsh 10-node tetrahedron: corners then mid-edges in this order.
EDGES = ((0, 1), (1, 2), (0, 2), (0, 3), (2, 3), (1, 3))
_A, _B = (5 - np.sqrt(5)) / 20, (5 + 3 * np.sqrt(5)) / 20
GAUSS4 = np.full((4, 3), _A)
GAUSS4[1:] += (_B - _A) * np.eye(3)
NODES10 = np.vstack([np.zeros(3), np.eye(3)])
NODES10 = np.vstack([NODES10] + [(NODES10[i] + NODES10[j]) / 2 for i, j in EDGES])


class MeshError(Exception):
    """An element is inverted or degenerate."""


def dshape(xi):
    """Reference gradients (nq, 10, 3) of the quadratic shape functions."""
    L = np.column_stack([1 - xi.sum(axis=1), xi])
    dL = np.vstack([-np.ones(3), np.eye(3)])
    corner = (4 * L - 1)[:, :, None] * dL
    edge = np.stack([4 * (L[:, [i]] * dL[j] + L[:, [j]] * dL[i]) for i, j in EDGES], axis=1)
    return np.concatenate([corner, edge], axis=1)


def gradients(points, tets, xi):
    """Physical shape gradients (ne, nq, 10, 3) and Jacobian determinants (ne, nq)."""
    J = np.einsum("qai,eaj->eqij", dshape(xi), points[tets])
    det = np.linalg.det(J)
    if det.min() <= 0:
        raise MeshError(f"{int((det.min(axis=1) <= 0).sum())} inverted elements")
    return np.einsum("eqij,qaj->eqai", np.linalg.inv(J), dshape(xi)), det


def jacobians(points, tets):
    """Jacobian determinants (ne, 14) at the quadrature points and at the nodes."""
    J = np.einsum("qai,eaj->eqij", dshape(np.vstack([GAUSS4, NODES10])), points[tets])
    return np.linalg.det(J)


def straighten_invalid(points, tets):
    """Move mid-edge nodes of inverted curved elements to the edge midpoints; return how many were moved."""
    points, moved = points.copy(), set()
    for _ in range(10):
        # Near-zero Jacobians make gradients meaningless, so 5 % of the element mean is the floor.
        det = jacobians(points, tets)
        bad = tets[det.min(axis=1) < 0.05 * np.abs(det.mean(axis=1))]
        if not len(bad):
            return points, len(moved)
        for k, (i, j) in enumerate(EDGES):
            points[bad[:, 4 + k]] = (points[bad[:, i]] + points[bad[:, j]]) / 2
        moved.update(bad[:, 4:].ravel().tolist())
    raise MeshError(f"{len(bad)} elements stay invalid after straightening")
