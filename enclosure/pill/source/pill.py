# F1GameStation "Pill" enclosure (PSP-style): parametric, print-ready geometry for the unchanged rev 1/2 board.
#
# Derived from enclosure/pebble/source/pebble.py (same skin method, bosses, caps, plunger and the trigger
# mechanism of the original case, enclosure/source/enclosure.py v4, which was printed and works). Differences:
#   - outline: 202 x 80 pill with elliptical ends (semi-axes 24 x 40), flat back, no grip horns
#   - L/R triggers are short slices of a contrasting band that runs round the whole edge (AMS filament 2),
#     following the elliptical corners; pivot, stop rib and leaf spring are re-placed on the curve
#   - A/B/X/Y and SEL / START / MENU legends on the face, same letter height, filament 2 inlays
#   - longer power plunger (the curved end sits ~10 mm from SW3) with guide rails in the front shell
#
# Coordinates (mm): origin at the PCB centre, +Z towards the user, Z 0 = PCB front face, PCB back -1.6.
# KiCad -> here: x = kx - 150, y = 100 - ky.
#
# Run (needs numpy scipy scikit-image shapely manifold3d trimesh fonttools):
#   python enclosure/pill/source/pill.py      -> enclosure/pill/build/*.stl (not in git)
#
# Printing (Bambu X1C, PETG, 0.4 nozzle):
#   Front shell  filament 1, face down on textured PEI; SEL/START/MENU legends in the first 2 layers and
#                the band (everything below BAND_Z1) in the last layers are filament 2.
#   Back shell   filament 1, open side down; the band (everything above BAND_Z0) is its first layers in
#                filament 2, "GAME STATION" in its top 2 layers. Tree supports for the inside of the roof.
#   Caps, D-pad  filament 1, top down, plain (A/B/X/Y are legends on the face, like SEL/START/MENU).
#   Triggers     filament 2, on their front (flat top) face. Power plunger on its side.

import os, sys, math, pickle
import numpy as np
from scipy import ndimage
from skimage import measure
import shapely
from shapely.geometry import box, Point, Polygon, MultiPolygon
from shapely.ops import unary_union
from shapely import affinity
import manifold3d as mf

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, '..', 'build')          # full-resolution parts; make_3mf.py fills ../print from them

# ---------------------------------------------------------------- parameters
P = dict(
    cw=202.0, ch=80.0, end_a=24.0,           # pill: straight top/bottom to |x| 77, elliptical ends 24 x 40
    zf=6.0, zb=-12.8,                        # front face, back face at the centre (battery 606090 back at -10.1)
    rf=3.5, rb=6.5,                          # front / back edge radii
    wall=2.0, face=1.6,
    horn_h=0.0, horn_c=(74.0, -20.0), horn_s=(15.0, 26.0), horn_tilt=18.0, horn_x0=(58.0, 68.0),  # rear grips
    rib_a=0.35, rib_pitch=3.2,               # grip texture amplitude / pitch
    split=-1.6,                              # shells meet at the PCB back face
    grid=0.3,                                # SDF grid (mm)
    # screen
    win=(0.0, -1.75, 100.0, 57.5, 1.2), win_chamfer=0.8,
    surround=(109.0, 66.5, 6.0), inlay_t=0.6,
    # buttons (dpad_flange 0.8: the up arm's flange must clear the L trigger spring pad)
    btn_clear=0.3, cap_d=7.0, cap_proud=1.6, flange=1.2, flange_t=0.8,
    dpad_arm=8.0, dpad_span=25.0, dpad_proud=1.7, dpad_flange=0.8, dkey_tip=2.6,
    pill=(9.0, 4.0), small_d=5.0, small_proud=1.1,
    sw_top_face=0.78, sw_top_small=2.58,     # actuator tops: SKRRAAE010, SH-1808SN (3D models)
    # fasteners
    boss_d=6.5, insert_d=3.2, insert_depth=4.2, screw_d=2.4, head_d=4.4, head_depth=2.2,
    # ports
    usb=(12.7, 6.8, -2.78), usb_chamfer=0.3,   # USB-C overmold spec max 12.35 x 6.5; receptacle sits 4.9 mm behind the skin
    tf=(15.0, 2.8), pwr=(5.0, 4.4), pwr_y=-12.0,
    led_d=1.6, pinhole_d=1.6,
    # alignment lip (front shell, hangs inside the back shell wall)
    lip_t=0.8, lip_h=1.4, lip_gap=0.15,
    # triggers (enclosure.py E[...], v4)
    trig_x_in=62.0, trig_y_lo=28.0, trig_depth=4.0, trig_z0=-3.0, trig_z1=3.6, trig_gap=0.4,
    legend_h=3.4, rail_t=1.2,
    band_z=(-2.1, 2.7),                      # visible band 4.8 mm, centred on the triggers (z -3.0..3.6)
    pin_hole=2.3, pin_socket=1.8, trig_proud=1.2, trig_round=1.0,
    trig_switch_x=78.0, trig_stroke=0.4, stop_z0=0.3, spring_t=0.6, spring_len=6.5, spring_preload=0.15,
)
G = P
HOLES = [(-57, 30), (57, 30), (-57, -30), (57, -30)]
DPAD_C = (-73.0, 12.0); ABXY_C = (73.0, 12.0); PITCH = 9.0
DPAD_SW = [(-73, 21), (-73, 3), (-82, 12), (-64, 12)]
ABXY = {'X': (73, 21), 'B': (73, 3), 'Y': (64, 12), 'A': (82, 12)}
SMALL = {'SELECT': (65.5, -18), 'START': (80.5, -18), 'MENU': (73, -29)}
LEDS = [(-82, -32), (-76, -32), (-72, -32), (-68, -32), (-64, -32)]
SPK = (-73.0, -22.0)
# PCB edge rests: four ribs off the back shell side walls, top at the split (0.09 mm under the PCB back),
# reaching 1.1 mm under the PCB's left and right edges. With the 4 screw bosses they carry button
# presses into the shell. y ranges keep clear of J1 (back, right), the power plunger and the triggers.
EDGE_RESTS = [(sx, y0, y1) for sx in (-1, 1) for (y0, y1) in ((13.2, 19.0), (-27.0, -19.0))]
REST_IN = 86.9                       # |x| where a rest ends under the PCB (edge at 88)
PINHOLES = [(62.0, 26.0), (-48.0, -2.0)]     # SW1 / SW2 (SH-1808SN on the PCB back: FEL and reset)
TF_X = -38.0
PCB = None

# ---------------------------------------------------------------- 2D helpers
def rrect(cx, cy, w, h, r):
    b = box(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
    r = min(r, w / 2 - 1e-3, h / 2 - 1e-3)
    return b.buffer(-r, quad_segs=24).buffer(r, quad_segs=24) if r > 0 else b

def outline():
    a, b = G['end_a'], G['ch'] / 2
    c = G['cw'] / 2 - a
    t = np.linspace(-np.pi / 2, np.pi / 2, 181)
    right = [(c + a * np.cos(q), b * np.sin(q)) for q in t]
    left = [(-c - a * np.cos(q), -b * np.sin(q)) for q in t]
    return Polygon(right + left).buffer(0)

OUTLINE = outline()
PCB = rrect(0, 0, 176, 70, 7)

def xs(poly):
    """shapely polygon(s) -> manifold CrossSection"""
    polys = []
    for g in getattr(poly, 'geoms', [poly]):
        if g.is_empty:
            continue
        g = shapely.geometry.polygon.orient(g, 1.0)
        polys.append(np.array(g.exterior.coords[:-1]))
        for h in g.interiors:
            polys.append(np.array(h.coords[:-1]))
    return mf.CrossSection(polys, mf.FillRule.EvenOdd)

def prism(poly, z0, z1):
    return xs(poly).extrude(z1 - z0).translate((0, 0, z0))

def cyl(x, y, d, z0, z1, n=48):
    return mf.Manifold.cylinder(z1 - z0, d / 2, d / 2, n).translate((x, y, z0))

def U(ms):
    ms = [m for m in ms if m is not None]
    return mf.Manifold.batch_boolean(ms, mf.OpType.Add) if ms else mf.Manifold()

def font_path():
    # DejaVu Sans Bold ships with the launcher, so the legends come out the same on any computer
    for f in (os.environ.get('F1GS_FONT', ''),
              os.path.join(HERE, '..', '..', '..', 'firmware', 'launcher', 'assets', 'fonts', 'DejaVuSans-Bold.ttf'),
              '/System/Library/Fonts/Supplemental/Arial Black.ttf'):
        if f and os.path.exists(f):
            return f
    raise FileNotFoundError('no legend font found; set F1GS_FONT')

def text_xs(txt, cx, cy, height, mirror=False):
    """legend text as a CrossSection, cap height `height`, centred on cx, cy"""
    from fontTools.ttLib import TTFont
    sys.path.insert(0, os.path.join(HERE, '..', '..', 'source'))
    from cap_labels import text_contours
    cs = text_contours(txt, TTFont(font_path()))
    pts = np.vstack([np.array(c) for c in cs]); lo, hi = pts.min(0), pts.max(0)
    sc_ = height / (hi[1] - lo[1]); ctr = (lo + hi) / 2
    out = []
    for c in cs:
        a = (np.array(c) - ctr) * sc_
        if mirror:
            a[:, 0] *= -1
        out.append(a + np.array([cx, cy]))
    return mf.CrossSection(out, mf.FillRule.EvenOdd)

# ---------------------------------------------------------------- skin SDF
def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)

def horn(x, y):
    """depth added behind the flat back: one tilted bump per side, nothing inside |x| < horn_x0[0]"""
    hx, hy = G['horn_c']; sx_, sy_ = G['horn_s']; a = math.radians(G['horn_tilt'])
    x = np.asarray(x, float); y = np.asarray(y, float); out = np.zeros_like(x)
    for s in (-1, 1):
        dx, dy = x - s * hx, y - hy
        u = dx * math.cos(a) + s * dy * math.sin(a)          # tilt: the grip leans out towards the lower corner
        v = -s * dx * math.sin(a) + dy * math.cos(a)
        q = (u / sx_) ** 2 + (v / sy_) ** 2
        out += G['horn_h'] * np.exp(-q ** 1.6)
    return out * smoothstep(G['horn_x0'][0], G['horn_x0'][1], np.abs(x))

def rib_mask(x, y):
    return smoothstep(0.35, 0.6, horn(x, y) / G['horn_h'])

def outline_sdf2(poly, X, Y, res=0.05):
    """signed 2D distance (negative inside) on the grid X, Y via an EDT on a fine raster"""
    x0, y0, x1, y1 = X.min() - 1, Y.min() - 1, X.max() + 1, Y.max() + 1
    nx, ny = int((x1 - x0) / res) + 1, int((y1 - y0) / res) + 1
    gx = x0 + np.arange(nx) * res; gy = y0 + np.arange(ny) * res
    from PIL import Image, ImageDraw
    img = Image.new('1', (nx, ny), 0)
    ImageDraw.Draw(img).polygon([((px - x0) / res, (py - y0) / res) for px, py in poly.exterior.coords], fill=1)
    inside = np.array(img, bool).T                       # PIL is (row=y, col=x) -> [x, y]
    d_out = ndimage.distance_transform_edt(~inside) * res
    d_in = ndimage.distance_transform_edt(inside) * res
    sd = np.where(inside, -d_in + res / 2, d_out - res / 2)
    fi = ndimage.map_coordinates(sd, [(X - x0) / res, (Y - y0) / res], order=1)
    return fi

def round_int(a, b, r):
    """intersection of two SDFs with a circular fillet of radius r on the edge"""
    ux = np.maximum(r + a, 0); uy = np.maximum(r + b, 0)
    return np.minimum(-r, np.maximum(a, b)) + np.sqrt(ux * ux + uy * uy)

def skin_mesh(offset, rf, rb, ztop, textured):
    h = G['grid']
    x = np.arange(-106, 106 + h, h); y = np.arange(-45, 45 + h, h); z = np.arange(-20, 9 + h, h)
    X2, Y2 = np.meshgrid(x, y, indexing='ij')
    d2 = outline_sdf2(OUTLINE, X2, Y2) + offset
    zb2 = G['zb'] - horn(X2, Y2) + offset
    # slope correction so the back term is a distance, not a height difference
    gxz, gyz = np.gradient(zb2, h)
    norm = np.sqrt(1 + gxz ** 2 + gyz ** 2)
    tex = np.zeros_like(X2)
    if textured:
        tex = G['rib_a'] * rib_mask(X2, Y2) * np.cos(2 * np.pi * Y2 / G['rib_pitch'])
    vol = np.empty((len(x), len(y), len(z)), np.float32)
    for k, zz in enumerate(z):
        a = d2
        bt = zz - ztop
        bb = (zb2 - zz) / norm
        f = round_int(a, bt, rf)
        f = round_int(f, bb, rb)
        vol[:, :, k] = f + tex * np.clip(1 - np.abs(bb) / 1.0, 0, 1) * (zz < G['split'] - 1.0)
    verts, faces, _, _ = measure.marching_cubes(vol, 0.0, spacing=(h, h, h))
    verts += np.array([x[0], y[0], z[0]])
    m = mf.Manifold(mf.Mesh(vert_properties=verts.astype(np.float32), tri_verts=faces.astype(np.uint32)))
    if m.volume() < 0:
        m = mf.Manifold(mf.Mesh(vert_properties=verts.astype(np.float32), tri_verts=faces[:, ::-1].astype(np.uint32)))
    assert m.status() == mf.Error.NoError and m.volume() > 0, m.status()
    return m

# ---------------------------------------------------------------- trigger kinematics (enclosure.py)
cw, ch, wall = G['cw'], G['ch'], G['wall']
zf, face_in = G['zf'], G['zf'] - G['face']
INNER = OUTLINE.buffer(-wall, quad_segs=24)

def wall_x(y, poly=OUTLINE):
    """x of the right-hand edge of poly at height y"""
    seg = poly.intersection(shapely.geometry.LineString([(0, y), (200, y)]))
    return seg.bounds[2]

TX_IN, TY_LO = G['trig_x_in'], G['trig_y_lo']
PIV_X = TX_IN + 2.2; PIV_Y = ch / 2 - G['trig_depth'] / 2
TRIG_TH = G['trig_stroke'] / (G['trig_switch_x'] - PIV_X)
def trig_disp(x, y):
    return TRIG_TH * (y - PIV_Y), -TRIG_TH * (x - PIV_X)
y_end = TY_LO
def _keep(sx, len_extra=0.0, wrap_extra=0.0):
    x_in = sx * (TX_IN - len_extra)
    return box(min(x_in, sx * (cw / 2 + 5)), TY_LO - wrap_extra, max(x_in, sx * (cw / 2 + 5)), ch / 2 + 5)
_tri = OUTLINE.difference(OUTLINE.buffer(-G['trig_depth'], quad_segs=24)).intersection(_keep(1))
_far = max(math.hypot(x - PIV_X, y - PIV_Y) for x, y in _tri.exterior.coords)
POCKET_IN = TRIG_TH * _far + 0.3
_x_end_mid = wall_x(y_end) - G['trig_depth'] / 2
END_GAP = -trig_disp(_x_end_mid, y_end)[1] + 0.5
# the trigger tongue hangs below the trigger's end, inside the (slanted) end wall
x_side_in = min(wall_x(yy, INNER) for yy in np.linspace(y_end - 6.4, y_end + 0.2, 14))
TONGUE_X1 = x_side_in - 0.3
_rib_dx = -trig_disp(TONGUE_X1 - 2.0, y_end - 3.4)[0]
RIB = (TONGUE_X1 - 0.8 - 0.4 - _rib_dx - 1.2, TONGUE_X1 - 0.8 - 0.4 - _rib_dx, y_end - 4.0, y_end - 2.8)
g_in = -trig_disp(RIB[1], RIB[3])[1] + 0.03
WINDOW = (RIB[0] - 0.4, RIB[1] + 0.4 + _rib_dx, RIB[2], RIB[3] + g_in)
TONGUE = (WINDOW[0] - 0.8, TONGUE_X1, y_end - 6.4, y_end + 0.2)
SPRING = (TONGUE[0] - G['spring_len'], TONGUE[0] + 0.4, TONGUE[2], TONGUE[2] + G['spring_t'])
BUMP = (SPRING[0], SPRING[0] + 1.0, TONGUE[2] - 0.4, TONGUE[2])
_bump_dx = -trig_disp(BUMP[0] + 0.5, BUMP[2])[0]
PAD = (BUMP[0] - 0.3 - _bump_dx, BUMP[1] + 0.2, BUMP[2] - 2.0, BUMP[2] + G['spring_preload'])
# band: the edge strip in filament 2; the triggers (taller) sit in notches across it
BAND_Z0, BAND_Z1 = G['band_z']
# power plunger: SW3 at the PCB edge (x 88), the skin ~10 mm further out on the curved end
_py = np.linspace(G['pwr_y'] - (G['pwr'][0] + 2.4) / 2 - 0.3, G['pwr_y'] + (G['pwr'][0] + 2.4) / 2 + 0.3, 9)
PWR_XW = wall_x(G['pwr_y']); PWR_XI = min(wall_x(y, INNER) for y in _py) - 0.4   # flange clears the curved wall

def bx(b, sx):
    x0, x1, y0, y1 = b
    return box(min(sx * x0, sx * x1), y0, max(sx * x0, sx * x1), y1)

def corner_band2d(depth, len_extra, wrap_extra, sx, out=0.0):
    ring = OUTLINE.buffer(0.01 + out, quad_segs=24).difference(OUTLINE.buffer(-depth, quad_segs=24))
    return ring.intersection(_keep(sx, len_extra, wrap_extra))

def trigger(sx):
    z0, z1 = G['trig_z0'], G['trig_z1']
    t = prism(corner_band2d(G['trig_depth'], 0, 0, sx), z0, z1)
    px, py = sx * PIV_X, PIV_Y
    t = t - cyl(px, py, G['pin_hole'], z0 - 1, z1 + 1)
    t = t - prism(rrect(0, 0, 176 + 3, 70 + 3, 8.0), -1.6 - 0.5, G['stop_z0'])
    # finger lip trig_proud outside the outline, outer edges rounded (0.1 mm slices)
    p, rr = G['trig_proud'], G['trig_round']
    keep = _keep(sx)
    inner = OUTLINE.buffer(-0.01, quad_segs=24)
    slices = []
    n = 10
    zs = np.linspace(z0, z1, int(round((z1 - z0) / 0.1)) + 1)
    for za, zb_ in zip(zs[:-1], zs[1:]):
        zm = (za + zb_) / 2
        d = min(zm - z0, z1 - zm)
        o = p if d >= rr else p - (rr - math.sqrt(max(rr * rr - (rr - d) ** 2, 0)))
        o = max(o, 0.05)
        ring = OUTLINE.buffer(o, quad_segs=24).difference(inner).intersection(keep)
        slices.append(prism(ring, za, zb_ + 1e-3))
    t = t + U(slices)
    zt0 = G['stop_z0']
    t = t + prism(bx(TONGUE, sx), zt0, z1) + prism(bx(SPRING, sx), zt0, z1) + prism(bx(BUMP, sx), zt0, z1)
    t = t - prism(bx(WINDOW, sx), zt0 - 1, z1 + 1)
    return t

# ---------------------------------------------------------------- build
def build():
    print('skin ...', flush=True)
    body = skin_mesh(0.0, G['rf'], G['rb'], G['zf'], textured=False)
    cav = skin_mesh(wall, 0.6, max(G['rb'] - wall, 0.5), face_in, textured=False)
    shell = body - cav
    print('skin done', flush=True)

    def floor_z(x, y):
        """z of the cavity floor (inside of the back) at x, y"""
        return float(G['zb'] - horn(np.array([x]), np.array([y]))[0] + wall)

    cuts, adds = [], []
    # ---- front face
    wx, wy, ww, wh, wr = G['win']
    c = G['win_chamfer']
    win = prism(rrect(wx, wy, ww, wh, wr), face_in - 1, zf + 1)
    # 45 degree chamfer on the front edge of the window
    cham = []
    for k in range(8):
        zz = zf - c + c * k / 8
        o = c * k / 8
        cham.append(prism(rrect(wx, wy, ww + 2 * o, wh + 2 * o, wr + o), zz, zz + c / 8 + 1e-3))
    cuts += [win, U(cham), prism(rrect(wx, wy, ww + 2 * c, wh + 2 * c, wr + c), zf, zf + 1)]
    cl = G['btn_clear']
    for name, (x, y) in ABXY.items():
        cuts.append(cyl(x, y, G['cap_d'] + 2 * cl, face_in - 1, zf + 1, 64))
    CROSS = unary_union([rrect(*DPAD_C, G['dpad_span'], G['dpad_arm'], 1.6), rrect(*DPAD_C, G['dpad_arm'], G['dpad_span'], 1.6)]).buffer(1.0, quad_segs=16).buffer(-1.0, quad_segs=16)
    # PSP-style D-pad: four separate keys cut from the cross, pointed inner ends, the face as a web between
    DKEYS = {}
    for n, ang in (('RIGHT', 0), ('UP', 90), ('LEFT', 180), ('DOWN', 270)):
        wedge = Polygon([(G['dkey_tip'], 0), (G['dkey_tip'] + 40, 40), (G['dkey_tip'] + 40, -40)])
        wedge = affinity.translate(affinity.rotate(wedge, ang, origin=(0, 0)), *DPAD_C)
        DKEYS[n] = CROSS.intersection(wedge).buffer(-0.4, quad_segs=8).buffer(0.4, quad_segs=8)
        cuts.append(prism(DKEYS[n].buffer(cl, quad_segs=16), face_in - 1, zf + 1))
    PILLS = {n: rrect(x, y, *G['pill'], G['pill'][1] / 2) for n, (x, y) in SMALL.items() if n != 'MENU'}
    for n, poly in PILLS.items():
        cuts.append(prism(poly.buffer(cl, quad_segs=16), face_in - 1, zf + 1))
    cuts.append(cyl(*SMALL['MENU'], G['small_d'] + 2 * cl, face_in - 1, zf + 1))
    for x, y in LEDS:
        cuts.append(cyl(x, y, G['led_d'], face_in - 1, zf + 1, 24))
    for i in range(-3, 4):
        for j in range(-3, 4):
            if i * i + j * j <= 10:
                cuts.append(cyl(SPK[0] + i * 2.4, SPK[1] + j * 2.4, 1.3, face_in - 1, zf + 1, 20))
    # ---- side openings
    def wall_y(x):
        seg = OUTLINE.intersection(shapely.geometry.LineString([(x, -100), (x, 0)]))
        return seg.bounds[1]
    uw, uh, uz = G['usb']
    yb = wall_y(0.0)
    def stadium_y(cx, cz, w, h, y0, y1):
        s = rrect(cx, cz, w, h, h / 2 - 1e-3)
        return prism(s, -y1, -y0).rotate((90, 0, 0))     # (x, y, z) -> (x, -z, y)
    cuts.append(stadium_y(0, uz, uw, uh, yb - 2, yb + wall + 2))
    # the skin's inner face is a meshed surface, so a hole that runs out through it leaves a stepped rim
    # you can see through the opening: relieve it from 0.9 mm deep (the wall is 1.05 mm where the front shell's lip sits), so the visible end is a clean ledge
    cuts.append(stadium_y(0, uz, uw + 1.6, uh + 1.6, yb + 0.9, yb + wall + 2))
    ch_ = G['usb_chamfer']
    # 45 degree lead-in as one smooth frustum (a stack of steps showed up as a serrated rim)
    cuts.append((stadium_y(0, uz, uw + 2 * ch_ + 0.6, uh + 2 * ch_ + 0.6, yb - 0.3, yb - 0.29)
                 + stadium_y(0, uz, uw, uh, yb + ch_, yb + ch_ + 0.01)).hull())
    tw, th = G['tf']
    ytf = wall_y(TF_X)
    tf_z = -1.6 - 1.85 / 2
    cuts.append(prism(box(TF_X - tw / 2, ytf - 2, TF_X + tw / 2, ytf + wall + 2), tf_z - th / 2, tf_z + th / 2))
    cuts.append(prism(box(TF_X - tw / 2 - 0.8, ytf + 0.9, TF_X + tw / 2 + 0.8, ytf + wall + 2), tf_z - th / 2 - 0.8, tf_z + th / 2 + 0.8))
    pw, ph = G['pwr']
    cuts.append(prism(box(PWR_XI - 1, G['pwr_y'] - pw / 2, PWR_XW + 1, G['pwr_y'] + pw / 2), 1.65 - ph / 2, 1.65 + ph / 2))
    # ---- back: screw counterbores, FEL/reset pinholes
    for x, y in HOLES:
        zo = G['zb'] - float(horn(np.array([x]), np.array([y]))[0])
        cuts.append(cyl(x, y, G['head_d'], zo - 5, zo + G['head_depth']))
        cuts.append(cyl(x, y, G['screw_d'], zo - 5, G['split'] + 0.01))
    for x, y in PINHOLES:
        cuts.append(cyl(x, y, G['pinhole_d'], -30, floor_z(x, y) + 0.5, 24))
    # ---- trigger pockets
    g = G['trig_gap']
    for sx in (-1, 1):
        cuts.append(prism(corner_band2d(G['trig_depth'] + POCKET_IN, g, END_GAP, sx, out=3.0), G['trig_z0'] - g, G['trig_z1'] + g))

    # ---- internal additions (clipped to the outer body so nothing pokes through the skin)
    for x, y in HOLES:
        adds.append(cyl(x, y, G['boss_d'], 0.0, face_in + 0.5))                       # front bosses (inserts)
        adds.append(cyl(x, y, G['boss_d'], floor_z(x, y) - 1.0, G['split']))         # back bosses
    for sx, y0, y1 in EDGE_RESTS:                                                    # PCB edge rests
        xa, xb = sorted((sx * REST_IN, sx * (cw / 2 + 1)))
        adds.append(prism(box(xa, y0, xb, y1), -30, G['split']))
    for sx in (-1, 1):
        px, py = sx * PIV_X, PIV_Y
        adds.append(cyl(px, py, 4.4, G['trig_z1'] + g, face_in + 0.5))
        adds.append(cyl(px, py, 4.4, -25, G['trig_z0'] - g))
        adds.append(prism(bx(RIB, sx), 0.6, face_in + 0.3))
        adds.append(prism(bx(PAD, sx), 0.6, face_in + 0.3))
    # power plunger guide: two rails from the face down past the PCB edge, outside the board
    for s_ in (-1, 1):
        yy = G['pwr_y'] + s_ * ((pw + 2.4) / 2 + 0.25 + G['rail_t'] / 2)
        adds.append(prism(box(176 / 2 + 0.6, yy - G['rail_t'] / 2, PWR_XI + 0.5, yy + G['rail_t'] / 2), -1.4, face_in + 0.3))
    # alignment lip: a ring just inside the wall, from the split up into the front shell
    lip_ring = OUTLINE.buffer(-(wall + G['lip_gap']), quad_segs=24).difference(OUTLINE.buffer(-(wall + G['lip_gap'] + G['lip_t']), quad_segs=24))
    keepout = [corner_band2d(G['trig_depth'] + POCKET_IN + 3, 3, END_GAP + 3, s, out=3) for s in (-1, 1)]
    keepout.append(box(176 / 2, G['pwr_y'] - 6, cw / 2 + 5, G['pwr_y'] + 6))
    for sx, y0, y1 in EDGE_RESTS:                                  # the lip steps around the edge rests
        xa, xb = sorted((sx * (REST_IN - 1), sx * (cw / 2 + 5)))
        keepout.append(box(xa, y0 - 0.6, xb, y1 + 0.6))
    lip_ring = lip_ring.difference(unary_union(keepout))
    holes2 = []
    for x, y in HOLES:
        holes2.append(cyl(x, y, G['insert_d'], -0.01, G['insert_depth']))
    for sx in (-1, 1):
        px, py = sx * PIV_X, PIV_Y
        holes2.append(cyl(px, py, G['pin_socket'], floor_z(px, py) + 1.0, face_in + 1.0, 24))

    print('booleans ...', flush=True)
    solid_body = body
    inner_adds = U(adds) ^ solid_body
    shell = (shell + inner_adds) - U(cuts) - U(holes2)
    front = shell ^ prism(OUTLINE.buffer(5), G['split'], 30)
    back = shell ^ prism(OUTLINE.buffer(5), -40, G['split'])
    # alignment lip on the FRONT shell (it prints face down, so the lip is on top; the back shell then
    # prints open side down on a flat rim): a ring hanging below the split just inside the back wall
    lip_root = OUTLINE.buffer(-1.0, quad_segs=24).difference(OUTLINE.buffer(-(wall + G['lip_gap'] + G['lip_t']), quad_segs=24)).difference(unary_union(keepout))
    # the root thickens the wall where the lip hangs; taper its top 45 degrees so it is no ledge face down
    root = [prism(lip_root, G['split'], G['split'] + 0.5)]
    for k in range(5):
        o = 0.2 * (k + 1)
        root.append(prism(OUTLINE.buffer(-1.0, quad_segs=24).difference(OUTLINE.buffer(-(wall + G['lip_gap'] + G['lip_t']) + o, quad_segs=24)).difference(unary_union(keepout)),
                          G['split'] + 0.5 + 0.2 * k - 1e-3, G['split'] + 0.5 + 0.2 * (k + 1)))
    lip = prism(lip_ring, G['split'] - G['lip_h'], G['split'] + 0.01) + (U(root) ^ body)
    front = front + lip - U(cuts)

    # AMS colour 2 on the front (first layers, face down): screen surround and Start/Select legends
    sw, sh, sr = G['surround']
    inl_poly = rrect(wx, wy, sw, sh, sr)
    lh = G['legend_h']                                   # same cap height as the A/B/X/Y cap letters
    legends = [text_xs('SEL', SMALL['SELECT'][0] - 1.5, SMALL['SELECT'][1] + 5.0, lh),
               text_xs('START', SMALL['START'][0] + 1.5, SMALL['START'][1] + 5.0, lh),
               text_xs('MENU', SMALL['MENU'][0], SMALL['MENU'][1] - 5.0, lh)]
    for n, (x, y) in ABXY.items():                       # A/B/X/Y on the face, just outside each cap
        ux, uy = x - ABXY_C[0], y - ABXY_C[1]; r = math.hypot(ux, uy)
        o = 6.4 + 0.6 * abs(ux) / r                       # letters are wider than tall: more room sideways
        legends.append(text_xs(n, x + ux / r * o, y + uy / r * o, lh))
    # cut the shell with the full prisms (they stick out above the face) rather than with the clipped
    # inlays: subtracting a part that is coplanar with the face left zero-thickness films over some letters
    sur_cut = prism(inl_poly, zf - G['inlay_t'], zf + 1)
    leg_cut = U([t.extrude(0.4 + 1).translate((0, 0, zf - 0.4)) for t in legends])
    surround = sur_cut ^ front
    inlay = leg_cut ^ front
    surround.volume(); inlay.volume()                    # evaluate now (manifold 3.0 lost them when shared lazily)
    front = front - prism(inl_poly, zf - G['inlay_t'], zf + 1) - U([t.extrude(0.4 + 1).translate((0, 0, zf - 0.4)) for t in legends])
    # band: the front shell below BAND_Z1 (its last layers, printed face down)
    band_cut = prism(OUTLINE.buffer(5), -40, BAND_Z1)
    front_band = front ^ band_cut; front_band.volume()
    front = front - prism(OUTLINE.buffer(5), -40, BAND_Z1)
    # back legend, white, in the top layers of the back shell (it prints open side down)
    zb0 = G['zb']
    logo = text_xs('GAME STATION', 0, -2, 3.2, mirror=True)
    logo_cut = logo.extrude(0.4 + 1).translate((0, 0, zb0 - 1))
    back_inlay = logo_cut ^ back; back_inlay.volume()
    back = back - logo.extrude(0.4 + 1).translate((0, 0, zb0 - 1))
    band_cut = prism(OUTLINE.buffer(5), BAND_Z0, 40)
    back_band = back ^ band_cut; back_band.volume()
    back = back - prism(OUTLINE.buffer(5), BAND_Z0, 40)

    # ---------------------------------------------------------- moving parts
    parts = {}
    for sx, n in ((-1, 'L'), (1, 'R')):
        parts[n + '_trigger'] = trigger(sx)
    # Caps print top down (letters in the first layers), so tops are flat with a 45 degree edge
    # chamfer instead of a dome; flange under the face, stem onto the actuator.
    fl_top = face_in - 0.1
    def chamfered(poly, z0, ztop, c=0.5, steps=5):
        m = prism(poly, z0, ztop - c)
        for k in range(steps):
            o = c * (k + 0.5) / steps
            m = m + prism(poly.buffer(-o, quad_segs=16), ztop - c + c * k / steps - 1e-3, ztop - c + c * (k + 1) / steps)
        return m
    def layer_top(sw_top, proud, gap=0.06, layer=0.2):
        """cap top height so the stem (printed top down) is a whole number of layers long and ends `gap`
        above the switch plunger: off-layer lengths get rounded by the slicer, which can preload the
        switch (0.2-0.25 mm travel) or leave dead travel"""
        return sw_top + gap + round((zf + proud - sw_top - gap) / layer) * layer
    def cap(poly, x, y, proud, sw_top, stem_d):
        top = chamfered(poly, fl_top, layer_top(sw_top, proud))
        fl = prism(poly.buffer(G['flange'], quad_segs=16), fl_top - G['flange_t'], fl_top)
        stem = cyl(x, y, stem_d, sw_top + 0.06, fl_top - G['flange_t'] + 0.01, 32)
        return top + fl + stem
    for name, (x, y) in ABXY.items():
        parts['Cap_' + name] = cap(Point(x, y).buffer(G['cap_d'] / 2, quad_segs=32), x, y, G['cap_proud'], G['sw_top_face'], G['cap_d'] * 0.6)
    parts['Cap_MENU'] = cap(Point(*SMALL['MENU']).buffer(G['small_d'] / 2, quad_segs=32), *SMALL['MENU'], G['small_proud'], G['sw_top_small'], 3.0)
    for n, poly in PILLS.items():
        parts['Cap_' + n] = cap(poly, *SMALL[n], G['small_proud'], G['sw_top_small'], 2.4)
    # PSP-style D-pad keys: each its own cap on its own switch (flange 0.8 so the up key clears the L
    # trigger spring pad), engraved arrow on top. Opposite directions are filtered in firmware.
    for n, ang in (('RIGHT', 0), ('UP', 90), ('LEFT', 180), ('DOWN', 270)):
        poly = DKEYS[n]
        sx, sy = DPAD_C[0] + 9.0 * math.cos(math.radians(ang)), DPAD_C[1] + 9.0 * math.sin(math.radians(ang))
        ktop = layer_top(G['sw_top_face'], G['dpad_proud'])
        k = chamfered(poly, fl_top, ktop, 0.5)
        k = k + prism(poly.buffer(G['dpad_flange'], quad_segs=12), fl_top - G['flange_t'], fl_top)
        k = k + cyl(sx, sy, 3.0, G['sw_top_face'] + 0.06, fl_top - G['flange_t'] + 0.01, 32)
        tri = affinity.rotate(Polygon([(0, 1.1), (-1.1, -0.6), (1.1, -0.6)]), ang - 90, origin=(0, 0))
        k = k - prism(affinity.translate(tri, sx, sy), ktop - 0.4, ktop + 1)
        parts['Cap_' + n] = k
    # power plunger (enclosure.py)
    fx0, fx1 = 176 / 2 + 0.6, PWR_XI - 0.2
    sx0, sx1 = fx1 - 0.3, PWR_XW + 1.2
    pwr = prism(rrect((sx0 + sx1) / 2, G['pwr_y'], sx1 - sx0, pw - 2 * cl, 0.3), 0.2, 3.1)
    pwr = pwr + prism(rrect((fx0 + fx1) / 2, G['pwr_y'], fx1 - fx0, pw + 2.4, 0.2), -1.2, 4.2)
    parts['Power_button'] = pwr

    parts['Front_shell'] = front
    parts['Front_surround'] = surround
    parts['Front_inlay'] = inlay
    parts['Front_band'] = front_band
    parts['Back_band'] = back_band
    parts['Back_shell'] = back
    parts['Back_inlay'] = back_inlay
    return parts

def to_trimesh(m):
    import trimesh
    # drop zero-volume slivers left by coplanar faces at the split (back boss tops)
    m = mf.Manifold.compose([q for q in m.decompose() if q.volume() > 0.01])
    mesh = m.to_mesh()
    t = trimesh.Trimesh(mesh.vert_properties[:, :3], mesh.tri_verts, process=False)   # manifold output is already welded
    if not t.is_watertight:                 # zero-area slivers at coplanar faces: drop them if that closes it
        c = t.copy(); c.update_faces(c.nondegenerate_faces()); c.remove_unreferenced_vertices()
        t = c if c.is_watertight else t
    return t

if __name__ == '__main__':
    os.makedirs(OUT, exist_ok=True)
    parts = build()
    meta = {}
    for n, m in parts.items():
        assert m.status() == mf.Error.NoError, (n, m.status())
        t = to_trimesh(m)
        t.export(os.path.join(OUT, n + '.stl'))
        meta[n] = dict(volume=round(m.volume(), 1), bounds=[list(map(float, b)) for b in t.bounds], watertight=bool(t.is_watertight))
        print(f"{n:14s} vol {m.volume():9.1f} mm3  watertight {t.is_watertight}  bounds {np.round(t.bounds, 2).tolist()}")
    meta['_kin'] = dict(PIV_X=PIV_X, PIV_Y=PIV_Y, TRIG_TH=TRIG_TH)
    with open(os.path.join(OUT, 'parts_meta.pkl'), 'wb') as f:
        pickle.dump(meta, f)
