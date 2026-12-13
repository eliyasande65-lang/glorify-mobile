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

BUILDERS = {'Cube': _cube, 'Sphere': _sphere, 'Cylinder': _cylinder, 'Cone': _cone,
            'Pyramid': _pyramid, 'Torus': _torus, 'Plane': _plane}
KINDS = list(BUILDERS)
_cache = {}
def mesh_for(kind):
    if kind not in _cache: _cache[kind] = BUILDERS[kind]()
    return _cache[kind]

PALETTE = [('Emerald', (.10, .78, .50)), ('Ocean', (.10, .55, .85)), ('Teal', (.08, .70, .70)),
           ('Gold', (.95, .76, .20)), ('Ruby', (.85, .15, .25)), ('Violet', (.55, .35, .90)),
           ('Orange', (.97, .50, .12)), ('Pink', (.95, .40, .65)), ('Snow', (.93, .94, .96)),
           ('Stone', (.52, .54, .60)), ('Graphite', (.18, .19, .23)), ('Midnight', (.10, .08, .21))]

# ---------------------------------------------------------------- scene
class Obj:
    def __init__(self, kind='Cube', name=None):
        self.kind = kind; self.name = name or kind
        self.pos = [0.0, .5, 0.0]; self.rot = [0.0, 0.0, 0.0]; self.scale = [1.0, 1.0, 1.0]
        self.color = list(PALETTE[0][1]); self.metal = 0.1; self.rough = .55
        self.body = 'static'; self.player = False; self.trigger = 'auto'; self.keys = []
        self.visible = True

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

class Scene:
    def __init__(self):
        self.objects = []; self.sel = -1; self.undo_stack = []; self.redo_stack = []

    def selected(self):
        return self.objects[self.sel] if 0 <= self.sel < len(self.objects) else None

    def to_json(self):
        return json.dumps({'sel': self.sel, 'objects': [o.to_dict() for o in self.objects]})

    def load_json(self, text):
        d = json.loads(text); self.objects = [Obj.from_dict(o) for o in d.get('objects', [])]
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

    def add(self, kind, target=(0, 0, 0)):
        self.snapshot(); o = Obj(kind); n = sum(1 for x in self.objects if x.kind == kind)+1
        o.name = '%s %d' % (kind, n)
        o.pos = [round(target[0]*4)/4, 0.0, round(target[2]*4)/4]
        o.color = list(PALETTE[len(self.objects) % 4][1])
        if kind == 'Plane': o.scale = [4.0, 1.0, 4.0]; o.color = list(PALETTE[9][1])
        o.pos[1] = o.half_extents()[1]
        self.objects.append(o); self.sel = len(self.objects)-1; return o

    def duplicate(self):
        o = self.selected()
        if not o: return None
        self.snapshot(); c = Obj.from_dict(json.loads(json.dumps(o.to_dict())))
        c.name = o.name+' copy'; c.pos[0] += .5; c.pos[2] += .5; c.player = False
        self.objects.append(c); self.sel = len(self.objects)-1; return c

    def delete(self):
        if not self.selected(): return False
        self.snapshot(); del self.objects[self.sel]; self.sel = min(self.sel, len(self.objects)-1); return True

    def triangle_count(self):
        return sum(len(mesh_for(o.kind)[2]) for o in self.objects if o.visible)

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
        P, N, T = mesh_for(o.kind); W = o.world_verts(P); m = o.matrix()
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
        P, N, T = mesh_for(o.kind)
        pos = b''.join(struct.pack('<3f', *p) for p in P); nor = b''.join(struct.pack('<3f', *n) for n in N)
        idx = b''.join(struct.pack('<3H', *t) for t in T)
        mn = [min(p[i] for p in P) for i in range(3)]; mx = [max(p[i] for p in P) for i in range(3)]
        ap = add_acc(add_view(pos, 34962), 5126, len(P), 'VEC3', mn, mx)
        an = add_acc(add_view(nor, 34962), 5126, len(N), 'VEC3')
        ai = add_acc(add_view(idx, 34963), 5123, len(T)*3, 'SCALAR')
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
