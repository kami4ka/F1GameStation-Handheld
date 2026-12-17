# Bambu Studio 3MFs for the Pill enclosure (X1C + AMS), one plate per file.
#   python enclosure/pill/source/make_3mf.py      (after pill.py has written ../build/*.stl)
# Also writes every part to ../print/stl, simplified to 0.01 mm, for other slicers.
# Filament 1 = black PETG (body), filament 2 = silver PETG (band, triggers, letters), in every file:
#   Pill_front.3mf   front shell face down; A/B/X/Y and SEL/START/MENU legends in the first 0.4 mm (2), the band in
#                    the last layers (2). The screen surround is its own part on filament 1: set it to
#                    another colour for a contrasting surround. No supports.
#   Pill_back.3mf    back shell open side down; the band is its first 0.5 mm (2), "GAME STATION" its top
#                    0.4 mm (2). Tree supports (build plate only) for the inside of the roof.
#   Pill_parts.3mf   caps and D-pad keys top down (plain), triggers (2), plunger.
import os, sys, zipfile, uuid
import numpy as np
import trimesh
import manifold3d as mf
from fontTools.ttLib import TTFont
from shapely.geometry import Polygon

HERE = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.join(HERE, '..', 'build')
PRINT = os.path.join(HERE, '..', 'print')
sys.path.insert(0, os.path.join(HERE, '..', '..', 'source'))
from cap_labels import text_contours, mesh_xml          # glyph flattening and mesh XML, shared

sys.path.insert(0, HERE)
from pill import font_path, G as PG
FONT = font_path()
LETTERS = {}            # caps are plain: A/B/X/Y are legends on the front shell, like SEL/START/MENU
DEPTH = 0.4
PLATE_C = (128.0, 128.0)
FLIP = np.diag([1.0, -1.0, -1.0, 1.0])                   # 180 deg about X: top down on the plate


def load(n):
    return trimesh.load(os.path.join(BUILD, n + '.stl'))


def to_mf(m):
    return mf.Manifold(mf.Mesh(vert_properties=np.asarray(m.vertices, np.float32), tri_verts=np.asarray(m.faces, np.uint32)))


def to_tm(m):
    mesh = m.to_mesh()
    t = trimesh.Trimesh(mesh.vert_properties[:, :3], mesh.tri_verts, process=True)
    if not t.is_watertight:                 # zero-area slivers at coplanar faces: drop them if that closes it
        c = t.copy(); c.update_faces(c.nondegenerate_faces()); c.remove_unreferenced_vertices()
        t = c if c.is_watertight else t
    return t


def letter(cap, ch, font):
    """sink a letter DEPTH into the flat cap top; returns (body, label)"""
    lo, hi = cap.bounds
    cx, cy, zt = (lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, hi[2]
    cs = text_contours(ch, font)
    pts = np.array([p for c in cs for p in c]); a, b = pts.min(0), pts.max(0)
    s = PG['legend_h'] / (b[1] - a[1])                  # 3.4 mm letters on the 6 mm flat top
    cs = [[((x - (a[0] + b[0]) / 2) * s + cx, (y - (a[1] + b[1]) / 2) * s + cy) for x, y in c] for c in cs]
    sec = mf.CrossSection([np.array(c) for c in cs], mf.FillRule.EvenOdd)
    pr = sec.extrude(DEPTH + 0.5).translate((0, 0, zt - DEPTH))
    m = to_mf(cap)
    return to_tm(m - pr), to_tm(m ^ pr)


def lay(meshes, at):
    """flip a group top down, sit it on z 0 and centre its footprint at `at`"""
    out = [m.copy() for m in meshes]
    for m in out:
        m.apply_transform(FLIP)
    lo = np.min([m.bounds[0] for m in out], 0); hi = np.max([m.bounds[1] for m in out], 0)
    d = np.array([at[0] - (lo[0] + hi[0]) / 2, at[1] - (lo[1] + hi[1]) / 2, -lo[2]])
    for m in out:
        m.apply_translation(d)
    return out


def write(objects, path, title):
    """objects: [(name, [(part name, mesh, extruder), ...])]"""
    objs, comps, items, cfg = [], [], [], []
    oid = 1
    for name, prts in objects:
        ids = []
        for _, m, _ in prts:
            objs.append(mesh_xml(oid, m)); ids.append(oid); oid += 1
        parent = oid; oid += 1
        cl = ''.join(f'    <component p:path="/3D/Objects/object_1.model" objectid="{i}" p:UUID="{uuid.uuid4()}" transform="1 0 0 0 1 0 0 0 1 0 0 0"/>\n' for i in ids)
        comps.append(f'  <object id="{parent}" p:UUID="{uuid.uuid4()}" type="model">\n   <components>\n{cl}   </components>\n  </object>\n')
        items.append(f'  <item objectid="{parent}" p:UUID="{uuid.uuid4()}" transform="1 0 0 0 1 0 0 0 1 0 0 0" printable="1"/>\n')
        pc = ''.join(f'    <part id="{i}" subtype="normal_part">\n      <metadata key="name" value="{pn}"/>\n      <metadata key="extruder" value="{ex}"/>\n    </part>\n'
                     for i, (pn, _, ex) in zip(ids, prts))
        cfg.append(f'  <object id="{parent}">\n    <metadata key="name" value="{name}"/>\n    <metadata key="extruder" value="{prts[0][2]}"/>\n{pc}  </object>\n')
    head = ('<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="en-US" '
            'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" '
            'xmlns:p="http://schemas.microsoft.com/3dmanufacturing/production/2015/06" requiredextensions="p">\n')
    model = (head + ' <metadata name="Application">BambuStudio-02.07.01.57</metadata>\n'
             ' <metadata name="BambuStudio:3mfVersion">1</metadata>\n'
             f' <metadata name="Title">{title}</metadata>\n'
             ' <resources>\n' + ''.join(comps) + ' </resources>\n <build>\n' + ''.join(items) + ' </build>\n</model>\n')
    objects_xml = head + ' <resources>\n' + ''.join(objs) + ' </resources>\n <build/>\n</model>\n'
    plate = '  <plate>\n    <metadata key="plater_id" value="1"/>\n' + ''.join(
        f'    <model_instance>\n      <metadata key="object_id" value="{c.split(chr(34))[1]}"/>\n      <metadata key="instance_id" value="0"/>\n    </model_instance>\n' for c in cfg) + '  </plate>\n'
    config = '<?xml version="1.0" encoding="UTF-8"?>\n<config>\n' + ''.join(cfg) + plate + '</config>\n'
    rels = '<?xml version="1.0" encoding="UTF-8"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n'
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml', '<?xml version="1.0" encoding="UTF-8"?>\n<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">\n'
                   ' <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>\n'
                   ' <Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>\n</Types>\n')
        z.writestr('_rels/.rels', rels + ' <Relationship Target="/3D/3dmodel.model" Id="rel-1" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>\n</Relationships>\n')
        z.writestr('3D/3dmodel.model', model)
        z.writestr('3D/Objects/object_1.model', objects_xml)
        z.writestr('3D/_rels/3dmodel.model.rels', rels + ' <Relationship Target="/3D/Objects/object_1.model" Id="rel-1" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>\n</Relationships>\n')
        z.writestr('Metadata/model_settings.config', config)
    print('wrote', path)


def slim(n):
    m = to_tm(to_mf(load(n)).simplify(0.01))
    m.export(os.path.join(PRINT, 'stl', n + '.stl'))


if __name__ == '__main__':
    os.makedirs(os.path.join(PRINT, 'stl'), exist_ok=True)
    for f in sorted(os.listdir(BUILD)):
        if f.endswith('.stl'):
            slim(f[:-4])
    K, S = 1, 2                                           # black body, silver band / letters
    f = lay([load('Front_shell'), load('Front_surround'), load('Front_inlay'), load('Front_band')], PLATE_C)
    write([('Front shell', [('Front shell', f[0], K), ('Screen surround', f[1], K),
                            ('Legends', f[2], S), ('Band', f[3], S)])],
          os.path.join(PRINT, 'Pill_front.3mf'), 'F1GameStation Pill front')
    b = lay([load('Back_shell'), load('Back_band'), load('Back_inlay')], PLATE_C)
    write([('Back shell', [('Back shell', b[0], K), ('Band', b[1], S), ('GAME STATION', b[2], S)])],
          os.path.join(PRINT, 'Pill_back.3mf'), 'F1GameStation Pill back')

    font = TTFont(FONT)
    objs = []
    slots = iter([(x, y) for y in (152, 136, 120) for x in (88, 103, 118, 133, 148, 163)])
    for n in ['A', 'B', 'X', 'Y', 'SELECT', 'START', 'MENU', 'UP', 'DOWN', 'LEFT', 'RIGHT']:
        cap = load('Cap_' + n)
        if n in LETTERS:
            body, lab = letter(cap, LETTERS[n], font)
            g = lay([body, lab], next(slots))
            objs.append(('Cap ' + n, [('Cap ' + n, g[0], K), ('Letter ' + n, g[1], S)]))
        else:
            objs.append(('Cap ' + n, [('Cap ' + n, lay([cap], next(slots))[0], K)]))
    objs.append(('Power plunger', [('Power plunger', lay([load('Power_button')], next(slots))[0], K)]))
    for n, at in (('L_trigger', (100, 90)), ('R_trigger', (156, 90))):
        objs.append((n.replace('_', ' '), [(n, lay([load(n)], at)[0], S)]))
    write(objs, os.path.join(PRINT, 'Pill_parts.3mf'), 'F1GameStation Pill buttons and triggers')
