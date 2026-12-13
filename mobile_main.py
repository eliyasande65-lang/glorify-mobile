"""GLORIFY Mobile - 3D model studio + game simulator for Android (Kivy)."""
import json, math, os, time
from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.core.text import LabelBase
from kivy.graphics import Color, Rectangle, RoundedRectangle, Line, Mesh, Triangle, InstructionGroup
from kivy.graphics.texture import Texture
from kivy.metrics import dp
from kivy.properties import StringProperty, BooleanProperty, ListProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.stencilview import StencilView
from kivy.uix.widget import Widget
from kivy.animation import Animation
from kivy.utils import platform

import engine as E

HERE = os.path.dirname(os.path.abspath(__file__))
def asset(n): return os.path.join(HERE, 'assets', n)

BG = (.102, .082, .208, 1)          # #1a1535
PANEL = (.135, .112, .27, 1)
HEAD = (.055, .045, .13, 1)
WHITE = (.94, .96, 1, 1); DARK = (.03, .06, .10, 1); DIM = (.62, .67, .88, 1)
GREEN = (.18, .85, .55); R = 12

VARIANTS = {'tool': (.27, .31, .60), 'tab': (.21, .23, .48), 'green': (.14, .75, .48),
            'teal': (.08, .63, .75), 'danger': (.87, .28, .35)}
ACTIVE_FACE = (.20, .88, .58)

_tex = {}
def gradient(name, stops):
    """Vertical gradient texture, stops listed bottom -> top as RGBA bytes."""
    if name not in _tex:
        t = Texture.create(size=(1, len(stops)), colorfmt='rgba')
        t.blit_buffer(b''.join(bytes(s) for s in stops), colorfmt='rgba', bufferfmt='ubyte')
        t.mag_filter = 'linear'; t.min_filter = 'linear'; t.wrap = 'clamp_to_edge'; _tex[name] = t
    return _tex[name]

def face_gradient(): return gradient('face', [(168, 168, 178, 255), (205, 205, 212, 255), (240, 240, 246, 255), (255, 255, 255, 255)])
def sky_gradient(): return gradient('sky', [(14, 11, 36, 255), (26, 21, 58, 255), (46, 38, 98, 255)])

# ------------------------------------------------------------------ raised 3D button
class RaisedButton(ButtonBehavior, Widget):
    text = StringProperty(''); variant = StringProperty('tool'); active = BooleanProperty(False)
    tint = ListProperty([]); font_size = StringProperty('12sp')

    def __init__(self, text='', variant='tool', **kw):
        kw.setdefault('size_hint_y', None); kw.setdefault('height', dp(46))
        super().__init__(**kw)
        self.variant = variant; self.text = text
        r = dp(R)
        with self.canvas.before:
            Color(0, 0, 0, .42); self._sh = RoundedRectangle(radius=[r])
            self._ce = Color(); self._ed = RoundedRectangle(radius=[r])
            self._cf = Color(); self._fc = RoundedRectangle(radius=[r], texture=face_gradient())
            Color(1, 1, 1, .34); self._hl = Line(rounded_rectangle=(0, 0, 10, 10, r), width=dp(1))
        self._lbl = Label(text=text, bold=True, font_size=self.font_size, halign='center', valign='middle')
        self.add_widget(self._lbl)
        self.bind(pos=self._paint, size=self._paint, state=self._paint, variant=self._paint, active=self._paint,
                  tint=self._paint, text=self._paint, disabled=self._paint, font_size=self._paint)
        self._paint()

    def _paint(self, *_):
        x, y = self.pos; w, h = self.size; down = self.state == 'down'
        up_lip, dn_lip = dp(5.5), dp(1.5); hf = max(1, h-up_lip); fy = y+(dn_lip if down else up_lip)
        self._sh.pos = (x+dp(1), y-(dp(1) if down else dp(3.5))); self._sh.size = (w-dp(2), hf+dn_lip)
        self._ed.pos = (x, y); self._ed.size = (w, hf+dn_lip)
        self._fc.pos = (x, fy); self._fc.size = (w, hf)
        self._hl.rounded_rectangle = (x+dp(1), fy+dp(1), w-dp(2), hf-dp(2), dp(R))
        base = tuple(self.tint[:3]) if self.tint else VARIANTS.get(self.variant, VARIANTS['tool'])
        if self.active: base = ACTIVE_FACE
        k = .86 if down else 1.0
        if self.disabled: k *= .55
        self._cf.rgba = (min(1, base[0]*k), min(1, base[1]*k), min(1, base[2]*k), 1)
        self._ce.rgba = (base[0]*.40*k, base[1]*.40*k, base[2]*.40*k, 1)
        lum = .3*base[0]+.59*base[1]+.11*base[2]
        l = self._lbl; l.text = self.text; l.font_size = self.font_size
        l.color = DARK if lum > .5 else WHITE
        l.pos = (x, fy); l.size = (w, hf); l.text_size = (w-dp(6), hf)

class Card(BoxLayout):
    def __init__(self, color=PANEL, radius=14, **kw):
        super().__init__(**kw)
        with self.canvas.before:
            Color(*color); self._r = RoundedRectangle(radius=[dp(radius)])
            Color(1, 1, 1, .06); self._l = Line(rounded_rectangle=(0, 0, 1, 1, dp(radius)), width=dp(1))
        self._rad = dp(radius); self.bind(pos=self._u, size=self._u)
    def _u(self, *_):
        self._r.pos = self.pos; self._r.size = self.size
        self._l.rounded_rectangle = (self.x, self.y, self.width, self.height, self._rad)

def lbl(text='', size='12sp', color=WHITE, h=None, bold=False, halign='center'):
    l = Label(text=text, font_size=size, color=color, bold=bold, halign=halign, valign='middle', markup=True)
    if h: l.size_hint_y = None; l.height = dp(h)
    l.bind(size=lambda w, s: setattr(w, 'text_size', (s[0], s[1])))
    return l

# ------------------------------------------------------------------ 3D viewport
class View3D(StencilView):
    def __init__(self, app, **kw):
        super().__init__(**kw)
        self.app = app; self.cam = E.Camera(); self.mode = 'orbit'; self.wire = False; self.show_grid = True
        self.snap = True; self.touches = {}; self.dirty = True; self.pool = []; self.frames = 0
        with self.canvas.before:
            Color(1, 1, 1, 1); self._bg = Rectangle(texture=sky_gradient())
        self.tri_group = InstructionGroup(); self.line_group = InstructionGroup()
        self.canvas.add(self.line_group); self.canvas.add(self.tri_group)
        self.top_group = InstructionGroup(); self.canvas.add(self.top_group)
        self.bind(pos=self._resize, size=self._resize)

    def _resize(self, *_):
        self._bg.pos = self.pos; self._bg.size = self.size; self.dirty = True

    # ---- drawing
    def redraw(self):
        self.dirty = False; sc = self.app.scene; cam = self.cam
        ox, oy, w, h = self.x, self.y, self.width, self.height
        if w < 10 or h < 10: return
        proj = cam.projector(ox, oy, w, h)
        # floor grid + axes
        g = self.line_group; g.clear()
        if self.show_grid:
            verts = []; idx = []; axes = []
            for a, b, is_axis, kind in E.grid_segments(6):
                pa, pb = proj(a), proj(b)
                if not pa or not pb: continue
                if is_axis: axes.append((kind, pa, pb)); continue
                i = len(verts)//4; verts += [pa[0], pa[1], 0, 0, pb[0], pb[1], 0, 0]; idx += [i, i+1]
            g.add(Color(.55, .6, 1, .22))
            if idx: g.add(Mesh(vertices=verts, indices=idx, mode='lines'))
            for kind, pa, pb in axes:
                g.add(Color(*((.95, .35, .4, .8) if kind == 'x' else (.35, .5, 1, .8))))
                g.add(Line(points=[pa[0], pa[1], pb[0], pb[1]], width=dp(1.1)))
            o, up = proj((0, 0, 0)), proj((0, 1.2, 0))
            if o and up:
                g.add(Color(.3, .95, .6, .9)); g.add(Line(points=[o[0], o[1], up[0], up[1]], width=dp(1.2)))
        # triangles
        tris = E.build_triangles(sc, cam, ox, oy, w, h); self.last_tris = tris
        pool = self.pool; n = len(tris)
        while len(pool) < n:
            c = Color(0, 0, 0, 1); t = Triangle(points=(0, 0, 0, 0, 0, 0)); self.tri_group.add(c); self.tri_group.add(t); pool.append((c, t))
        for (c, t), tr in zip(pool, tris):
            c.rgb = tr[3]; t.points = tr[2]
        for c, t in pool[n:]: t.points = (0, 0, 0, 0, 0, 0)
        if len(pool) - n > 200:
            for c, t in pool[n+60:]: self.tri_group.remove(c); self.tri_group.remove(t)
            del pool[n+60:]
        # overlays: wireframe + selection box
        tg = self.top_group; tg.clear()
        if self.wire and tris:
            verts = []; idx = []
            for tr in tris:
                p = tr[2]; i = len(verts)//4
                verts += [p[0], p[1], 0, 0, p[2], p[3], 0, 0, p[4], p[5], 0, 0]; idx += [i, i+1, i+1, i+2, i+2, i]
            tg.add(Color(0, 0, 0, .55)); tg.add(Mesh(vertices=verts, indices=idx[:65000], mode='lines'))
        o = sc.selected()
        if o and o.visible:
            verts = []; idx = []
            for a, b in E.box_edges(o):
                pa, pb = proj(a), proj(b)
                if not pa or not pb: continue
                i = len(verts)//4; verts += [pa[0], pa[1], 0, 0, pb[0], pb[1], 0, 0]; idx += [i, i+1]
            if idx: tg.add(Color(*GREEN, 1)); tg.add(Mesh(vertices=verts, indices=idx, mode='lines'))
        self.frames += 1

    # ---- input
    def on_touch_down(self, t):
        if not self.collide_point(*t.pos): return super().on_touch_down(t)
        if getattr(t, 'button', '') in ('scrollup', 'scrolldown'):
            self.cam.dist = max(1.5, min(40, self.cam.dist*(.88 if t.button == 'scrollup' else 1.14))); self.dirty = True; return True
        t.grab(self)
        self.touches[t.uid] = {'start': t.pos, 'pos': t.pos, 'moved': 0, 'time': time.time(), 'edited': False}
        return True

    def on_touch_move(self, t):
        info = self.touches.get(t.uid)
        if t.grab_current is not self or not info: return super().on_touch_move(t)
        dx, dy = t.pos[0]-info['pos'][0], t.pos[1]-info['pos'][1]; info['moved'] += abs(dx)+abs(dy)
        if len(self.touches) >= 2:
            others = [i for u, i in self.touches.items() if u != t.uid]
            if others:
                o = others[0]['pos']; d0 = math.hypot(info['pos'][0]-o[0], info['pos'][1]-o[1])
                d1 = math.hypot(t.pos[0]-o[0], t.pos[1]-o[1])
                if d0 > 5 and d1 > 5: self.cam.dist = max(1.5, min(40, self.cam.dist*d0/d1))
                self._pan(dx/2, dy/2)
        else: self._drag(dx, dy, info)
        info['pos'] = t.pos; self.dirty = True; return True

    def on_touch_up(self, t):
        if t.grab_current is not self: return super().on_touch_up(t)
        t.ungrab(self); info = self.touches.pop(t.uid, None)
        if info and not self.touches:
            if info['moved'] < dp(10) and time.time()-info['time'] < .5 and len(self.touches) == 0 and not info.get('multi'):
                self.app.tap_select(t.pos)
            elif info['edited']: self.app.finish_drag()
        return True

    def _pan(self, dx, dy):
        e, r, u, f = self.cam.basis(); k = self.cam.dist/self.cam.focal(self.width, self.height)
        for i in range(3): self.cam.target[i] -= (r[i]*dx+u[i]*dy)*k
        self.cam.target[1] = max(-1, self.cam.target[1])

    def _drag(self, dx, dy, info):
        app = self.app; o = app.scene.selected(); mode = self.mode
        if app.sim or mode == 'orbit' or not o:
            self.cam.yaw -= dx*.009; self.cam.pitch = max(-.2, min(1.5, self.cam.pitch+dy*.009)); return
        if info['moved'] < dp(6): return
        if not info['edited']: app.scene.snapshot(); info['edited'] = True
        e = self.cam.eye(); depth = math.dist(e, o.pos); k = depth/self.cam.focal(self.width, self.height)
        if mode == 'move':
            r, f = self.cam.ground_vectors(); o.pos[0] += (r[0]*dx+f[0]*dy)*k; o.pos[2] += (r[2]*dx+f[2]*dy)*k
        elif mode == 'lift': o.pos[1] += dy*k
        elif mode == 'spin': o.rot[1] += dx*.7; o.rot[0] -= dy*.7
        elif mode == 'size':
            s = math.exp(dy*.006)
            o.scale = [max(.05, min(30, c*s)) for c in o.scale]

# ------------------------------------------------------------------ app
class GlorifyApp(App):
    title = 'GLORIFY'

    def build(self):
        self.icon = asset('icon.png'); Window.clearcolor = BG
        if platform not in ('android', 'ios'): Window.size = (400, 820)
        self.scene = E.Scene(); self.sim = None; self.tab = 'shapes'; self.refs = {}; self.key_time = 1.0
        self._save_ev = None
        if not self.load_autosave(): self.demo_scene()
        root = BoxLayout(orientation='vertical', padding=(dp(8), dp(6), dp(8), dp(8)), spacing=dp(7))
        # header
        head = Card(color=HEAD, size_hint_y=None, height=dp(58), padding=(dp(8), dp(5)), spacing=dp(8))
        head.add_widget(Image(source=asset('logo.png'), size_hint=(None, 1), width=dp(44)))
        tbox = BoxLayout(orientation='vertical')
        tbox.add_widget(lbl('[b]GLORIFY[/b]  [color=2dd98c]MOBILE[/color]', '18sp', halign='left'))
        self.status = lbl('', '10sp', DIM, halign='left'); tbox.add_widget(self.status); head.add_widget(tbox)
        b = RaisedButton('Undo', 'tab', size_hint=(None, 1), width=dp(58), font_size='11sp'); b.bind(on_release=lambda *_: self.do_undo()); head.add_widget(b)
        self.play_btn = RaisedButton('Play', 'green', size_hint=(None, 1), width=dp(58), font_size='11sp')
        self.play_btn.bind(on_release=lambda *_: self.toggle_play()); head.add_widget(self.play_btn)
        root.add_widget(head)
        # stage
        self.stage = FloatLayout(); self.view = View3D(self, size_hint=(1, 1), pos_hint={'x': 0, 'y': 0}); self.stage.add_widget(self.view)
        self.toast_lbl = Label(text='', size_hint=(None, None), opacity=0, font_size='12sp', color=WHITE, halign='center',
                               valign='middle', pos_hint={'center_x': .5, 'top': .97}, padding=(dp(12), dp(6)))
        self.toast_lbl.bind(texture_size=lambda w, s: setattr(w, 'size', (min(Window.width-dp(30), s[0]+dp(24)), s[1]+dp(14))))
        with self.toast_lbl.canvas.before:
            Color(0, 0, 0, .72); self._toast_bg = RoundedRectangle(radius=[dp(10)])
        self.toast_lbl.bind(pos=lambda w, p: setattr(self._toast_bg, 'pos', p), size=lambda w, s: setattr(self._toast_bg, 'size', s))
        self.build_play_overlay(); self.stage.add_widget(self.toast_lbl)
        root.add_widget(self.stage)
        # mode bar
        mode = GridLayout(cols=5, size_hint_y=None, height=dp(46), spacing=dp(6)); self.mode_btns = {}
        for key, text in (('orbit', 'Orbit'), ('move', 'Move'), ('lift', 'Lift'), ('spin', 'Spin'), ('size', 'Size')):
            b = RaisedButton(text, 'tool', font_size='11sp'); b.bind(on_release=lambda _, k=key: self.set_mode(k))
            mode.add_widget(b); self.mode_btns[key] = b
        root.add_widget(mode)
        # tool panel
        self.panel_card = Card(size_hint_y=None, height=self.panel_height(), padding=dp(2))
        self.panel_holder = BoxLayout(); self.panel_card.add_widget(self.panel_holder); root.add_widget(self.panel_card)
        # tabs
        tabs = GridLayout(cols=6, size_hint_y=None, height=dp(48), spacing=dp(5)); self.tab_btns = {}
        for key, text in (('shapes', 'Shapes'), ('xform', 'Xform'), ('edit', 'Edit'), ('look', 'Look'), ('sim', 'Sim'), ('file', 'File')):
            b = RaisedButton(text, 'tab', font_size='11sp'); b.bind(on_release=lambda _, k=key: self.show_tab(k))
            tabs.add_widget(b); self.tab_btns[key] = b
        root.add_widget(tabs)
        Window.bind(on_resize=lambda *_: setattr(self.panel_card, 'height', self.panel_height()))
        self.set_mode('orbit'); self.show_tab('shapes'); self.refresh()
        Clock.schedule_interval(self.tick, 1/30)
        return root

    def panel_height(self): return max(dp(176), min(dp(250), Window.height*.27))

    # ---- frame loop
    def tick(self, dt):
        v = self.view
        if self.sim:
            self.sim.step(dt, v.cam.yaw); v.dirty = True
            p = next((o for o in self.scene.objects if o.player), None)
            if p:
                for i in range(3): v.cam.target[i] += (p.pos[i]-v.cam.target[i])*min(1, dt*4)
        if v.dirty: v.redraw()
        if int(time.time()*2) != getattr(self, '_st', None): self._st = int(time.time()*2); self.update_status()

    def update_status(self):
        o = self.scene.selected(); sc = self.scene
        txt = '%d objects  |  %d tris' % (len(sc.objects), sc.triangle_count())
        if self.sim: txt = 'PLAYING  |  ' + txt
        elif o: txt = o.name + '  |  ' + txt
        self.status.text = txt

    # ---- helpers
    def toast(self, text, secs=2.2):
        l = self.toast_lbl; l.text = text; l.text_size = (Window.width-dp(60), None); Animation.cancel_all(l)
        l.opacity = 1; Animation(opacity=0, duration=.5, t='in_quad').start(l) if False else None
        Clock.unschedule(self._fade); Clock.schedule_once(self._fade, secs)

    def _fade(self, *_): Animation(opacity=0, duration=.4).start(self.toast_lbl)

    def guard(self):
        if self.sim: self.toast('Stop the simulation to edit'); return True
        return False

    def dirty(self): self.view.dirty = True

    def refresh(self):
        self.view.dirty = True; self.update_status()
        for fn in list(self.refs.values()): fn()
        self.schedule_save()

    def schedule_save(self):
        if self._save_ev: self._save_ev.cancel()
        self._save_ev = Clock.schedule_once(lambda *_: self.autosave(), 1.5)

    def save_path(self, name='scene.json'): return os.path.join(self.user_data_dir, name)

    def autosave(self):
        if self.sim: return
        try:
            with open(self.save_path(), 'w') as f: f.write(self.scene.to_json())
        except Exception: pass

    def load_autosave(self):
        try:
            with open(self.save_path()) as f: self.scene.load_json(f.read())
            return len(self.scene.objects) > 0
        except Exception: return False

    def on_pause(self): self.autosave(); return True
    def on_stop(self): self.autosave()

    def demo_scene(self):
        sc = self.scene; sc.objects = []
        f = sc.add('Plane'); f.name = 'Ground'; f.scale = [10, 1, 10]; f.color = [.20, .18, .40]; f.rough = .9; f.metal = 0
        c = sc.add('Cube'); c.name = 'Block'; c.pos = [-1.6, .5, 0]; c.rot[1] = 20; c.color = list(E.PALETTE[0][1])
        p = sc.add('Sphere'); p.name = 'Player'; p.pos = [1.2, .5, .8]; p.color = list(E.PALETTE[3][1]); p.body = 'dynamic'; p.player = True
        p.metal = .35; p.rough = .3
        k = sc.add('Cone'); k.name = 'Spike'; k.pos = [0, .5, -2]; k.color = list(E.PALETTE[4][1])
        t = sc.add('Torus'); t.name = 'Ring'; t.pos = [2.2, 1.4, -1.5]; t.scale = [1.3, 1.3, 1.3]; t.color = list(E.PALETTE[5][1])
        t.keys = [{'t': 0, 'pos': list(t.pos), 'rot': [90, 0, 0], 'scale': list(t.scale)},
                  {'t': 2, 'pos': [2.2, 2.0, -1.5], 'rot': [90, 180, 0], 'scale': list(t.scale)},
                  {'t': 4, 'pos': list(t.pos), 'rot': [90, 360, 0], 'scale': list(t.scale)}]
        y = sc.add('Cylinder'); y.name = 'Lift pad'; y.pos = [-2.2, .15, 2.2]; y.scale = [1.4, .3, 1.4]; y.color = list(E.PALETTE[2][1])
        sc.undo_stack.clear(); sc.redo_stack.clear(); sc.sel = 2

    # ---- mode / selection
    def set_mode(self, m):
        self.view.mode = m
        for k, b in self.mode_btns.items(): b.active = (k == m)
        self.toast({'orbit': 'Orbit: drag to look around, pinch to zoom', 'move': 'Move: drag to slide the selected object',
                    'lift': 'Lift: drag up/down to raise the object', 'spin': 'Spin: drag to rotate the object',
                    'size': 'Size: drag up/down to scale the object'}[m], 1.6)

    def tap_select(self, pos):
        if self.sim: return
        tris = getattr(self.view, 'last_tris', [])
        self.scene.sel = E.pick(tris, pos[0], pos[1]); self.refresh()

    def finish_drag(self):
        o = self.scene.selected()
        if o and self.view.snap:
            if self.view.mode in ('move', 'lift'): o.pos = [round(c*4)/4 for c in o.pos]; o.pos[1] = max(o.pos[1], 0) if o.kind != 'Plane' else o.pos[1]
            elif self.view.mode == 'spin': o.rot = [round(c/5)*5 for c in o.rot]
            elif self.view.mode == 'size': o.scale = [round(c*20)/20 for c in o.scale]
        self.refresh()

    # ---- actions
    def add_shape(self, kind):
        if self.guard(): return
        c = self.view.cam.target; x, z = round(c[0]*4)/4, round(c[2]*4)/4
        for _ in range(12):
            if any(abs(o.pos[0]-x) < .3 and abs(o.pos[2]-z) < .3 and o.kind != 'Plane' for o in self.scene.objects): x += .6
            else: break
        self.scene.add(kind, (x, 0, z)); self.refresh(); self.toast('Added ' + self.scene.selected().name)

    def nudge(self, prop, axis, step):
        if self.guard(): return
        o = self.scene.selected()
        if not o: self.toast('Select an object first'); return
        self.scene.snapshot(); v = getattr(o, prop)
        v[axis] = v[axis]+step
        if prop == 'scale': v[axis] = max(.05, round(v[axis]*100)/100)
        else: v[axis] = round(v[axis]*100)/100
        self.refresh()

    def need_obj(self):
        if self.guard(): return None
        o = self.scene.selected()
        if not o: self.toast('Select an object first')
        return o

    def act(self, name):
        sc = self.scene
        if name == 'undo': return self.do_undo()
        if name == 'redo':
            if self.guard(): return
            self.toast('Redone' if sc.redo() else 'Nothing to redo'); return self.refresh()
        if name == 'dup':
            if self.need_obj(): sc.duplicate(); self.toast('Duplicated')
        elif name == 'del':
            if self.need_obj(): sc.delete(); self.toast('Deleted')
        elif name in ('prev', 'next'):
            if sc.objects: sc.sel = (sc.sel+(1 if name == 'next' else -1)) % len(sc.objects)
        elif name == 'hide':
            o = self.need_obj()
            if o: sc.snapshot(); o.visible = not o.visible; self.toast('Hidden' if not o.visible else 'Shown')
        elif name == 'showall':
            if not self.guard(): sc.snapshot(); [setattr(o, 'visible', True) for o in sc.objects]
        elif name == 'desel': sc.sel = -1
        elif name == 'focus':
            o = sc.selected()
            if o: self.view.cam.target = list(o.pos); self.view.cam.dist = max(3, 3.2*max(o.scale))
            elif sc.objects: self.view.cam.target = [0, .6, 0]; self.view.cam.dist = 8
        elif name == 'drop':
            o = self.need_obj()
            if o: sc.snapshot(); o.pos[1] = o.half_extents()[1]
        elif name == 'reset':
            o = self.need_obj()
            if o: sc.snapshot(); o.rot = [0.0, 0.0, 0.0]; o.scale = [1.0, 1.0, 1.0]; o.pos[1] = o.half_extents()[1]
        elif name == 'snap': self.view.snap = not self.view.snap
        elif name == 'wire': self.view.wire = not self.view.wire
        elif name == 'grid': self.view.show_grid = not self.view.show_grid
        elif name == 'body':
            o = self.need_obj()
            if o: sc.snapshot(); o.body = 'dynamic' if o.body == 'static' else 'static'
        elif name == 'player':
            o = self.need_obj()
            if o:
                sc.snapshot(); on = not o.player
                for x in sc.objects: x.player = False
                o.player = on
        elif name == 'trigger':
            o = self.need_obj()
            if o: sc.snapshot(); o.trigger = {'auto': 'A', 'A': 'B', 'B': 'auto'}[o.trigger]
        elif name == 'addkey':
            o = self.need_obj()
            if o:
                sc.snapshot(); o.keys = [k for k in o.keys if abs(k['t']-self.key_time) > 1e-6]
                o.keys.append({'t': self.key_time, 'pos': list(o.pos), 'rot': list(o.rot), 'scale': list(o.scale)})
                o.keys.sort(key=lambda k: k['t']); self.toast('Keyframe saved at %.1fs' % self.key_time)
        elif name == 'clearkeys':
            o = self.need_obj()
            if o: sc.snapshot(); o.keys = []; self.toast('Keyframes cleared')
        elif name == 'keydec': self.key_time = max(0, round((self.key_time-.5)*2)/2)
        elif name == 'keyinc': self.key_time = min(20, round((self.key_time+.5)*2)/2)
        elif name == 'save':
            self.autosave(); self.toast('Scene saved')
        elif name == 'load':
            if not self.guard():
                try:
                    with open(self.save_path()) as f: sc.snapshot(); sc.load_json(f.read())
                    self.toast('Scene loaded')
                except Exception: self.toast('No saved scene yet')
        elif name == 'demo':
            if not self.guard(): sc.snapshot(); keep = (list(sc.undo_stack)); self.demo_scene(); sc.undo_stack = keep; self.view.cam.target = [0, .6, 0]; self.view.cam.dist = 8; self.toast('Demo scene loaded')
        elif name == 'new':
            if not self.guard(): sc.snapshot(); sc.objects = []; sc.sel = -1; self.toast('New empty scene')
        elif name == 'export': return self.export()
        self.refresh()

    def do_undo(self):
        if self.guard(): return
        self.toast('Undone' if self.scene.undo() else 'Nothing to undo'); self.refresh()

    def set_color(self, rgb):
        o = self.need_obj()
        if o: self.scene.snapshot(); o.color = list(rgb); self.refresh()

    def nudge_mat(self, prop, step):
        o = self.need_obj()
        if o: self.scene.snapshot(); setattr(o, prop, round(max(0, min(1, getattr(o, prop)+step))*100)/100); self.refresh()

    # ---- simulation
    def toggle_play(self):
        if self.sim: return self.stop_play()
        if not self.scene.objects: self.toast('Add some objects first'); return
        self.autosave(); self.sim = E.Simulator(self.scene); self.play_btn.text = 'Stop'; self.play_btn.variant = 'danger'
        self.overlay.opacity = 1; self.overlay.disabled = False
        self.toast('Playing - D-pad moves the player, J jumps'
                   if any(o.player for o in self.scene.objects) else 'Playing - no player set (Sim tab)', 2.8); self.refresh()

    def stop_play(self):
        if self.sim: self.sim.stop(); self.sim = None
        self.play_btn.text = 'Play'; self.play_btn.variant = 'green'
        self.overlay.opacity = 0; self.overlay.disabled = True; self.toast('Simulation stopped', 1.4); self.refresh()

    def build_play_overlay(self):
        self.overlay = FloatLayout(opacity=0, disabled=True, size_hint=(1, 1), pos_hint={'x': 0, 'y': 0}); s = dp(54)
        pad = FloatLayout(size_hint=(None, None), size=(s*3+dp(8), s*3+dp(8)), pos_hint={'x': .02, 'y': .02})
        for name, text, hint in (('up', '^', {'center_x': .5, 'top': 1}), ('down', 'v', {'center_x': .5, 'y': 0}),
                                 ('left', '<', {'x': 0, 'center_y': .5}), ('right', '>', {'right': 1, 'center_y': .5})):
            b = RaisedButton(text, 'teal', size_hint=(None, None), size=(s, s), pos_hint=hint, font_size='20sp')
            b.bind(state=lambda w, st, n=name: self.sim and self.sim.press(n, st == 'down')); pad.add_widget(b)
        acts = FloatLayout(size_hint=(None, None), size=(s*2+dp(14), s*2+dp(8)), pos_hint={'right': .98, 'y': .02})
        for name, text, hint, v in (('jump', 'Jump', {'right': 1, 'y': 0}, 'green'), ('A', 'A', {'x': 0, 'y': 0}, 'tool'),
                                    ('B', 'B', {'x': .5, 'top': 1}, 'tool')):
            b = RaisedButton(text, v, size_hint=(None, None), size=(s, s), pos_hint=hint, font_size='12sp')
            b.bind(state=lambda w, st, n=name: self.sim and self.sim.press(n, st == 'down')); acts.add_widget(b)
        self.overlay.add_widget(pad); self.overlay.add_widget(acts); self.stage.add_widget(self.overlay)

    # ---- export
    def export(self):
        if self.guard(): return
        if not self.scene.objects: self.toast('Nothing to export - add shapes first'); return
        data = E.export_glb(self.scene); name = 'glorify_%s.glb' % time.strftime('%Y%m%d_%H%M%S'); where = None
        if platform == 'android':
            try:
                from jnius import autoclass
                act = autoclass('org.kivy.android.PythonActivity').mActivity
                CV = autoclass('android.content.ContentValues'); MD = autoclass('android.provider.MediaStore$Downloads')
                cv = CV(); cv.put('_display_name', name); cv.put('mime_type', 'model/gltf-binary'); cv.put('relative_path', 'Download/GLORIFY')
                res = act.getContentResolver(); uri = res.insert(MD.EXTERNAL_CONTENT_URI, cv)
                out = res.openOutputStream(uri); out.write(bytearray(data)); out.close(); where = 'Downloads/GLORIFY/' + name
            except Exception: where = None
        if not where:
            d = os.path.join(self.user_data_dir, 'exports'); os.makedirs(d, exist_ok=True)
            where = os.path.join(d, name)
            with open(where, 'wb') as f: f.write(data)
        box = BoxLayout(orientation='vertical', padding=dp(12), spacing=dp(10))
        box.add_widget(lbl('GLB exported (%d objects, %.1f KB)\n[color=2dd98c]%s[/color]' % (
            len([o for o in self.scene.objects if o.visible]), len(data)/1024, where), '13sp'))
        ok = RaisedButton('OK', 'green', size_hint_y=None, height=dp(48)); box.add_widget(ok)
        p = Popup(title='GLORIFY Export', content=box, size_hint=(.88, .38), separator_color=GREEN, background_color=(.1, .08, .22, 1)); ok.bind(on_release=p.dismiss); p.open()

    # ---- panels
    def show_tab(self, key):
        self.tab = key; self.refs = {}
        for k, b in self.tab_btns.items(): b.active = (k == key)
        sv = ScrollView(do_scroll_x=False, bar_width=dp(3), bar_color=(*GREEN, .8), scroll_type=['bars', 'content'])
        col = BoxLayout(orientation='vertical', size_hint_y=None, spacing=dp(8), padding=(dp(8), dp(8), dp(8), dp(10)))
        col.bind(minimum_height=col.setter('height'))
        getattr(self, 'panel_' + key)(col); sv.add_widget(col)
        self.panel_holder.clear_widgets(); self.panel_holder.add_widget(sv); self.refresh()

    def section(self, col, text):
        l = lbl(text.upper(), '10sp', DIM, h=16, halign='left'); col.add_widget(l)

    def grid(self, col, items, cols=3, h=46):
        g = GridLayout(cols=cols, spacing=dp(8), size_hint_y=None, row_default_height=dp(h), row_force_default=True)
        g.bind(minimum_height=g.setter('height'))
        for it in items: g.add_widget(it)
        col.add_widget(g); return g

    def btn(self, text, fn, variant='tool', ref=None, active_fn=None):
        b = RaisedButton(text, variant); b.bind(on_release=lambda *_: fn())
        if ref:
            def upd(b=b):
                b.text = ref()
                if active_fn: b.active = active_fn()
            self.refs[id(b)] = upd
        return b

    def stepper(self, col_items, title, text_fn, dec, inc):
        box = BoxLayout(orientation='vertical', spacing=dp(4))
        l = lbl('', '12sp', WHITE, h=18); box.add_widget(l)
        row = BoxLayout(spacing=dp(6))
        for t, fn in (('-', dec), ('+', inc)):
            b = RaisedButton(t, 'tool', size_hint_y=1, font_size='16sp'); b.bind(on_release=lambda *_, f=fn: f()); row.add_widget(b)
        box.add_widget(row); self.refs[id(l)] = lambda l=l: setattr(l, 'text', text_fn()); col_items.append(box)

    def stepper_grid(self, col, rows):
        g = GridLayout(cols=3, spacing=dp(8), size_hint_y=None, row_default_height=dp(78), row_force_default=True)
        g.bind(minimum_height=g.setter('height'))
        for w in rows: g.add_widget(w)
        col.add_widget(g)

    def panel_shapes(self, col):
        self.section(col, 'Tap a shape to add it at the view centre')
        self.grid(col, [self.btn(k, lambda k=k: self.add_shape(k), 'green') for k in E.KINDS])
        self.section(col, 'Tips')
        col.add_widget(lbl('Tap an object to select it. Pick a tool (Move / Lift / Spin / Size) then drag. Two fingers pinch-zoom and pan.',
                           '11sp', DIM, h=44))

    def panel_xform(self, col):
        names = 'XYZ'; items = []
        for title, prop, step in (('Move', 'pos', .25), ('Spin', 'rot', 15), ('Size', 'scale', .1)):
            for a in range(3):
                def txt(p=prop, a=a, t=title):
                    o = self.scene.selected(); return '%s %s  %s' % (t, names[a], ('%.2f' % getattr(o, p)[a]) if o else '-')
                self.stepper(items, title, txt, lambda p=prop, a=a, s=step: self.nudge(p, a, -s), lambda p=prop, a=a, s=step: self.nudge(p, a, s))
        self.stepper_grid(col, items)
        self.grid(col, [self.btn('Snap', lambda: self.act('snap'), ref=lambda: 'Snap: ' + ('on' if self.view.snap else 'off'), active_fn=lambda: self.view.snap),
                        self.btn('Drop to floor', lambda: self.act('drop'), 'teal'), self.btn('Reset xform', lambda: self.act('reset'))])

    def panel_edit(self, col):
        self.grid(col, [self.btn('Undo', lambda: self.act('undo')), self.btn('Redo', lambda: self.act('redo')),
                        self.btn('Duplicate', lambda: self.act('dup'), 'teal'),
                        self.btn('Delete', lambda: self.act('del'), 'danger'), self.btn('< Prev', lambda: self.act('prev')),
                        self.btn('Next >', lambda: self.act('next')),
                        self.btn('Hide/Show', lambda: self.act('hide')), self.btn('Show all', lambda: self.act('showall')),
                        self.btn('Deselect', lambda: self.act('desel')), self.btn('Focus', lambda: self.act('focus'), 'green')])

    def panel_look(self, col):
        self.section(col, 'Colour')
        sw = []
        for name, rgb in E.PALETTE:
            b = RaisedButton(name, 'tool', font_size='10sp'); b.tint = list(rgb); b.bind(on_release=lambda _, c=rgb: self.set_color(c)); sw.append(b)
        self.grid(col, sw, cols=4, h=42)
        self.section(col, 'Material')
        items = []
        for title, prop in (('Metal', 'metal'), ('Rough', 'rough')):
            self.stepper(items, title, lambda p=prop: '%s  %s' % (p.title(), ('%.2f' % getattr(self.scene.selected(), p)) if self.scene.selected() else '-'),
                         lambda p=prop: self.nudge_mat(p, -.1), lambda p=prop: self.nudge_mat(p, .1))
        self.stepper_grid(col, items)
        self.grid(col, [self.btn('Wire', lambda: self.act('wire'), ref=lambda: 'Wire: ' + ('on' if self.view.wire else 'off'), active_fn=lambda: self.view.wire),
                        self.btn('Grid', lambda: self.act('grid'), ref=lambda: 'Grid: ' + ('on' if self.view.show_grid else 'off'), active_fn=lambda: self.view.show_grid)])

    def panel_sim(self, col):
        def o_(): return self.scene.selected()
        self.grid(col, [
            self.btn('Play', self.toggle_play, 'green', ref=lambda: 'Stop' if self.sim else 'Play'),
            self.btn('', lambda: self.act('body'), ref=lambda: 'Body: ' + (o_().body if o_() else '-')),
            self.btn('', lambda: self.act('player'), ref=lambda: 'Player: ' + ('yes' if o_() and o_().player else 'no'), active_fn=lambda: bool(o_() and o_().player)),
            self.btn('', lambda: self.act('trigger'), ref=lambda: 'Trigger: ' + (o_().trigger if o_() else '-'))])
        self.section(col, 'Keyframes (pose the object, set the time, add key)')
        items = []
        self.stepper(items, 'Time', lambda: 't=%.1fs   %d keys' % (self.key_time, len(o_().keys) if o_() else 0),
                     lambda: self.act('keydec'), lambda: self.act('keyinc'))
        items.append(self.btn('Add key', lambda: self.act('addkey'), 'teal')); items.append(self.btn('Clear keys', lambda: self.act('clearkeys'), 'danger'))
        self.stepper_grid(col, items)
        col.add_widget(lbl('Dynamic bodies fall and collide. Trigger A/B starts an object\'s keyframes from the A/B button in play mode; auto loops them.',
                           '10sp', DIM, h=40))

    def panel_file(self, col):
        self.grid(col, [self.btn('Export GLB', lambda: self.act('export'), 'green'), self.btn('Save', lambda: self.act('save'), 'teal'),
                        self.btn('Load', lambda: self.act('load')), self.btn('Demo scene', lambda: self.act('demo')),
                        self.btn('New scene', lambda: self.act('new'), 'danger')])
        col.add_widget(lbl('GLB files go to Downloads/GLORIFY and open in Blender, Godot, Unity, Windows 3D Viewer and web viewers.', '10sp', DIM, h=40))

if __name__ == '__main__':
    GlorifyApp().run()
