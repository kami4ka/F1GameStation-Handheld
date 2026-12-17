# Blender (Cycles) renders of the Pill with the real board inside: the README stills and the exploded-view
# animation. Needs `pip install bpy` and the board prepared by ../../pebble/source/prep_pcba.py.
#   python render.py pcba.npz out/ stills
#   python render.py pcba.npz out/ anim [first last]      -> out/f000.png ... (transparent background)
# Animation frames are composited and encoded by encode_gif.sh.
import os, sys, math
import numpy as np
import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..', '..', '..')
STL = os.path.join(HERE, '..', 'build')                     # full resolution from pebble.py: smooth highlights on the grips
if not os.path.isdir(STL):
    STL = os.path.join(HERE, '..', 'print', 'stl')
SCREEN = os.path.join(ROOT, 'docs', 'images', 'launcher-shelf.png')
NPZ, OUT, MODE = sys.argv[1], os.path.abspath(sys.argv[2]), sys.argv[3]
os.makedirs(OUT, exist_ok=True)
FRAMES = 168

bpy.ops.wm.read_factory_settings(use_empty=True)
scn = bpy.context.scene

# ---------------------------------------------------------------- materials
def mat(name, rgb, rough=0.45, metal=0.0, sss=0.0, coat=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*rgb, 1)
    b.inputs['Roughness'].default_value = rough; b.inputs['Metallic'].default_value = metal
    b.inputs['Coat Weight'].default_value = coat
    if sss:
        b.inputs['Subsurface Weight'].default_value = sss
        b.inputs['Subsurface Radius'].default_value = (1.0, 0.9, 0.8); b.inputs['Subsurface Scale'].default_value = 0.5
    return m

WHITE = mat('petg white', (0.80, 0.80, 0.78), 0.40, sss=0.12)
BLACK = mat('petg black', (0.030, 0.031, 0.035), 0.42)
STEEL = mat('steel', (0.62, 0.63, 0.65), 0.25, metal=1.0)
SILVER = mat('petg silver', (0.62, 0.63, 0.66), 0.30, metal=0.55)
COL = {n: SILVER for n in ('Front_band', 'Back_band', 'Front_inlay', 'Back_inlay', 'L_trigger', 'R_trigger')}

# ---------------------------------------------------------------- parts, each under an empty that the timeline moves
groups = {}
def group(name):
    if name not in groups:
        e = bpy.data.objects.new(name, None); scn.collection.objects.link(e); groups[name] = e
    return groups[name]

def smooth(o, deg=30):
    o.data.polygons.foreach_set('use_smooth', [True] * len(o.data.polygons))
    o.data.set_sharp_from_angle(angle=math.radians(deg))

def add_mesh(name, v, f, m, grp):
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(v)); me.vertices.foreach_set('co', np.asarray(v, np.float32).ravel())
    me.loops.add(3 * len(f)); me.loops.foreach_set('vertex_index', np.asarray(f, np.int32).ravel())
    me.polygons.add(len(f)); me.polygons.foreach_set('loop_start', np.arange(0, 3 * len(f), 3, dtype=np.int32))
    me.update(calc_edges=True); me.validate()
    me.materials.append(m)
    o = bpy.data.objects.new(name, me); scn.collection.objects.link(o); o.parent = group(grp)
    return o

GROUP = {'Front_inlay': 'Front_shell', 'Front_band': 'Front_shell', 'Front_surround': 'Front_shell',
         'Back_inlay': 'Back_shell', 'Back_band': 'Back_shell'}
for f in sorted(os.listdir(STL)):
    if not f.endswith('.stl'):
        continue
    n = f[:-4]
    bpy.ops.wm.stl_import(filepath=os.path.join(STL, f))
    o = bpy.context.selected_objects[0]
    o.data.materials.clear(); o.data.materials.append(COL.get(n, BLACK)); smooth(o)
    o.parent = group(GROUP.get(n, n))

d = np.load(NPZ)
for k in d.files:
    part, i, kind = k.split('|')
    if kind != 'v':
        continue
    r, g, b, a, metal, rough = map(float, d[f'{part}|{i}|m'])
    m = mat(f'{part}{i}', (r, g, b), rough if metal else .45, metal)
    if .8 < a < .86:                                              # solder mask: let the copper show through
        bs = m.node_tree.nodes['Principled BSDF']
        bs.inputs['Base Color'].default_value = (.012, .085, .045, 1); bs.inputs['Alpha'].default_value = .80
        bs.inputs['Roughness'].default_value = .25
    add_mesh(f'{part}{i}', d[k], d[f'{part}|{i}|f'], m, part)

# LCD module (106 x 67 x 3 mm, 1 mm above the board) with the launcher on it
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0.5, 2.5)); c = bpy.context.object
c.scale = (106, 67, 3.0); c.data.materials.append(mat('lcd frame', (0.55, 0.56, 0.58), 0.3, metal=0.9)); c.parent = group('LCD')
def quad(name, w, h, cy, z, m):
    me = bpy.data.meshes.new(name)
    me.from_pydata([(-w / 2, cy - h / 2, z), (w / 2, cy - h / 2, z), (w / 2, cy + h / 2, z), (-w / 2, cy + h / 2, z)], [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new()
    for li, q in enumerate([(0, 0), (1, 0), (1, 1), (0, 1)]):
        uv.data[li].uv = q
    me.materials.append(m); o = bpy.data.objects.new(name, me); scn.collection.objects.link(o); o.parent = group('LCD')
quad('lcd black', 102, 60, -1.75, 4.02, mat('lcd glass', (0.003, 0.003, 0.004), 0.12))
m = mat('screen', (0, 0, 0), 0.12); nt = m.node_tree; b = nt.nodes['Principled BSDF']
t = nt.nodes.new('ShaderNodeTexImage'); t.image = bpy.data.images.load(os.path.abspath(SCREEN)); t.interpolation = 'Cubic'
nt.links.new(t.outputs['Color'], b.inputs['Emission Color']); b.inputs['Emission Strength'].default_value = 2.2
quad('screen', 95.04, 53.86, -1.75, 4.05, m)

# four M2 x 12 screws, heads in the back shell's counterbores
SEAT = -10.6
for x, y in [(-57, 30), (57, 30), (-57, -30), (57, -30)]:
    for rad, z0, z1 in ((1.9, SEAT - 1.6, SEAT), (1.0, SEAT, SEAT + 12)):
        bpy.ops.mesh.primitive_cylinder_add(radius=rad, depth=z1 - z0, location=(x, y, (z0 + z1) / 2), vertices=48)
        o = bpy.context.object; o.data.materials.append(STEEL); smooth(o); o.parent = group('Screws')
    bpy.ops.mesh.primitive_cylinder_add(radius=0.8, depth=1.0, location=(x, y, SEAT - 1.45), vertices=6)
    o = bpy.context.object; o.data.materials.append(mat('socket', (0.02, 0.02, 0.02), 0.6)); o.parent = group('Screws')

# ---------------------------------------------------------------- exploded offsets (mm) and when each part moves (0..1 of the move)
EXPL = {'Screws': ((0, 0, -92), 0.00, 0.55), 'Back_shell': ((0, 0, -58), 0.08, 0.72), 'battery': ((0, 0, -24), 0.25, 0.85),
        'board': ((0, 0, 0), 0, 1), 'LCD': ((0, 0, 20), 0.30, 0.90), 'Front_shell': ((0, 0, 46), 0.14, 0.78),
        'L_trigger': ((-16, 18, 30), 0.30, 0.95), 'R_trigger': ((16, 18, 30), 0.30, 0.95), 'Power_button': ((26, 0, 22), 0.30, 0.95)}
for i, n in enumerate(['UP', 'LEFT', 'RIGHT', 'DOWN', 'X', 'Y', 'A', 'B', 'SELECT', 'START', 'MENU']):
    EXPL['Cap_' + n] = ((0, 0, 70), 0.02 * i, 0.62 + 0.035 * i)
def ease(t):
    t = min(max(t, 0.0), 1.0)
    return 4 * t ** 3 if t < .5 else 1 - (-2 * t + 2) ** 3 / 2
def explode(u):
    for n, (off, a, b) in EXPL.items():
        groups[n].location = [c * ease((u - a) / (b - a)) for c in off]

# ---------------------------------------------------------------- studio
w = bpy.data.worlds.new('w'); scn.world = w; w.use_nodes = True
bg = w.node_tree.nodes['Background']; bg.inputs[0].default_value = (0.55, 0.60, 0.70, 1); bg.inputs[1].default_value = 0.55
tgt = bpy.data.objects.new('tgt', None); scn.collection.objects.link(tgt)
rig = bpy.data.objects.new('rig', None); scn.collection.objects.link(rig)              # lights travel with the camera's yaw
def area(name, loc, size, power, color=(1, 1, 1)):
    l = bpy.data.lights.new(name, 'AREA'); l.size = size; l.energy = power; l.color = color
    o = bpy.data.objects.new(name, l); scn.collection.objects.link(o); o.location = loc; o.parent = rig
    ct = o.constraints.new('TRACK_TO'); ct.target = tgt; ct.track_axis = 'TRACK_NEGATIVE_Z'; ct.up_axis = 'UP_Y'
area('key', (-320, -260, 420), 220, 2.6e6, (1.0, 0.96, 0.90))
area('rim', (330, 300, 180), 200, 3.4e6, (0.72, 0.84, 1.0))
area('rim2', (-380, 260, 20), 160, 2.2e6, (1.0, 0.78, 0.55))
area('under', (60, -260, -360), 260, 1.7e6, (0.85, 0.90, 1.0))
cam_d = bpy.data.cameras.new('cam'); cam = bpy.data.objects.new('cam', cam_d); scn.collection.objects.link(cam); scn.camera = cam
cam_d.clip_start = 1; cam_d.clip_end = 5000; cam_d.lens = 70
ct = cam.constraints.new('TRACK_TO'); ct.target = tgt; ct.track_axis = 'TRACK_NEGATIVE_Z'; ct.up_axis = 'UP_Y'
def view(yaw, elev, dist, tz=-3.0):
    a, e = math.radians(yaw), math.radians(elev)
    tgt.location = (0, -2, tz)
    cam.location = (dist * math.sin(a) * math.cos(e), -2 - dist * math.cos(a) * math.cos(e), tz + dist * math.sin(e))
    rig.rotation_euler = (0, 0, a)

r = scn.render; r.engine = 'CYCLES'; r.film_transparent = True
r.image_settings.file_format = 'PNG'; r.image_settings.color_mode = 'RGBA'
prefs = bpy.context.preferences.addons['cycles'].preferences
prefs.compute_device_type = 'METAL'; prefs.get_devices()
for dv in prefs.devices: dv.use = True
scn.cycles.device = 'GPU'; scn.cycles.use_denoising = True
scn.view_settings.view_transform = 'AgX'; scn.view_settings.look = 'AgX - Medium High Contrast'

def shot(name, res, samples):
    r.resolution_x, r.resolution_y = res; scn.cycles.samples = samples
    r.use_persistent_data = True
    r.filepath = os.path.join(OUT, name + '.png'); bpy.ops.render.render(write_still=True)

# camera keys over one seamless loop: (time, yaw, elevation, distance)
KEYS = [(0.00, -24, 50, 455), (0.07, -22, 50, 455), (0.34, 24, 21, 745), (0.50, 52, 19, 745), (0.62, 92, 21, 735), (0.74, 142, 20, 500),
        (0.84, 204, -36, 470), (0.90, 222, -34, 470), (1.00, 336, 50, 455)]
def camera(t):
    from scipy.interpolate import PchipInterpolator
    k = np.array(KEYS); k2 = np.vstack([k[-3:-1] - [1, 360, 0, 0], k, k[1:3] + [1, 360, 0, 0]])
    return [float(PchipInterpolator(k2[:, 0], k2[:, i])(t)) for i in (1, 2, 3)]
def amount(t):                                   # 0 assembled, 1 exploded
    return min(max((t - 0.06) / 0.28, 0), 1) if t < 0.5 else 1 - min(max((t - 0.50) / 0.22, 0), 1)

if MODE == 'stills':
    explode(0); view(-28, 46, 455); shot('hero', (1600, 1000), 160)
    view(204, -34, 455, -6); shot('back', (1600, 1000), 160)
    explode(1); view(24, 20, 735, -12); shot('exploded', (1600, 1200), 160)
else:
    a, b = (int(x) for x in sys.argv[4:6]) if len(sys.argv) > 5 else (0, FRAMES - 1)
    step = int(sys.argv[6]) if len(sys.argv) > 6 else 1
    for i in range(a, b + 1, step):
        t = i / FRAMES
        u = amount(t); explode(u); view(*camera(t), tz=-3 - 9 * ease(u)); shot(f'f{i:03d}', (960, 640), 48)
