<!-- DRAFT - engineering analysis, not validated for safety-critical use. -->
# FEA verification (Phase 2)

Verification asks whether the equations are solved correctly. It says nothing about whether the
equations describe a printed part; that comparison is physical and is PENDING (Phase 4).
No measurement appears in this document.

## Model

Small-strain, isotropic linear elasticity. Equilibrium: div(sigma) + b = 0, with b = 0 (self-weight is
neglected). Constitutive law: sigma = C : eps, where eps is the symmetric displacement gradient, so
sigma = lambda tr(eps) I + 2 mu eps, lambda = E nu / ((1 + nu)(1 - 2 nu)), mu = E / (2 (1 + nu)).
Weak form: find u, zero on the clamp, such that for all admissible v

    integral_V eps(v) : C : eps(u) dV = integral_S v . t dS

with t the traction on the load surface. Von Mises stress: sqrt(3/2 s : s), s the deviatoric stress.
Safety factor: yield strength divided by the reported maximum von Mises stress.
Material values and their sources are in `spec/bracket_arm.yaml`; the Poisson ratio is an assumption.

## Discretisation

- Ten-node isoparametric tetrahedra from Gmsh, four-point quadrature (`garage/tet10.py`).
- Sparse direct solve with pypardiso, SciPy SuperLU as fallback (`garage/fea.py`).
- Stress is evaluated in each element at its nodes and averaged over the elements sharing a node.
- The bracket is meshed on one side of its symmetry plane, with normal displacement fixed there.
- Boundary conditions come from the spec: both clamp faces fully fixed, the weight applied as a
  uniform traction on the washer ring.
- Production mesh: 4 mm bulk, refined at the root fillets, holes, rib run-outs and washer.

## Acceptance cases

Run by `experiments/phase2_verification.py` into `results/phase2/verification.json`, and again by
`tests/test_phase2_fea.py`. Relative errors, or absolute where the expected value is zero.

| Case | Compared with | Error | Tolerance |
|---|---|---|---|
| Patch test, displacement | exact linear field | 1.1e-15 | 1e-9 |
| Patch test, stress | exact uniform stress | 1.1e-14 | 1e-9 |
| Rigid motions on a curved mesh | zero force | 3.8e-16 | 1e-10 |
| Cantilever tip deflection | Euler-Bernoulli P L^3 / (3 E I) | 0.94 % | 1 % |
| Cantilever deflection, zero Poisson ratio | Timoshenko | 2.4e-6 | 1e-3 |
| Cantilever bending stress, mean ratio | M c / I, middle half of the span | 1.8e-5 | 1 % |
| Cantilever bending stress, worst node | M c / I, middle half of the span | 1.5 % | 3 % |
| Cantilever reaction | applied load | 1.3e-10 | 1e-8 |
| Thick cylinder bore area | exact | 1.0e-8 | 1e-4 |
| Thick cylinder bore displacement | Lame | 3.8e-6 | 1e-3 |
| Thick cylinder maximum von Mises | Lame | 0.08 % | 2 % |
| Thick cylinder stress, L2 norm | Lame | 0.17 % | 1 % |
| Thick cylinder stress convergence rate | 2 | 1.79 | at least 1.7 |
| Displacement on the same mesh | scikit-fem | 1.2e-12 | 1e-8 |
| Half model displacement | full model | 0.02 % | 0.5 % |
| Half model maximum stress | full model | 0.41 % | 3 % |
| Bracket mesh volume | CAD volume | 3.7e-6 | 1e-4 |
| Bracket reaction | applied load | 4.8e-11 | 1e-6 |

![Convergence](../results/phase2/convergence.png)

## Reading the cantilever result

The 0.94 % cantilever gap is close to its 1 % tolerance and does not vanish under refinement: at
h = 1.25 mm it is still 0.79 %. It is a difference between theories, not a discretisation error. The
fully fixed end prevents the Poisson contraction that beam theory allows. With the Poisson ratio set
to zero the same solver agrees with Timoshenko beam theory to 2.4e-6. The tolerance should therefore
be read as "within 1 % of Euler-Bernoulli for a slender beam (length over height 20)".

## Reading the convergence rate

The fitted rate, 1.79, uses the three finest of six meshes. Over all six it is 1.42, because the coarse
meshes have only one or two elements across the ring. The theoretical stress rate for this element is
2. The criterion (1.7) was not changed, but the choice to fit the finest three was made after a
first fit over coarser meshes failed at 1.22. That failure was partly a real bug, listed below.

## Stress singularities

In linear elasticity the stress at a sharp re-entrant corner is unbounded, so its nodal value grows
with refinement and means nothing on its own. The part handles this in three ways.

1. The root and the rib flanks carry fillets (0.8 to 2 mm), so their stress is bounded and converges.
2. The rib run-out, where the rib's sloping end meets the plate, stays sharp. Nodal values within
   1.5 mm of that line are replaced by the von Mises value of the stress averaged over 1 mm balls.
   The ball radius, about two road widths of a 0.4 mm nozzle, is an ASSUMPTION, not a measured length.
3. Nodes within 2 mm of the clamp edge are left out of the maximum, because a fully fixed edge is
   singular as well. Their raw maximum is still reported. No sub-model is used.

In all 20 random designs below the reported maximum came from the regular region, so neither the
ball radius nor the averaging affected any safety factor.

## Mesh sensitivity of the reported maximum

Reference design (`results/phase2/mesh_sensitivity_reference.csv`): 30.1 MPa on the production mesh,
30.7 MPa on the finest. At the run-out the raw maximum rises unevenly from 10.7 to 16.4 MPa (17.0 MPa
on the second finest mesh) while the ball average stays between 6.4 and 6.6 MPa.

![Mesh sensitivity](../results/phase2/mesh_sensitivity.png)

Twenty random designs, production against a finer mesh (`mesh_sensitivity.json`, seed 20261129):

| Quantity | Mean difference | Worst |
|---|---|---|
| Reported maximum von Mises | -2.1 % | -4.1 % |
| Run-out ball average | +0.7 % | +2.4 % |
| Load point displacement | -0.08 % | -0.25 % |

**The production mesh underestimates the maximum stress in every one of the 20 designs**, which is
not conservative. The finer mesh is itself slightly low (30.6 against 30.7 MPa on the reference).
The 1.1 margin on the required safety factor covers the worst case seen, but part of that margin is
then spent on mesh error. Final candidates must be re-run on the finer mesh in Phase 3.

Maximum interlayer tension (stress across the printed layers) is not converged on the reference
design: 0.79 to 1.04 MPa over the five meshes. Treat it as an indication only.

## Errors that verification caught

- A traction normal on a concave bore pointed the wrong way: facets were oriented by the nearest
  element centroid. They now use their own element's opposite node. Found by the thick cylinder.
- The thick cylinder's bore selection included end-face facets on fine meshes. Found by the bore area.
- Straightening inverted elements turned the rib flank fillets into chords. That added up to 0.6 %
  volume and changed displacement by up to 2.6 % between meshes. Found by the mesh sensitivity study,
  after every closed-form case had passed. Elements are now sized by curvature, and any mesh whose
  volume differs from the CAD by more than 0.1 % is rejected. The 0.6 % and 2.6 % were one-off
  diagnostics before the fix and have no result file; the regression test reproduces the volume error.
- Code review: the reaction checks summed K u - f over all nodes, which equals -f for any u, so they
  could not fail. They now use constrained nodes only, and mainly test the solve. A wrong clamp, washer
  or symmetry plane is caught by an area check (1 %) on every analysis instead.

## The gate

`garage.gate.evaluate` is the only entry point experiments may use for design results. It refuses to
run unless `verification.json` records that every case passed for this exact source (hash of
`fea.py`, `mesher.py`, `tet10.py`, `verify.py`, `generator.py`, `spec.py`, `gate.py` and the part
specification) and these library versions. It does not check that a prebuilt `part` passed in matches
the parameters. The gate is a convention:
code that calls `garage.fea.analyse` directly bypasses it.

## Cost

`results/phase2/timing.json`, 15 random designs, CAD included, on this laptop's CPU: median 3.6 s,
maximum 5.0 s per evaluation. Times vary from run to run.

## Limits

- Nothing here validates the model against a printed part.
- Reported displacements are linear. The reference moves 6.7 % of the arm length at the design load
  and random designs up to 25 %. Every random design above 10 % also exceeds yield, so it only means "fails".
- Isotropic, fully solid, no creep, no layer bonding, no residual stress, no contact at the clamp.
- Thin-walled or very different part families would need their own sensitivity study.
