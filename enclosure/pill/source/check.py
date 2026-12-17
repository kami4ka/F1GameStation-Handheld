# Interference and travel checks for the Pill enclosure against the real PCBA.
#   python enclosure/pill/source/check.py hardware/3d/F1GameStation_PCBA.step   (needs cadquery)
#   or a KiCad GLB export as with enclosure/pebble/source/check.py
# Every component mesh becomes its convex hull (conservative: hulls only ever over-report). The LCD
# module and the 606090 cell are not on the PCB, so they are added as blocks (block-out dimensions).
import sys, math, itertools
import numpy as np
import trimesh
import manifold3d as mf
sys.path.insert(0, __import__('os').path.dirname(__file__))
import pill as pb

GLB = sys.argv[1] if len(sys.argv) > 1 else 'pcba.glb'

def step_parts(path):
    """one point cloud per STEP solid, PCB front at z 0 (the PCBA STEP has the board at z 0..1.51)"""
    import cadquery as cq
    out = []
    for s in cq.importers.importStep(path).solids().vals():
        vs, _ = s.tessellate(0.05, 0.3)
        pts = np.array([(v.x, v.y, v.z - 1.51) for v in vs])
        if len(pts) >= 4 and np.ptp(pts, 0).min() > 0.01:
            out.append(('solid', pts))
    return out

TOL = 0.5          # mm3: smaller overlaps are mesh noise / designed contact

def hull_of(verts):
    m = mf.Manifold.hull_points(verts.astype(np.float32))
    return m

def pcba_parts():
    """component solids from the GLB: the export has one node per face, named '=>[label]_hash'. Faces of
    one STEP label are clustered by touching bounding boxes (a label is shared by every instance of the
    same model), and each cluster becomes one convex hull. Returns [(label, Nx3 points)], PCB front z 0."""
    sc = trimesh.load(GLB)
    faces = {}
    for node in sc.graph.nodes_geometry:
        T, gname = sc.graph[node]
        v = trimesh.transform_points(sc.geometry[gname].vertices, T) * 1000.0
        dev = np.c_[v[:, 0] - 150.0, 100.0 - v[:, 2], v[:, 1]]
        faces.setdefault(node.split(']')[0], []).append(dev)
    # PCB front: top of the faces spanning most of the board width
    top = max(d[:, 2].max() for fs in faces.values() for d in fs if np.ptp(d[:, 0]) > 150)
    out = []
    for lab, fs in faces.items():
        lo = np.array([f.min(0) for f in fs]) - 0.2; hi = np.array([f.max(0) for f in fs]) + 0.2
        n = len(fs); parent = list(range(n))
        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]; i = parent[i]
            return i
        for i in range(n):
            ov = np.all((lo[i] <= hi[i + 1:]) & (lo[i + 1:] <= hi[i]), axis=1)
            for j in np.nonzero(ov)[0] + i + 1:
                a, b = find(i), find(j)
                if a != b:
                    parent[a] = b
        groups = {}
        for i in range(n):
            groups.setdefault(find(i), []).append(fs[i])
        for g in groups.values():
            pts = np.vstack(g) - np.array([0, 0, top])
            if len(pts) >= 4 and np.ptp(pts, 0).min() > 0.01:
                out.append((lab, pts))
    return out

def main():
    parts = pb.build()
    raw = step_parts(GLB) if GLB.lower().endswith(('.step', '.stp')) else pcba_parts()
    # the board body: largest footprint; replace its hull by the real outline (keeps the corners right)
    # the board body and the cell's 3D model are replaced by exact blocks below
    def is_board(d):
        return np.ptp(d[:, 0]) > 150
    def is_cell(d):
        return np.ptp(d[:, 0]) > 70 and d[:, 2].max() < -1.0
    bz = (-1.51, 0.0)
    comps = [hull_of(d) for n, d in raw if not is_board(d) and not is_cell(d)]
    print('component hulls', len(comps))
    comps = [c for c in comps if c.volume() > 1e-4]
    pcb = pb.prism(pb.PCB, bz[0], bz[1])
    lcd = pb.prism(pb.rrect(0, 0.5, 106, 67, 0.5), 1.0, 4.0)
    bat = pb.prism(pb.rrect(0, 2.5, 90, 60, 2), -10.1, -4.1)
    board = mf.Manifold.batch_boolean(comps + [pcb], mf.OpType.Add)
    env = {'PCBA': board, 'LCD': lcd, 'battery 606090': bat}
    res = []

    def clash(a_name, a, b_name, b):
        v = (a ^ b).volume()
        if v > TOL:
            res.append((a_name, b_name, round(v, 2)))
        return v

    print('\n-- static: printed parts vs PCBA / LCD / battery')
    for n, m in parts.items():
        for e, em in env.items():
            v = clash(n, m, e, em)
            gap = m.min_gap(em, 3.0) if n not in ('Front_surround', 'Front_inlay', 'Back_inlay') else float('nan')
            print(f'  {n:14s} vs {e:15s} overlap {v:7.2f} mm3   min gap {gap:5.2f} mm')
    print('\n-- static: printed parts vs each other')
    for (a, am), (b, bm) in itertools.combinations(parts.items(), 2):
        if {a, b} <= {'Front_shell', 'Front_inlay', 'Front_surround', 'Front_band', 'Back_shell', 'Back_band', 'Back_inlay'}:
            continue                      # colour bodies of one shell share faces
        v = (am ^ bm).volume()
        if v > 1e-3:
            print(f'  {a} x {b}: {v:.2f} mm3'); res.append((a, b, round(v, 2)))

    print('\n-- triggers: full stroke and 1.5x overtravel, swept in 8 steps')
    for sx, n in ((-1, 'L_trigger'), (1, 'R_trigger')):
        # the leaf spring and its bump are meant to bear on the pad (and flex): sweep the rigid trigger
        t = parts[n] - pb.prism(pb.bx(pb.SPRING, sx).union(pb.bx(pb.BUMP, sx)), -10, 10)
        px, py = sx * pb.PIV_X, pb.PIV_Y
        for k in range(1, 9):
            th = -sx * math.degrees(pb.TRIG_TH) * 1.5 * k / 8
            tm = t.translate((-px, -py, 0)).rotate((0, 0, th)).translate((px, py, 0))
            row = []
            for e, em in list(env.items()) + [('Front_shell', parts['Front_shell'] + parts['Front_band']), ('Back_shell', parts['Back_shell'] + parts['Back_band'])]:
                v = (tm ^ em).volume()
                if v > 1e-3:
                    row.append(f'{e} {v:.2f}')
            print(f'  {n} {k * 1.5 / 8:4.2f} x stroke: ' + (', '.join(row) or 'clear'))

    print('\n-- buttons pressed 0.35 mm (switch travel 0.25 + margin) vs shells')
    for n in [k for k in parts if k.startswith('Cap_')]:
        m = parts[n].translate((0, 0, -0.35))
        v = sum((m ^ parts[k]).volume() for k in ('Front_shell', 'Front_band', 'Front_surround', 'Front_inlay', 'Back_shell', 'Back_band'))
        print(f'  {n:10s} {"clear" if v < 1e-3 else "%.2f mm3" % v}')
    print('\nSUMMARY clashes over %.1f mm3:' % TOL, res if res else 'none')

if __name__ == '__main__':
    main()
