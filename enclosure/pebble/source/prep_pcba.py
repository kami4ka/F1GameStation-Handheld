# Turn a KiCad GLB export of the board into a compact .npz for render.py: one mesh per material, with the
# battery split off (it is a component of the board file) so the exploded view can move it on its own.
#   kicad-cli pcb export glb --subst-models --include-silkscreen --include-soldermask --include-pads \
#       --include-tracks --include-zones -f -o pcba.glb hardware/kicad/F1GameStation.kicad_pcb
#   python enclosure/pebble/source/prep_pcba.py pcba.glb pcba.npz
import sys
import numpy as np
import trimesh

sc = trimesh.load(sys.argv[1])
items = []
for node in sc.graph.nodes_geometry:
    T, g = sc.graph[node]
    m = sc.geometry[g]
    v = trimesh.transform_points(m.vertices, T) * 1000.0
    mt = m.visual.material
    c = np.asarray(mt.baseColorFactor if mt.baseColorFactor is not None else [128, 128, 128, 255], float)
    c = c / 255 if c.max() > 1 else c
    key = (*np.round(c, 3), round(float(mt.metallicFactor if mt.metallicFactor is not None else 0), 2),
           round(float(mt.roughnessFactor if mt.roughnessFactor is not None else .6), 2))
    items.append((np.c_[v[:, 0] - 150.0, 100.0 - v[:, 2], v[:, 1]], np.asarray(m.faces), key))
top = max(v[:, 2].max() for v, _, _ in items if np.ptp(v[:, 0]) > 150)     # board front face -> z 0
groups = {}
for v, f, key in items:
    v[:, 2] -= top
    c = (v.min(0) + v.max(0)) / 2
    # the cell's blue wrap, and everything deeper than the tallest back part (board, wires) over the middle
    blue = key[2] > 0.25 and key[0] < 0.1 and key[1] < 0.1
    part = 'battery' if blue or (c[2] < -5.5 and abs(c[0]) < 60) else 'board'
    vs, fs = groups.setdefault((part, key), ([], []))
    fs.append(f + sum(map(len, vs))); vs.append(v)
out = {}
for i, ((part, key), (vs, fs)) in enumerate(groups.items()):
    out[f'{part}|{i}|v'] = np.vstack(vs).astype(np.float32)
    out[f'{part}|{i}|f'] = np.vstack(fs).astype(np.int32)
    out[f'{part}|{i}|m'] = np.array(key, np.float32)          # r g b a metallic roughness (linear)
    V = out[f'{part}|{i}|v']; print(part, i, len(out[f'{part}|{i}|f']), key, V.min(0).round(1), V.max(0).round(1))
np.savez_compressed(sys.argv[2], **out)
