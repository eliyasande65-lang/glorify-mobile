"""GLORIFY engine: pure Python (no Kivy, no numpy) so it is testable and light on Android."""
import json, math, struct

# ---------------------------------------------------------------- math
def v_add(a, b): return (a[0]+b[0], a[1]+b[1], a[2]+b[2])
def v_sub(a, b): return (a[0]-b[0], a[1]-b[1], a[2]-b[2])
def v_mul(a, s): return (a[0]*s, a[1]*s, a[2]*s)
def v_dot(a, b): return a[0]*b[0]+a[1]*b[1]+a[2]*b[2]
def v_cross(a, b): return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])
def v_len(a): return math.sqrt(v_dot(a, a))
def v_norm(a):
    l = v_len(a)
    return (a[0]/l, a[1]/l, a[2]/l) if l > 1e-9 else (0.0, 1.0, 0.0)

def q_mul(a, b):
    ax, ay, az, aw = a; bx, by, bz, bw = b
    return (aw*bx+ax*bw+ay*bz-az*by, aw*by-ax*bz+ay*bw+az*bx,
            aw*bz+ax*by-ay*bx+az*bw, aw*bw-ax*bx-ay*by-az*bz)

def q_axis(axis, deg):
    h = math.radians(deg) / 2; s = math.sin(h)
    return (axis[0]*s, axis[1]*s, axis[2]*s, math.cos(h))

def q_euler(rx, ry, rz):
    """Rotation order: R = Ry * Rx * Rz (degrees). Single source of truth for render + GLB."""
    return q_mul(q_mul(q_axis((0, 1, 0), ry), q_axis((1, 0, 0), rx)), q_axis((0, 0, 1), rz))

def q_matrix(q):
    x, y, z, w = q
    return ((1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)),
            (2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)),
            (2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)))

def m_apply(m, p):
    return (m[0][0]*p[0]+m[0][1]*p[1]+m[0][2]*p[2],
            m[1][0]*p[0]+m[1][1]*p[1]+m[1][2]*p[2],
            m[2][0]*p[0]+m[2][1]*p[1]+m[2][2]*p[2])

def q_slerp(a, b, t):
    d = sum(i*j for i, j in zip(a, b))
    if d < 0: b = tuple(-c for c in b); d = -d
    if d > 0.9995:
        r = tuple(i+(j-i)*t for i, j in zip(a, b)); l = math.sqrt(sum(c*c for c in r))
        return tuple(c/l for c in r)
    th = math.acos(d); s = math.sin(th)
    wa = math.sin((1-t)*th)/s; wb = math.sin(t*th)/s
    return tuple(i*wa+j*wb for i, j in zip(a, b))

def srgb_to_linear(c):
    return c/12.92 if c <= 0.04045 else ((c+0.055)/1.055)**2.4

# ---------------------------------------------------------------- primitives
# every mesh: (positions, normals, triangles) fitting the unit box [-.5,.5]^3, CCW outward
def _cube():
    P, N, T = [], [], []
    faces = [((0, 0, 1), (0, 1, 0), (1, 0, 0)), ((0, 0, -1), (0, 1, 0), (-1, 0, 0)),
             ((1, 0, 0), (0, 1, 0), (0, 0, -1)), ((-1, 0, 0), (0, 1, 0), (0, 0, 1)),
             ((0, 1, 0), (0, 0, -1), (1, 0, 0)), ((0, -1, 0), (0, 0, 1), (1, 0, 0))]
    for n, up, rt in faces:
        b = len(P)
        for su, sr in ((-1, -1), (-1, 1), (1, 1), (1, -1)):
            P.append(tuple(.5*n[i]+.5*su*up[i]+.5*sr*rt[i] for i in range(3))); N.append(n)
        T += [(b, b+1, b+2), (b, b+2, b+3)]
    return P, N, T

def _sphere(stacks=8, slices=14):
    P, N, T = [], [], []
    for i in range(stacks+1):
        a = math.pi*i/stacks; y = math.cos(a); r = math.sin(a)
        for j in range(slices+1):
            b = 2*math.pi*j/slices; n = (r*math.cos(b), y, -r*math.sin(b))
            P.append(v_mul(n, .5)); N.append(n)
    for i in range(stacks):
        for j in range(slices):
            a = i*(slices+1)+j; b = a+slices+1
            if i: T.append((a, b, a+1))
            if i < stacks-1: T.append((a+1, b, b+1))
    return P, N, T

def _ring(P, N, y, r, ny_slope, slices):
    s = len(P)
    for j in range(slices+1):
        b = 2*math.pi*j/slices; c, sn = math.cos(b), -math.sin(b)
        P.append((r*c, y, r*sn)); N.append(v_norm((c, ny_slope, sn)))
    return s

def _cap(P, N, T, y, ny, slices, r=.5):
    c = len(P); P.append((0, y, 0)); N.append((0, ny, 0))
    for j in range(slices+1):
        b = 2*math.pi*j/slices; P.append((r*math.cos(b), y, -r*math.sin(b))); N.append((0, ny, 0))
    for j in range(slices):
        a, b = c+1+j, c+2+j
        T.append((c, a, b) if ny > 0 else (c, b, a))

def _cylinder(slices=16):
    P, N, T = [], [], []
    lo = _ring(P, N, -.5, .5, 0, slices); hi = _ring(P, N, .5, .5, 0, slices)
    for j in range(slices): T += [(lo+j, lo+j+1, hi+j+1), (lo+j, hi+j+1, hi+j)]
    _cap(P, N, T, .5, 1, slices); _cap(P, N, T, -.5, -1, slices)
    return P, N, T

def _cone(slices=16):
    P, N, T = [], [], []
    base = _ring(P, N, -.5, .5, .5, slices)
    for j in range(slices):
        b = 2*math.pi*(j+.5)/slices; n = v_norm((math.cos(b), .5, -math.sin(b)))
        P.append((0, .5, 0)); N.append(n)
        T.append((base+j, base+j+1, len(P)-1))
    _cap(P, N, T, -.5, -1, slices)
    return P, N, T

def _pyramid():
    P, N, T = [], [], []
    c = [(-.5, -.5, .5), (.5, -.5, .5), (.5, -.5, -.5), (-.5, -.5, -.5)]; ap = (0, .5, 0)
    for i in range(4):
        a, b = c[i], c[(i+1) % 4]; n = v_norm(v_cross(v_sub(b, a), v_sub(ap, a)))
        s = len(P); P += [a, b, ap]; N += [n]*3; T.append((s, s+1, s+2))
    s = len(P); P += [c[0], c[3], c[2], c[1]]; N += [(0, -1, 0)]*4; T += [(s, s+1, s+2), (s, s+2, s+3)]
    return P, N, T

def _torus(ring=10, tube=16):
    P, N, T = [], [], []; R, r = .35, .15
    for i in range(ring+1):
        u = 2*math.pi*i/ring
        for j in range(tube+1):
            v = 2*math.pi*j/tube; cu, su, cv, sv = math.cos(u), math.sin(u), math.cos(v), math.sin(v)
            P.append(((R+r*cv)*cu, r*sv, -(R+r*cv)*su)); N.append((cv*cu, sv, -cv*su))
    for i in range(ring):
        for j in range(tube):
            a = i*(tube+1)+j; b = a+tube+1
            T += [(a, b, a+1), (a+1, b, b+1)]
    return P, N, T

def _plane(n=4):
    P, N, T = [], [], []
    for i in range(n+1):
        for j in range(n+1): P.append((-.5+j/n, 0, .5-i/n)); N.append((0, 1, 0))
    for i in range(n):
        for j in range(n):
            a = i*(n+1)+j; b = a+n+1
            T += [(a, a+1, b), (a+1, b+1, b)]
    return P, N, T

# ---- extra primitives -------------------------------------------------------
def _orient(P, N, T):
    out = []
    for t in T:
        a, b, c = P[t[0]], P[t[1]], P[t[2]]; n = v_cross(v_sub(b, a), v_sub(c, a))
        sm = v_add(v_add(N[t[0]], N[t[1]]), N[t[2]])
        out.append((t[0], t[2], t[1]) if v_dot(n, sm) < 0 else t)
    return P, N, out

def _flat(faces, center=(0, 0, 0), P=None, N=None, T=None):
    P = [] if P is None else P; N = [] if N is None else N; T = [] if T is None else T
    for f in faces:
        n = v_norm(v_cross(v_sub(f[1], f[0]), v_sub(f[2], f[0])))
        cen = (sum(p[0] for p in f)/len(f), sum(p[1] for p in f)/len(f), sum(p[2] for p in f)/len(f))
        if v_dot(n, v_sub(cen, center)) < 0: f = f[::-1]; n = v_mul(n, -1)
        b = len(P); P += list(f); N += [n]*len(f)
        for k in range(1, len(f)-1): T.append((b, b+k, b+k+1))
    return P, N, T

def _box_faces(x0, x1, y0, y1, z0, z1):
    c = [(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
    q = lambda *i: [c[k] for k in i]
    return [q(0, 1, 3, 2), q(4, 6, 7, 5), q(0, 4, 5, 1), q(2, 3, 7, 6), q(0, 2, 6, 4), q(1, 5, 7, 3)], ((x0+x1)/2, (y0+y1)/2, (z0+z1)/2)

def _revolve(strips, slices=16):
    P, N, T = [], [], []
    for strip in strips:
        base = []
        for r, y, nr, ny in strip:
            s = len(P)
            for j in range(slices+1):
                b = 2*math.pi*j/slices; c, sn = math.cos(b), -math.sin(b)
                P.append((r*c, y, r*sn)); N.append(v_norm((nr*c, ny, nr*sn)))
            base.append(s)
        for lo, hi in zip(base, base[1:]):
            for j in range(slices): T += [(lo+j, lo+j+1, hi+j+1), (lo+j, hi+j+1, hi+j)]
    return _orient(P, N, T)

def _capsule():
    r = .35; pts = []
    for k in range(5):
        a = math.radians(-90+k*22.5); pts.append((r*math.cos(a), -.15+r*math.sin(a), math.cos(a), math.sin(a)))
    for k in range(5):
        a = math.radians(k*22.5); pts.append((r*math.cos(a), .15+r*math.sin(a), math.cos(a), math.sin(a)))
    return _revolve([pts])

def _dome():
    pts = []
    for k in range(7, -1, -1):
        a = math.radians(k*90/7); r = .5*math.sin(a); y = -.5+math.cos(a)
        pts.append((r, y, 4*r, y+.5 if k else 1.0))
    return _revolve([pts, [(0, -.5, 0, -1), (.5, -.5, 0, -1)]])

def _wedge():
    A, B, C, D = (-.5, -.5, .5), (.5, -.5, .5), (.5, -.5, -.5), (-.5, -.5, -.5); E, F = (-.5, .5, -.5), (.5, .5, -.5)
    return _flat([[A, B, C, D], [D, C, F, E], [A, B, F, E], [A, D, E], [B, C, F]], (0, -.25, 0))

def _tri_prism():
    a, b, c = (-.5, -.5, .5), (.5, -.5, .5), (0, .5, .5); a2, b2, c2 = (-.5, -.5, -.5), (.5, -.5, -.5), (0, .5, -.5)
    return _flat([[a, b, c], [a2, b2, c2], [a, b, b2, a2], [a, c, c2, a2], [b, c, c2, b2]], (0, -.17, 0))

def _octahedron():
    X, Y, Z = (.5, 0, 0), (0, .5, 0), (0, 0, .5); nx, ny, nz = v_mul(X, -1), v_mul(Y, -1), v_mul(Z, -1)
    return _flat([[sx, sy, sz] for sx in (X, nx) for sy in (Y, ny) for sz in (Z, nz)])

def _hex_prism():
    ring = [(.5*math.cos(math.pi*k/3), .5*math.sin(math.pi*k/3)) for k in range(6)]
    top = [(x, .5, z) for x, z in ring]; bot = [(x, -.5, z) for x, z in ring]
    faces = [top, bot] + [[bot[k], bot[(k+1) % 6], top[(k+1) % 6], top[k]] for k in range(6)]
    return _flat(faces)

def _stairs(n=4):
    P, N, T = [], [], []
    for k in range(n):
        f, c = _box_faces(-.5, .5, -.5, -.5+(k+1)/n, .5-(k+1)/n, .5-k/n); _flat(f, c, P, N, T)
    return P, N, T

def _holed(n, hole, axis='Y', smooth=False):
    ro = .5*math.sqrt(2) if n == 4 else .5; off = math.pi/4 if n == 4 else 0.0; ri = ro*hole
    pt = lambda r, j, y: (r*math.cos(off+2*math.pi*j/n), y, -r*math.sin(off+2*math.pi*j/n))
    P, N, T = [], [], []
    def quad(vs, ns):
        b = len(P); P.extend(vs); N.extend(ns); T.extend([(b, b+1, b+2), (b, b+2, b+3)])
    for j in range(n):
        j1 = (j+1) % n
        o0b, o1b, o0t, o1t = pt(ro, j, -.5), pt(ro, j1, -.5), pt(ro, j, .5), pt(ro, j1, .5)
        i0b, i1b, i0t, i1t = pt(ri, j, -.5), pt(ri, j1, -.5), pt(ri, j, .5), pt(ri, j1, .5)
        quad([o0t, o1t, i1t, i0t], [(0, 1, 0)]*4); quad([o0b, o1b, i1b, i0b], [(0, -1, 0)]*4)
        def rad(p, s): return v_norm((p[0]*s, 0, p[2]*s))
        if smooth:
            quad([o0b, o1b, o1t, o0t], [rad(o0b, 1), rad(o1b, 1), rad(o1t, 1), rad(o0t, 1)])
            quad([i0b, i1b, i1t, i0t], [rad(i0b, -1), rad(i1b, -1), rad(i1t, -1), rad(i0t, -1)])
        else:
            mid = v_add(o0b, o1b); nn = v_norm((mid[0], 0, mid[2]))
            quad([o0b, o1b, o1t, o0t], [nn]*4); quad([i0b, i1b, i1t, i0t], [v_mul(nn, -1)]*4)
    if axis == 'X': sw = lambda p: (p[1], p[0], p[2])
    elif axis == 'Z': sw = lambda p: (p[0], p[2], p[1])
    else: sw = lambda p: p
    return _orient([sw(p) for p in P], [sw(m) for m in N], T)

HOLE_KINDS = ('Cube', 'Cylinder', 'HexPrism', 'Pipe')
LABELS = {'HexPrism': 'Hex Prism', 'TriPrism': 'Roof Prism', 'Octahedron': 'Gem'}
BUILDERS = {'Cube': _cube, 'Sphere': _sphere, 'Cylinder': _cylinder, 'Cone': _cone, 'Pyramid': _pyramid, 'Torus': _torus,
            'Plane': _plane, 'Capsule': _capsule, 'Dome': _dome, 'Wedge': _wedge, 'Stairs': _stairs, 'HexPrism': _hex_prism,
            'TriPrism': _tri_prism, 'Octahedron': _octahedron, 'Pipe': lambda: _holed(20, .7, 'Y', True)}
KINDS = list(BUILDERS)
_cache = {}; MESH_STORE = {}
def mesh_for(kind):
    if kind not in _cache: _cache[kind] = BUILDERS[kind]()
    return _cache[kind]

def mesh_for_obj(o):
    if o.mesh_id and o.mesh_id in MESH_STORE: return MESH_STORE[o.mesh_id]
    if o.hole > .02 and o.kind in HOLE_KINDS:
        axis = o.hole_axis if o.kind == 'Cube' else 'Y'; key = (o.kind, round(o.hole, 2), axis)
        if key not in _cache:
            n = {'Cube': 4, 'HexPrism': 6}.get(o.kind, 20); _cache[key] = _holed(n, key[1], axis, n > 8)
        return _cache[key]
    return mesh_for(o.kind)

PALETTE = [('Emerald', (.10, .78, .50)), ('Ocean', (.10, .55, .85)), ('Teal', (.08, .70, .70)),
           ('Gold', (.95, .76, .20)), ('Ruby', (.85, .15, .25)), ('Violet', (.55, .35, .90)),
           ('Orange', (.97, .50, .12)), ('Pink', (.95, .40, .65)), ('Snow', (.93, .94, .96)),
           ('Stone', (.52, .54, .60)), ('Graphite', (.18, .19, .23)), ('Midnight', (.10, .08, .21))]
WOOD = (.50, .32, .15); LEAF = (.16, .62, .26); LEAF2 = (.22, .72, .32)

# ---------------------------------------------------------------- scene
class Obj:
    def __init__(self, kind='Cube', name=None):
        self.kind = kind; self.name = name or kind
        self.pos = [0.0, .5, 0.0]; self.rot = [0.0, 0.0, 0.0]; self.scale = [1.0, 1.0, 1.0]
        self.color = list(PALETTE[0][1]); self.metal = 0.1; self.rough = .55
        self.body = 'static'; self.player = False; self.trigger = 'auto'; self.keys = []
        self.visible = True; self.hole = 0.0; self.hole_axis = 'Y'; self.group = ''; self.mesh_id = ''

    def to_dict(self):
        return {k: (list(v) if isinstance(v, list) else v) for k, v in self.__dict__.items()}

    @classmethod
    def from_dict(cls, d):
        o = cls(d.get('kind', 'Cube'))
        for k, v in d.items():
            if k in o.__dict__: setattr(o, k, v)
        return o

    def quat(self): return q_euler(*self.rot)
    def matrix(self): return q_matrix(self.quat())

    def half_extents(self):
        m = self.matrix(); out = []
        for i in range(3):
            out.append(sum(abs(m[i][j])*.5*abs(self.scale[j]) for j in range(3)))
        if self.kind == 'Plane': out[1] = max(out[1], .02)
        return out

    def world_verts(self, verts):
        m = self.matrix(); s = self.scale; p = self.pos; out = []
        for v in verts:
            r = m_apply(m, (v[0]*s[0], v[1]*s[1], v[2]*s[2])); out.append((r[0]+p[0], r[1]+p[1], r[2]+p[2]))
        return out

def _mesh_json(mid):
    P, N, T = MESH_STORE[mid]
    return {'P': [round(c, 4) for p in P for c in p], 'N': [round(c, 3) for n in N for c in n], 'T': [i for t in T for i in t]}

PRESETS = {
    'Tree': [('Cylinder', (0, .5, 0), (.3, 1, .3), (0, 0, 0), WOOD), ('Cone', (0, 1.5, 0), (1.5, 1.3, 1.5), (0, 0, 0), LEAF),
             ('Cone', (0, 2.2, 0), (1.1, 1.1, 1.1), (0, 0, 0), LEAF2)],
    'House': [('Cube', (0, .6, 0), (2, 1.2, 1.6), (0, 0, 0), PALETTE[8][1]), ('TriPrism', (0, 1.6, 0), (2.3, .8, 1.8), (0, 0, 0), PALETTE[4][1]),
              ('Cube', (0, .4, .82), (.45, .8, .06), (0, 0, 0), WOOD), ('Cube', (.65, .75, .82), (.35, .35, .06), (0, 0, 0), PALETTE[1][1]),
              ('Cube', (-.65, .75, .82), (.35, .35, .06), (0, 0, 0), PALETTE[1][1])],
    'Car': [('Cube', (0, .4, 0), (2, .4, .9), (0, 0, 0), PALETTE[4][1]), ('Cube', (-.15, .75, 0), (1, .35, .8), (0, 0, 0), PALETTE[1][1])] +
           [('Cylinder', (sx*.65, .25, sz*.5), (.5, .2, .5), (90, 0, 0), PALETTE[10][1]) for sx in (-1, 1) for sz in (-1, 1)],
    'Tower': [('Cylinder', (0, .75, 0), (1.2, 1.5, 1.2), (0, 0, 0), PALETTE[9][1]), ('Cylinder', (0, 1.65, 0), (1.5, .3, 1.5), (0, 0, 0), PALETTE[10][1]),
              ('Cone', (0, 2.35, 0), (1.5, 1.1, 1.5), (0, 0, 0), PALETTE[4][1])],
    'Snowman': [('Sphere', (0, .5, 0), (1, 1, 1), (0, 0, 0), PALETTE[8][1]), ('Sphere', (0, 1.3, 0), (.75, .75, .75), (0, 0, 0), PALETTE[8][1]),
                ('Sphere', (0, 1.9, 0), (.5, .5, .5), (0, 0, 0), PALETTE[8][1]), ('Cone', (0, 1.9, .3), (.1, .3, .1), (90, 0, 0), PALETTE[6][1])],
    'Table': [('Cube', (0, .9, 0), (1.6, .1, 1), (0, 0, 0), WOOD)] + [('Cube', (sx*.7, .45, sz*.4), (.1, .9, .1), (0, 0, 0), WOOD) for sx in (-1, 1) for sz in (-1, 1)],
}

_gid_counter = 0

class Scene:
    def __init__(self):
        self.objects = []; self.sel = -1; self.undo_stack = []; self.redo_stack = []

    def selected(self):
        return self.objects[self.sel] if 0 <= self.sel < len(self.objects) else None

    def members(self, o):
        if o is None: return []
        return [x for x in self.objects if x.group == o.group] if o.group else [o]

    def to_json(self, full=False):
        d = {'sel': self.sel, 'objects': [o.to_dict() for o in self.objects]}
        if full: d['meshes'] = {i: _mesh_json(i) for i in {o.mesh_id for o in self.objects if o.mesh_id} if i in MESH_STORE}
        return json.dumps(d)

    def load_json(self, text):
        d = json.loads(text)
        for k, m in d.get('meshes', {}).items():
            f = m['P']; n = m['N']
            MESH_STORE[k] = ([tuple(f[i:i+3]) for i in range(0, len(f), 3)], [tuple(n[i:i+3]) for i in range(0, len(n), 3)],
                             [tuple(m['T'][i:i+3]) for i in range(0, len(m['T']), 3)])
        self.objects = [Obj.from_dict(o) for o in d.get('objects', [])]
        self.sel = min(d.get('sel', -1), len(self.objects)-1)

    def snapshot(self):
        self.undo_stack.append(self.to_json()); self.redo_stack.clear()
        del self.undo_stack[:-60]

    def undo(self):
        if not self.undo_stack: return False
        self.redo_stack.append(self.to_json()); self.load_json(self.undo_stack.pop()); return True

    def redo(self):
        if not self.redo_stack: return False
        self.undo_stack.append(self.to_json()); self.load_json(self.redo_stack.pop()); return True

    def new_group_id(self):
        import time
        global _gid_counter
        _gid_counter += 1
        return 'g%x_%d' % (int(time.time()*1000), _gid_counter)

    def add(self, kind, target=(0, 0, 0)):
        self.snapshot(); o = Obj(kind); n = sum(1 for x in self.objects if x.kind == kind)+1
        o.name = '%s %d' % (LABELS.get(kind, kind), n)
        o.pos = [round(target[0]*4)/4, 0.0, round(target[2]*4)/4]
        o.color = list(PALETTE[len(self.objects) % 4][1])
        if kind == 'Plane': o.scale = [4.0, 1.0, 4.0]; o.color = list(PALETTE[9][1])
        if kind == 'Pipe': o.hole = .7
        o.pos[1] = o.half_extents()[1]
        self.objects.append(o); self.sel = len(self.objects)-1; return o

    def add_preset(self, name, target=(0, 0, 0)):
        self.snapshot(); gid = self.new_group_id(); first = len(self.objects); out = []
        for i, (kind, pos, scale, rot, color) in enumerate(PRESETS[name]):
            o = Obj(kind); o.name = '%s %s %d' % (name, LABELS.get(kind, kind), i+1)
            o.pos = [pos[0]+round(target[0]*4)/4, pos[1], pos[2]+round(target[2]*4)/4]; o.scale = list(scale); o.rot = list(rot)
            o.color = list(color); o.group = gid; self.objects.append(o); out.append(o)
        self.sel = first; return out

    def duplicate(self):
        o = self.selected()
        if not o: return None
        self.snapshot(); gid = self.new_group_id() if o.group else ''; out = []
        for m in self.members(o):
            c = Obj.from_dict(json.loads(json.dumps(m.to_dict())))
            c.name = m.name+' copy'; c.pos[0] += .6; c.pos[2] += .6; c.player = False; c.group = gid
            self.objects.append(c); out.append(c)
        self.sel = len(self.objects)-len(out); return out[0]

    def delete(self):
        o = self.selected()
        if not o: return False
        self.snapshot(); dead = set(id(x) for x in self.members(o))
        self.objects = [x for x in self.objects if id(x) not in dead]; self.sel = min(self.sel, len(self.objects)-1)
        self.sel = -1 if not self.objects else min(self.sel, len(self.objects)-1); return True

    def group(self, objs):
        gid = self.new_group_id()
        for o in objs: o.group = gid
        return gid

    def rotate_group(self, o, deg):
        ms = self.members(o)
        if len(ms) > 1:
            cx = sum(m.pos[0] for m in ms)/len(ms); cz = sum(m.pos[2] for m in ms)/len(ms); c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
            for m in ms:
                dx, dz = m.pos[0]-cx, m.pos[2]-cz; m.pos[0] = cx+dx*c+dz*s; m.pos[2] = cz-dx*s+dz*c; m.rot[1] += deg
        else: o.rot[1] += deg

    def triangle_count(self):
        return sum(len(mesh_for_obj(o)[2]) for o in self.objects if o.visible)

# ---------------------------------------------------------------- camera + render
class Camera:
    def __init__(self):
        self.yaw = .7; self.pitch = .45; self.dist = 7.0; self.target = [0.0, .6, 0.0]; self.fov = 50.0

    def eye(self):
        cp = math.cos(self.pitch)
        return (self.target[0]+self.dist*cp*math.sin(self.yaw), self.target[1]+self.dist*math.sin(self.pitch),
                self.target[2]+self.dist*cp*math.cos(self.yaw))

    def basis(self):
        e = self.eye(); f = v_norm(v_sub(tuple(self.target), e))
        r = v_norm(v_cross(f, (0, 1, 0))); u = v_cross(r, f); return e, r, u, f

    def focal(self, w, h): return .5*min(w, h)/math.tan(math.radians(self.fov)/2)

    def projector(self, ox, oy, w, h):
        e, r, u, f = self.basis(); fl = self.focal(w, h); cx, cy = ox+w/2, oy+h/2
        def proj(p):
            d = (p[0]-e[0], p[1]-e[1], p[2]-e[2]); z = v_dot(d, f)
            if z < .1: return None
            return (cx+fl*v_dot(d, r)/z, cy+fl*v_dot(d, u)/z, z)
        return proj

    def ground_point(self, px, py, ox, oy, w, h, y=0.0):
        """Screen point -> (x, z) on the horizontal plane at height y (None if the ray misses)."""
        e, r, u, f = self.basis(); fl = self.focal(w, h); cx, cy = ox+w/2, oy+h/2
        a, b = (px-cx)/fl, (py-cy)/fl
        d = (f[0]+r[0]*a+u[0]*b, f[1]+r[1]*a+u[1]*b, f[2]+r[2]*a+u[2]*b)
        if d[1] > -1e-4: return None
        t = (y-e[1])/d[1]
        return (e[0]+d[0]*t, e[2]+d[2]*t)

    def ground_vectors(self):
        """(right, forward) on the ground plane for screen-aligned movement."""
        r = (math.cos(self.yaw), 0, -math.sin(self.yaw)); f = (-math.sin(self.yaw), 0, -math.cos(self.yaw))
        return r, f

LIGHT = v_norm((-.45, .85, .5))

def shade(base, n, metal, rough, view_dir):
    d = max(0.0, v_dot(n, LIGHT)); amb = .30+.12*n[1]
    h = v_norm(v_add(LIGHT, view_dir)); sp = max(0.0, v_dot(n, h))**(8+(1-rough)*70)*(1-rough)*.65
    k = amb+d*(.78-.3*metal)
    return (min(1, base[0]*k+sp), min(1, base[1]*k+sp), min(1, base[2]*k+sp))

def build_triangles(scene, cam, ox, oy, w, h):
    """Painter's-algorithm triangle list: [(depth, obj_index, (x0,y0,x1,y1,x2,y2), (r,g,b))], far first."""
    proj = cam.projector(ox, oy, w, h); e = cam.eye(); out = []
    for oi, o in enumerate(scene.objects):
        if not o.visible: continue
        P, N, T = mesh_for_obj(o); W = o.world_verts(P); m = o.matrix()
        sx, sy, sz = o.scale
        S = [proj(p) for p in W]; two = o.kind == 'Plane'
        bias = 1e5 if two and abs(m[1][1]) > .7 else 0.0
        vd = v_norm(v_sub(e, tuple(o.pos)))
        isx, isy, isz = 1/(sx or 1), 1/(sy or 1), 1/(sz or 1)
        WN = [m_apply(m, (n[0]*isx, n[1]*isy, n[2]*isz)) for n in N]
        for t in T:
            a, b, c = S[t[0]], S[t[1]], S[t[2]]
            if a is None or b is None or c is None: continue
            pa, pb, pc = W[t[0]], W[t[1]], W[t[2]]
            fn = v_cross(v_sub(pb, pa), v_sub(pc, pa)); l = v_len(fn)
            if l < 1e-9: continue
            fn = (fn[0]/l, fn[1]/l, fn[2]/l)
            to_eye = v_norm(v_sub(e, pa)); facing = v_dot(fn, to_eye)
            if facing <= 0:
                if not two: continue
                fn = (-fn[0], -fn[1], -fn[2])
            # smooth-ish normal: blend face normal with transformed vertex normals
            n0, n1, n2 = WN[t[0]], WN[t[1]], WN[t[2]]
            sm = v_norm((n0[0]+n1[0]+n2[0], n0[1]+n1[1]+n2[1], n0[2]+n1[2]+n2[2]))
            if two and facing <= 0: sm = (-sm[0], -sm[1], -sm[2])
            n = v_norm(v_add(v_mul(fn, .45), v_mul(sm, .55)))
            col = shade(o.color, n, o.metal, o.rough, vd)
            out.append(((a[2]+b[2]+c[2])/3+bias, oi, (a[0], a[1], b[0], b[1], c[0], c[1]), col))
    out.sort(key=lambda r: -r[0])
    return out

def _inside(px, py, p):
    x0, y0, x1, y1, x2, y2 = p
    d = (y1-y2)*(x0-x2)+(x2-x1)*(y0-y2)
    if abs(d) < 1e-9: return False
    a = ((y1-y2)*(px-x2)+(x2-x1)*(py-y2))/d; b = ((y2-y0)*(px-x2)+(x0-x2)*(py-y2))/d
    return a >= 0 and b >= 0 and 1-a-b >= 0

def pick(tris, px, py):
    for t in reversed(tris):
        if _inside(px, py, t[2]): return t[1]
    return -1

def box_edges(o):
    hx, hy, hz = .5, .5, .5
    if o.kind == 'Plane': hy = 0
    if o.kind == 'Torus': hy = .15
    c = [(x*hx, y*hy, z*hz) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
    W = o.world_verts(c)
    pairs = [(0, 1), (2, 3), (4, 5), (6, 7), (0, 2), (1, 3), (4, 6), (5, 7), (0, 4), (1, 5), (2, 6), (3, 7)]
    return [(W[a], W[b]) for a, b in pairs]

def grid_segments(half=6):
    segs = []
    for i in range(-half, half+1):
        segs.append(((i, 0, -half), (i, 0, half), i == 0, 'z')); segs.append(((-half, 0, i), (half, 0, i), i == 0, 'x'))
    return segs

# ---------------------------------------------------------------- simulation
def sample_keys(keys, t):
    """keys: sorted [{t,pos,rot,scale}] -> (pos, rot, scale) at time t (clamped)."""
    if t <= keys[0]['t']: k = keys[0]; return list(k['pos']), list(k['rot']), list(k['scale'])
    if t >= keys[-1]['t']: k = keys[-1]; return list(k['pos']), list(k['rot']), list(k['scale'])
    for a, b in zip(keys, keys[1:]):
        if a['t'] <= t <= b['t']:
            f = (t-a['t'])/max(1e-6, b['t']-a['t'])
            lerp = lambda x, y: [i+(j-i)*f for i, j in zip(x, y)]
            return lerp(a['pos'], b['pos']), lerp(a['rot'], b['rot']), lerp(a['scale'], b['scale'])

class Simulator:
    GRAVITY = 12.0; SPEED = 3.2; JUMP = 6.5

    def __init__(self, scene):
        self.scene = scene; self.backup = scene.to_json(); self.keys_down = set(); self.time = 0.0
        self.state = {}
        for i, o in enumerate(scene.objects):
            self.state[i] = {'v': [0.0, 0.0, 0.0], 'ground': False, 'anim': 0.0 if o.trigger == 'auto' else None}

    def press(self, name, down=True):
        if down:
            if name not in self.keys_down:
                for i, o in enumerate(self.scene.objects):
                    if o.trigger == name and len(o.keys) >= 2: self.state[i]['anim'] = 0.0
            self.keys_down.add(name)
        else: self.keys_down.discard(name)

    def step(self, dt, yaw=0.0):
        dt = min(dt, 1/20); self.time += dt
        for _ in range(2): self._sub(dt/2, yaw)

    def _sub(self, dt, yaw):
        sc = self.scene; ground_vec = Camera(); ground_vec.yaw = yaw; right, fwd = ground_vec.ground_vectors()
        for i, o in enumerate(sc.objects):
            if not o.visible: continue
            st = self.state[i]; kin = False
            if len(o.keys) >= 2 and st['anim'] is not None:
                dur = o.keys[-1]['t']
                if o.trigger == 'auto': st['anim'] = (st['anim']+dt) % max(dur, 1e-3)
                else: st['anim'] = min(dur, st['anim']+dt)
                o.pos, o.rot, o.scale = sample_keys(o.keys, st['anim']); kin = True
            move = [0.0, 0.0]
            if o.player:
                mv = (('right' in self.keys_down)-('left' in self.keys_down), ('up' in self.keys_down)-('down' in self.keys_down))
                dx = right[0]*mv[0]+fwd[0]*mv[1]; dz = right[2]*mv[0]+fwd[2]*mv[1]
                l = math.hypot(dx, dz)
                if l > 0: move = [dx/l*self.SPEED, dz/l*self.SPEED]
                if mv != (0, 0): o.rot[1] = math.degrees(math.atan2(dx, dz))
            if o.body == 'dynamic' and not kin:
                v = st['v']
                if o.player: v[0], v[2] = move
                else: v[0] *= (1-2*dt); v[2] *= (1-2*dt)
                if o.player and 'jump' in self.keys_down and st['ground']: v[1] = self.JUMP
                v[1] -= self.GRAVITY*dt; st['ground'] = False
                for ax in (0, 1, 2):
                    o.pos[ax] += v[ax]*dt; self._collide(i, o, v, ax, st)
            elif o.player and not kin:
                o.pos[0] += move[0]*dt; o.pos[2] += move[1]*dt

    def _collide(self, i, o, v, ax, st):
        he = o.half_extents()
        if ax == 1 and o.pos[1]-he[1] < 0:
            o.pos[1] = he[1]; st['ground'] = True
            if v[1] < 0: v[1] = 0.0
        for j, p in enumerate(self.scene.objects):
            if j == i or not p.visible: continue
            ph = p.half_extents()
            if p.kind == 'Plane': ph[1] = max(ph[1], .05)
            ov = [he[k]+ph[k]-abs(o.pos[k]-p.pos[k]) for k in range(3)]
            if all(x > 0 for x in ov) and ov[ax] <= min(ov)+1e-9:
                sgn = 1 if o.pos[ax] >= p.pos[ax] else -1
                o.pos[ax] += sgn*ov[ax]
                if ax == 1 and sgn > 0: st['ground'] = True
                if (v[ax] < 0 and sgn > 0) or (v[ax] > 0 and sgn < 0): v[ax] = 0.0

    def stop(self):
        sel = self.scene.sel; self.scene.load_json(self.backup); self.scene.sel = sel

# ---------------------------------------------------------------- GLB export
def export_glb(scene):
    """Binary glTF 2.0. One mesh+material per object, node TRS, keyframes as an animation."""
    bin_data = bytearray(); views = []; accs = []; meshes = []; mats = []; nodes = []

    def add_view(data, target=None):
        while len(bin_data) % 4: bin_data.append(0)
        v = {'buffer': 0, 'byteOffset': len(bin_data), 'byteLength': len(data)}
        if target: v['target'] = target
        bin_data.extend(data); views.append(v); return len(views)-1

    def add_acc(view, ctype, count, atype, mn=None, mx=None):
        a = {'bufferView': view, 'componentType': ctype, 'count': count, 'type': atype}
        if mn is not None: a['min'] = mn; a['max'] = mx
        accs.append(a); return len(accs)-1

    items = [o for o in scene.objects if o.visible]
    for o in items:
        P, N, T = mesh_for_obj(o)
        pos = b''.join(struct.pack('<3f', *p) for p in P); nor = b''.join(struct.pack('<3f', *n) for n in N)
        big = len(P) > 65535; idx = b''.join(struct.pack('<3I' if big else '<3H', *t) for t in T)
        mn = [min(p[i] for p in P) for i in range(3)]; mx = [max(p[i] for p in P) for i in range(3)]
        ap = add_acc(add_view(pos, 34962), 5126, len(P), 'VEC3', mn, mx)
        an = add_acc(add_view(nor, 34962), 5126, len(N), 'VEC3')
        ai = add_acc(add_view(idx, 34963), 5125 if big else 5123, len(T)*3, 'SCALAR')
        mats.append({'name': o.name+' material', 'doubleSided': o.kind == 'Plane',
                     'pbrMetallicRoughness': {'baseColorFactor': [srgb_to_linear(c) for c in o.color]+[1.0],
                                              'metallicFactor': float(o.metal), 'roughnessFactor': float(o.rough)}})
        meshes.append({'name': o.name, 'primitives': [{'attributes': {'POSITION': ap, 'NORMAL': an}, 'indices': ai, 'material': len(mats)-1}]})
        q = o.quat()
        nodes.append({'name': o.name, 'mesh': len(meshes)-1, 'translation': [float(c) for c in o.pos],
                      'rotation': [float(c) for c in q], 'scale': [float(c) for c in o.scale],
                      'extras': {'glorify': {'body': o.body, 'player': o.player, 'trigger': o.trigger}}})
    anims = {'name': 'GLORIFY', 'samplers': [], 'channels': []}
    for ni, o in enumerate([o for o in items]):
        if len(o.keys) < 2: continue
        ks = sorted(o.keys, key=lambda k: k['t'])
        tin = add_acc(add_view(b''.join(struct.pack('<f', k['t']) for k in ks)), 5126, len(ks), 'SCALAR', [ks[0]['t']], [ks[-1]['t']])
        outs = {'translation': [k['pos'] for k in ks], 'scale': [k['scale'] for k in ks],
                'rotation': [q_euler(*k['rot']) for k in ks]}
        for path, vals in outs.items():
            n = 4 if path == 'rotation' else 3
            acc = add_acc(add_view(b''.join(struct.pack('<%df' % n, *v) for v in vals)), 5126, len(vals), 'VEC%d' % n)
            anims['samplers'].append({'input': tin, 'output': acc, 'interpolation': 'LINEAR'})
            anims['channels'].append({'sampler': len(anims['samplers'])-1, 'target': {'node': ni, 'path': path}})
    doc = {'asset': {'version': '2.0', 'generator': 'GLORIFY Mobile'}, 'scene': 0,
           'scenes': [{'nodes': list(range(len(nodes)))}], 'nodes': nodes, 'meshes': meshes, 'materials': mats,
           'accessors': accs, 'bufferViews': views, 'buffers': [{'byteLength': len(bin_data)}]}
    if anims['channels']: doc['animations'] = [anims]
    if not nodes: doc.pop('buffers'); doc.pop('bufferViews'); doc.pop('accessors')
    js = json.dumps(doc, separators=(',', ':')).encode()
    js += b' '*((4-len(js) % 4) % 4)
    while len(bin_data) % 4: bin_data.append(0)
    body = struct.pack('<II', len(js), 0x4E4F534A)+js
    if nodes: body += struct.pack('<II', len(bin_data), 0x004E4942)+bytes(bin_data)
    return struct.pack('<III', 0x46546C67, 2, 12+len(body))+body


# ---------------------------------------------------------------- GLB import
def _m4_mul(a, b): return [[sum(a[i][k]*b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]

def _node_m4(n):
    if 'matrix' in n:
        m = n['matrix']; return [[m[c*4+r] for c in range(4)] for r in range(4)]
    t = n.get('translation', [0, 0, 0]); q = n.get('rotation', [0, 0, 0, 1]); sc = n.get('scale', [1, 1, 1])
    R = q_matrix(tuple(q))
    return [[R[i][0]*sc[0], R[i][1]*sc[1], R[i][2]*sc[2], t[i]] for i in range(3)] + [[0, 0, 0, 1]]

def linear_to_srgb(c): return 12.92*c if c <= .0031308 else 1.055*(max(c, 0)**(1/2.4))-.055

def import_glb(data, max_tris=6000, max_parts=40):
    """Parse a binary glTF into Obj parts (kind 'Mesh'). Transforms are baked into the vertices."""
    import time as _t
    if data[:4] != b'glTF': raise ValueError('Not a GLB file')
    off = 12; js = None; binc = b''
    while off+8 <= len(data):
        ln, ty = struct.unpack('<II', data[off:off+8]); ch = data[off+8:off+8+ln]; off += 8+ln
        if ty == 0x4E4F534A: js = json.loads(ch.decode('utf8'))
        elif ty == 0x004E4942: binc = ch
    if js is None or 'meshes' not in js: raise ValueError('No meshes in file')
    fmts = {5126: 'f', 5123: 'H', 5125: 'I', 5121: 'B', 5120: 'b', 5122: 'h'}; comps = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}
    def read(ai):
        a = js['accessors'][ai]; nc = comps[a['type']]; f = fmts[a['componentType']]; size = struct.calcsize(f)
        if 'bufferView' not in a: return [(0,)*nc]*a['count']
        bv = js['bufferViews'][a['bufferView']]; stride = bv.get('byteStride') or size*nc
        base = bv.get('byteOffset', 0)+a.get('byteOffset', 0)
        return [struct.unpack_from('<%d%s' % (nc, f), binc, base+i*stride) for i in range(a['count'])]
    nodes = js.get('nodes', []); roots = js['scenes'][js.get('scene', 0)]['nodes'] if js.get('scenes') else list(range(len(nodes)))
    parts = []
    def walk(i, parent):
        n = nodes[i]; m = _m4_mul(parent, _node_m4(n))
        if 'mesh' in n:
            for prim in js['meshes'][n['mesh']]['primitives']:
                if prim.get('mode', 4) != 4 or 'POSITION' not in prim['attributes']: continue
                parts.append((n.get('name') or js['meshes'][n['mesh']].get('name') or 'Part', m, prim))
        for c in n.get('children', []): walk(c, m)
    ident = [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]
    for r in roots: walk(r, ident)
    if not parts: raise ValueError('No triangle meshes found')
    objs = []; total = 0
    for name, m, prim in parts[:max_parts]:
        pos = read(prim['attributes']['POSITION'])
        W = [(m[0][0]*p[0]+m[0][1]*p[1]+m[0][2]*p[2]+m[0][3], m[1][0]*p[0]+m[1][1]*p[1]+m[1][2]*p[2]+m[1][3], m[2][0]*p[0]+m[2][1]*p[1]+m[2][2]*p[2]+m[2][3]) for p in pos]
        idx = [i[0] for i in read(prim['indices'])] if 'indices' in prim else list(range(len(W)))
        T = [tuple(idx[i:i+3]) for i in range(0, len(idx)-2, 3)]; total += len(T)
        if total > max_tris: raise ValueError('Model has too many triangles for a phone (limit %d)' % max_tris)
        mn = [min(p[i] for p in W) for i in range(3)]; mx = [max(p[i] for p in W) for i in range(3)]
        size = max(mx[i]-mn[i] for i in range(3)) or 1.0; ctr = [(mn[i]+mx[i])/2 for i in range(3)]
        P = [((p[0]-ctr[0])/size, (p[1]-ctr[1])/size, (p[2]-ctr[2])/size) for p in W]
        if 'NORMAL' in prim['attributes']:
            N = [v_norm((m[0][0]*q[0]+m[0][1]*q[1]+m[0][2]*q[2], m[1][0]*q[0]+m[1][1]*q[1]+m[1][2]*q[2], m[2][0]*q[0]+m[2][1]*q[1]+m[2][2]*q[2])) for q in read(prim['attributes']['NORMAL'])]
        else:
            acc = [(0.0, 0.0, 0.0)]*len(P)
            for t in T:
                fn = v_cross(v_sub(P[t[1]], P[t[0]]), v_sub(P[t[2]], P[t[0]]))
                for k in t: acc[k] = v_add(acc[k], fn)
            N = [v_norm(a) for a in acc]
        mid = 'imp%x%d' % (int(_t.time()*1000), len(objs)); MESH_STORE[mid] = (P, N, T)
        o = Obj('Mesh'); o.name = name; o.mesh_id = mid; o.pos = list(ctr); o.scale = [size]*3
        mat = js.get('materials', [{}])[prim['material']] if 'material' in prim and js.get('materials') else {}
        pbr = mat.get('pbrMetallicRoughness', {}); bc = pbr.get('baseColorFactor', [.7, .7, .75, 1])
        o.color = [min(1, linear_to_srgb(c)) for c in bc[:3]]; o.metal = float(pbr.get('metallicFactor', .1)); o.rough = float(pbr.get('roughnessFactor', .6))
        objs.append(o)
    if len(parts) > max_parts: objs[0].name += ' (+%d parts skipped)' % (len(parts)-max_parts)
    return objs

# ---------------------------------------------------------------- assisted design
def _supported(scene, o):
    """True if another object's top is right under o (stacked / resting on something)."""
    he = o.half_extents(); bottom = o.pos[1]-he[1]
    for p in scene.objects:
        if p is o or not p.visible: continue
        ph = p.half_extents()
        if abs(p.pos[1]+ph[1]-bottom) < .12 and abs(o.pos[0]-p.pos[0]) < he[0]+ph[0] and abs(o.pos[2]-p.pos[2]) < he[2]+ph[2]: return True
    return False

def _floaters(scene):
    return [o for o in scene.objects if o.visible and o.kind != 'Plane' and not o.group and not o.keys and o.body != 'dynamic'
            and o.pos[1]-o.half_extents()[1] > .05 and not _supported(scene, o)]

def assist(scene):
    """Return [(message, fix_id or None)] design suggestions."""
    objs = scene.objects; tips = []
    if not objs: return [('The scene is empty. Add a shape or a preset (Tree, House, Car) from the Shapes tab.', None)]
    floating = _floaters(scene)
    sunk = [o for o in objs if o.kind != 'Plane' and o.pos[1]+o.half_extents()[1] < .05]
    if floating: tips.append(('%d object(s) float above the ground (e.g. %s). Drop them to the floor?' % (len(floating), floating[0].name), 'drop'))
    if sunk: tips.append(('%d object(s) are below the ground (e.g. %s).' % (len(sunk), sunk[0].name), 'lift'))
    seen = {}; dup = 0
    for o in objs:
        k = (o.kind, tuple(round(c, 2) for c in o.pos), tuple(round(c, 2) for c in o.scale), o.mesh_id)
        if k in seen: dup += 1
        seen[k] = 1
    if dup: tips.append(('%d object(s) sit exactly on top of an identical one. Remove the duplicates?' % dup, 'dedupe'))
    if any(o.body == 'dynamic' for o in objs) and not any(o.player for o in objs): tips.append(('There are moving bodies but no Player. Make the first dynamic body the player?', 'player'))
    if not any(o.player for o in objs): tips.append(('No Player set. Choose one in Sim > Player so the D-pad controls it.', None))
    tiny = [o for o in objs if max(o.scale) < .1]
    if tiny: tips.append(('%s is very small (under 0.1) and hard to touch.' % tiny[0].name, None))
    if scene.triangle_count() > 2500: tips.append(('The scene has %d triangles; phones may slow down above about 2500.' % scene.triangle_count(), None))
    names = [o.name for o in objs]
    if len(set(names)) != len(names): tips.append(('Some objects share a name. Rename duplicates so exports are clear?', 'rename'))
    if not tips: tips.append(('Looks good: no problems found.', None))
    return tips

def apply_assist(scene):
    """Apply every automatic fix; returns the number of changes."""
    n = 0
    for o in list(_floaters(scene)) + [o for o in scene.objects if o.kind != 'Plane' and not o.group and not o.keys and o.pos[1]+o.half_extents()[1] < .05]:
        o.pos[1] = o.half_extents()[1]; n += 1
    seen = set(); keep = []
    for o in scene.objects:
        k = (o.kind, tuple(round(c, 2) for c in o.pos), tuple(round(c, 2) for c in o.scale), o.mesh_id)
        if k in seen: n += 1; continue
        seen.add(k); keep.append(o)
    scene.objects = keep; scene.sel = min(scene.sel, len(keep)-1)
    if not any(o.player for o in keep):
        d = next((o for o in keep if o.body == 'dynamic'), None)
        if d: d.player = True; n += 1
    count = {}
    for o in keep:
        count[o.name] = count.get(o.name, 0)+1
    used = {}
    for o in keep:
        if count[o.name] > 1:
            used[o.name] = used.get(o.name, 0)+1
            if used[o.name] > 1: o.name = '%s %d' % (o.name, used[o.name]); n += 1
    return n
