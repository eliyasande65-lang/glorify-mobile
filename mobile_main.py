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
import exporter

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


class DragTile(RaisedButton):
    """Library tile: tap to add, or drag it onto the scene to drop it where you release."""
    def __init__(self, text, payload, app, **kw):
        super().__init__(text, 'green', **kw)
        self.payload = payload; self.app = app; self._t0 = None; self._drag = False

    def on_touch_down(self, t):
        if self.collide_point(*t.pos) and not self.disabled:
            self._t0 = t.pos; self._drag = False; t.grab(self)
        return super().on_touch_down(t)

    def on_touch_move(self, t):
        if t.grab_current is self and self._t0 is not None:
            if not self._drag and math.hypot(t.x-self._t0[0], t.y-self._t0[1]) > dp(14):
                self._drag = True; self.state = 'normal'; self.app.ghost_start(self.text)
            if self._drag: self.app.ghost_move(t.pos); return True
        return super().on_touch_move(t)

    def on_touch_up(self, t):
        if t.grab_current is self and self._drag:
            self._drag = False; self._t0 = None; self.state = 'normal'; t.ungrab(self); t.ungrab(self)
            self.app.ghost_drop(self.payload, t.pos); return True
        return super().on_touch_up(t)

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
        self.app = app; self.cam = E.Camera(); self.mode = 'move'; self.wire = False; self.show_grid = True
        self.snap = True; self.touches = {}; self.dirty = True; self.pool = []; self.frames = 0; self.last_tris = []
        with self.canvas.before:
            Color(1, 1, 1, 1); self._bg = Rectangle(texture=sky_gradient())
        self.tri_group = InstructionGroup(); self.line_group = InstructionGroup()
        self.canvas.add(self.line_group); self.canvas.add(self.tri_group)
        self.top_group = InstructionGroup(); self.canvas.add(self.top_group)
        self.bind(pos=self._resize, size=self._resize)

    def _resize(self, *_):
        self._bg.pos = self.pos; self._bg.size = self.size; self.dirty = True

    # ---- drawing
    def _box_mesh(self, objs, proj):
        verts = []; idx = []
        for o in objs:
            if not o.visible: continue
            for a, b in E.box_edges(o):
                pa, pb = proj(a), proj(b)
                if not pa or not pb: continue
                i = len(verts)//4; verts += [pa[0], pa[1], 0, 0, pb[0], pb[1], 0, 0]; idx += [i, i+1]
        return verts, idx

    def redraw(self):
        self.dirty = False; sc = self.app.scene; cam = self.cam
        ox, oy, w, h = self.x, self.y, self.width, self.height
        if w < 10 or h < 10: return
        proj = cam.projector(ox, oy, w, h)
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
        tg = self.top_group; tg.clear()
        if self.wire and tris:
            verts = []; idx = []
            for tr in tris:
                p = tr[2]; i = len(verts)//4
                verts += [p[0], p[1], 0, 0, p[2], p[3], 0, 0, p[4], p[5], 0, 0]; idx += [i, i+1, i+1, i+2, i+2, i]
            tg.add(Color(0, 0, 0, .55)); tg.add(Mesh(vertices=verts, indices=idx[:65000], mode='lines'))
        sel = sc.selected(); live = set(id(o) for o in sc.objects)
        pend = [o for o in self.app.multi if id(o) in live]
        mates = [m for m in sc.members(sel) if m is not sel] if sel else []
        for objs, col in ((mates, (.2, .85, .9, 1)), (pend, (1, .82, .2, 1)), ([sel] if sel else [], (*GREEN, 1))):
            v, ix = self._box_mesh(objs, proj)
            if ix: tg.add(Color(*col)); tg.add(Mesh(vertices=v, indices=ix, mode='lines'))
        self.frames += 1

    # ---- input
    def on_touch_down(self, t):
        if not self.collide_point(*t.pos): return super().on_touch_down(t)
        if getattr(t, 'button', '') in ('scrollup', 'scrolldown'):
            self.cam.dist = max(1.5, min(40, self.cam.dist*(.88 if t.button == 'scrollup' else 1.14))); self.dirty = True; return True
        now = time.time()
        for u in [u for u, i in self.touches.items() if now-i['last'] > 2.5]: del self.touches[u]   # drop stale touches
        t.grab(self)
        info = {'start': t.pos, 'pos': t.pos, 'moved': 0.0, 'time': now, 'last': now, 'edited': False,
                'hit': -1, 'obj': None, 'off': None, 'multi': False, 'mode': self.mode}
        self.touches[t.uid] = info
        if len(self.touches) > 1:
            for i in self.touches.values(): i['multi'] = True; i['obj'] = None
        else: self.app.touch_began(self, t.pos, info)
        return True

    def on_touch_move(self, t):
        info = self.touches.get(t.uid)
        if t.grab_current is not self or not info: return super().on_touch_move(t)
        dx, dy = t.pos[0]-info['pos'][0], t.pos[1]-info['pos'][1]; info['moved'] += abs(dx)+abs(dy); info['last'] = time.time()
        if len(self.touches) >= 2:
            others = [i for u, i in self.touches.items() if u != t.uid]
            if others:
                o = others[0]['pos']; d0 = math.hypot(info['pos'][0]-o[0], info['pos'][1]-o[1])
                d1 = math.hypot(t.pos[0]-o[0], t.pos[1]-o[1])
                if d0 > 5 and d1 > 5: self.cam.dist = max(1.5, min(40, self.cam.dist*d0/d1))
                self._pan(dx/2, dy/2)
        elif not info['multi']: self._drag(t.pos, dx, dy, info)
        info['pos'] = t.pos; self.dirty = True; return True

    def on_touch_up(self, t):
        if t.grab_current is not self: return super().on_touch_up(t)
        t.ungrab(self); info = self.touches.pop(t.uid, None)
        if info and not info['multi']:
            if info['moved'] < dp(10) and time.time()-info['time'] < .6: self.app.tap(info)
            elif info['edited']: self.app.finish_drag(info['mode'])
        return True

    def _pan(self, dx, dy):
        e, r, u, f = self.cam.basis(); k = self.cam.dist/self.cam.focal(self.width, self.height)
        for i in range(3): self.cam.target[i] -= (r[i]*dx+u[i]*dy)*k
        self.cam.target[1] = max(-1, self.cam.target[1])

    def _orbit(self, dx, dy):
        self.cam.yaw -= dx*.009; self.cam.pitch = max(-.2, min(1.5, self.cam.pitch+dy*.009))

    def _drag(self, pos, dx, dy, info):
        app = self.app; sc = app.scene; mode = info['mode']
        if app.sim: return self._orbit(dx, dy)
        if mode == 'move' and info['obj'] is not None and info['obj'] < len(sc.objects):
            o = sc.objects[info['obj']]
            if info['moved'] < dp(6) and not info['edited']: return
            pt = self.cam.ground_point(pos[0], pos[1], self.x, self.y, self.width, self.height, o.pos[1])
            if pt is None or info['off'] is None: return
            if not info['edited']: sc.snapshot(); info['edited'] = True
            ddx, ddz = pt[0]+info['off'][0]-o.pos[0], pt[1]+info['off'][1]-o.pos[2]
            for m in sc.members(o): m.pos[0] += ddx; m.pos[2] += ddz
            return
        o = sc.selected()
        if mode in ('orbit', 'move') or not o: return self._orbit(dx, dy)
        if info['moved'] < dp(6) and not info['edited']: return
        if not info['edited']: sc.snapshot(); info['edited'] = True
        depth = math.dist(self.cam.eye(), o.pos); k = depth/self.cam.focal(self.width, self.height)
        if mode == 'lift':
            for m in sc.members(o): m.pos[1] += dy*k
        elif mode == 'spin': sc.rotate_group(o, dx*.7); o.rot[0] -= dy*.7
        elif mode == 'size':
            f = math.exp(dy*.006); o.scale = [max(.05, min(30, c*f)) for c in o.scale]

# ------------------------------------------------------------------ app
class GlorifyApp(App):
    title = 'GLORIFY'

    def __init__(self, play_file=None, **kw):
        super().__init__(**kw); self.play_file = play_file

    # ---- construction
    def init_state(self):
        self.scene = E.Scene(); self.sim = None; self.tab = 'shapes'; self.refs = {}; self.key_time = 1.0
        self._save_ev = None; self.multi = []; self.multi_mode = False; self.shape_page = 'basic'; self._sig = None; self.ghost = None
        self._multi_len = 0

    def build_stage(self):
        self.stage = FloatLayout(); self.view = View3D(self, size_hint=(1, 1), pos_hint={'x': 0, 'y': 0}); self.stage.add_widget(self.view)
        self.toast_lbl = Label(text='', size_hint=(None, None), opacity=0, font_size='12sp', color=WHITE, halign='center',
                               valign='middle', pos_hint={'center_x': .5, 'top': .97}, padding=(dp(12), dp(6)))
        self.toast_lbl.bind(texture_size=lambda w, s: setattr(w, 'size', (min(Window.width-dp(30), s[0]+dp(24)), s[1]+dp(14))))
        with self.toast_lbl.canvas.before:
            Color(0, 0, 0, .72); self._toast_bg = RoundedRectangle(radius=[dp(10)])
        self.toast_lbl.bind(pos=lambda w, p: setattr(self._toast_bg, 'pos', p), size=lambda w, s: setattr(self._toast_bg, 'size', s))
        self.build_play_overlay(); self.stage.add_widget(self.toast_lbl)

    def build(self):
        self.icon = asset('icon.png'); Window.clearcolor = BG
        if platform not in ('android', 'ios'): Window.size = (400, 820)
        self.init_state()
        if self.play_file: return self.build_player()
        if not self.load_autosave(): self.demo_scene()
        root = BoxLayout(orientation='vertical', padding=(dp(8), dp(6), dp(8), dp(8)), spacing=dp(7))
        head = Card(color=HEAD, size_hint_y=None, height=dp(58), padding=(dp(8), dp(5)), spacing=dp(8))
        head.add_widget(Image(source=asset('logo.png'), size_hint=(None, 1), width=dp(44)))
        tbox = BoxLayout(orientation='vertical')
        tbox.add_widget(lbl('[b]GLORIFY[/b]  [color=2dd98c]MOBILE[/color]', '18sp', halign='left'))
        self.status = lbl('', '10sp', DIM, halign='left'); tbox.add_widget(self.status); head.add_widget(tbox)
        b = RaisedButton('Undo', 'tab', size_hint=(None, 1), width=dp(58), font_size='11sp'); b.bind(on_release=lambda *_: self.do_undo()); head.add_widget(b)
        self.play_btn = RaisedButton('Play', 'green', size_hint=(None, 1), width=dp(58), font_size='11sp')
        self.play_btn.bind(on_release=lambda *_: self.toggle_play()); head.add_widget(self.play_btn)
        root.add_widget(head)
        self.build_stage(); root.add_widget(self.stage)
        mode = GridLayout(cols=5, size_hint_y=None, height=dp(46), spacing=dp(6)); self.mode_btns = {}
        for key, text in (('orbit', 'Orbit'), ('move', 'Move'), ('lift', 'Lift'), ('spin', 'Spin'), ('size', 'Size')):
            b = RaisedButton(text, 'tool', font_size='11sp'); b.bind(on_release=lambda _, k=key: self.set_mode(k))
            mode.add_widget(b); self.mode_btns[key] = b
        root.add_widget(mode)
        self.panel_card = Card(size_hint_y=None, height=self.panel_height(), padding=dp(2))
        self.panel_holder = BoxLayout(); self.panel_card.add_widget(self.panel_holder); root.add_widget(self.panel_card)
        tabs = GridLayout(cols=7, size_hint_y=None, height=dp(48), spacing=dp(4)); self.tab_btns = {}
        for key, text in (('shapes', 'Shapes'), ('xform', 'Xform'), ('edit', 'Edit'), ('look', 'Look'), ('scene', 'Objects'), ('sim', 'Sim'), ('file', 'File')):
            b = RaisedButton(text, 'tab', font_size='9sp'); b.bind(on_release=lambda _, k=key: self.show_tab(k))
            tabs.add_widget(b); self.tab_btns[key] = b
        root.add_widget(tabs)
        Window.bind(on_resize=lambda *_: setattr(self.panel_card, 'height', self.panel_height()))
        self.set_mode('move', quiet=True); self.show_tab('shapes')
        Clock.schedule_interval(self.tick, 1/30)
        return root

    def build_player(self):
        self.load_play_file()
        self.build_stage(); self.view.show_grid = False; self.view.mode = 'orbit'
        self.status = Label(); self.play_btn = RaisedButton('Play', 'green')
        root = FloatLayout(); root.add_widget(self.stage)
        rb = RaisedButton('Restart', 'teal', size_hint=(None, None), size=(dp(96), dp(46)), pos_hint={'right': .97, 'top': .985}, font_size='12sp')
        rb.bind(on_release=lambda *_: self.restart()); root.add_widget(rb)
        Clock.schedule_once(lambda *_: self.toggle_play(), .6); Clock.schedule_interval(self.tick, 1/30)
        return root

    def load_play_file(self):
        with open(os.path.join(HERE, self.play_file)) as f: self.scene.load_json(f.read())
        self.scene.sel = -1

    def restart(self):
        if self.sim: self.stop_play()
        Clock.schedule_once(lambda *_: self.toggle_play(), .2)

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
        elif self.multi_mode: txt = 'PICK MULTIPLE (%d)  |  ' % len(self.multi) + txt
        elif o: txt = o.name + ('  [group of %d]' % len(sc.members(o)) if o.group else '') + '  |  ' + txt
        self.status.text = txt

    # ---- helpers
    def toast(self, text, secs=2.2):
        l = self.toast_lbl; l.text = text; l.text_size = (Window.width-dp(60), None); Animation.cancel_all(l)
        l.opacity = 1; Clock.unschedule(self._fade); Clock.schedule_once(self._fade, secs)

    def _fade(self, *_): Animation(opacity=0, duration=.4).start(self.toast_lbl)

    def guard(self):
        if self.sim: self.toast('Stop the simulation to edit'); return True
        return False

    def refresh(self):
        self.view.dirty = True; self.update_status()
        if len(self.scene.objects) != self._multi_len: self._multi_len = len(self.scene.objects); self.multi = []
        if getattr(self, 'tab', '') == 'scene':
            sig = (tuple((o.name, o.visible, o.group) for o in self.scene.objects), self.scene.sel)
            if sig != self._sig: self._sig = sig; self._build_tab('scene')
        for fn in list(self.refs.values()): fn()
        self.schedule_save()

    def schedule_save(self):
        if self.play_file: return
        if self._save_ev: self._save_ev.cancel()
        self._save_ev = Clock.schedule_once(lambda *_: self.autosave(), 1.5)

    def save_path(self, name='scene.json'): return os.path.join(self.user_data_dir, name)

    def autosave(self):
        if self.sim or self.play_file: return
        try:
            with open(self.save_path(), 'w') as f: f.write(self.scene.to_json(True))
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
        t = sc.add('Torus'); t.name = 'Ring'; t.pos = [2.2, 1.4, -1.5]; t.scale = [1.3, 1.3, 1.3]; t.color = list(E.PALETTE[5][1])
        t.keys = [{'t': 0, 'pos': list(t.pos), 'rot': [90, 0, 0], 'scale': list(t.scale)},
                  {'t': 2, 'pos': [2.2, 2.0, -1.5], 'rot': [90, 180, 0], 'scale': list(t.scale)},
                  {'t': 4, 'pos': list(t.pos), 'rot': [90, 360, 0], 'scale': list(t.scale)}]
        sc.add_preset('Tree', (-2.6, 0, -1.6)); sc.add_preset('House', (0.2, 0, -3.0))
        sc.undo_stack.clear(); sc.redo_stack.clear(); sc.sel = 2

    # ---- mode / touch handling
    def set_mode(self, m, quiet=False):
        self.view.mode = m
        for k, b in self.mode_btns.items(): b.active = (k == m)
        if not quiet:
            self.toast({'orbit': 'Orbit: drag to look around, pinch to zoom, tap to select',
                        'move': 'Move: drag an object to slide it, drag empty space to orbit',
                        'lift': 'Lift: touch an object, drag up/down to raise it', 'spin': 'Spin: touch an object, drag to rotate it',
                        'size': 'Size: touch an object, drag up/down to scale it'}[m], 1.8)

    def is_ground(self, o): return o.kind == 'Plane' and max(o.scale[0], o.scale[2]) >= 3

    def touch_began(self, view, pos, info):
        if self.sim: return
        if view.dirty: view.redraw()
        hit = E.pick(view.last_tris, pos[0], pos[1]); info['hit'] = hit
        if hit < 0 or hit >= len(self.scene.objects): return
        o = self.scene.objects[hit]
        if self.is_ground(o) or view.mode == 'orbit' or self.multi_mode: return
        self.scene.sel = hit; info['obj'] = hit
        pt = view.cam.ground_point(pos[0], pos[1], view.x, view.y, view.width, view.height, o.pos[1])
        info['off'] = (o.pos[0]-pt[0], o.pos[2]-pt[1]) if pt else (0.0, 0.0)
        self.refresh()

    def tap(self, info):
        if self.sim: return
        hit = info['hit']; sc = self.scene
        o = sc.objects[hit] if 0 <= hit < len(sc.objects) else None
        if self.multi_mode:
            if o:
                if o in self.multi: self.multi.remove(o)
                else: self.multi.append(o)
        else: sc.sel = hit if o else -1
        self.refresh()

    def finish_drag(self, mode):
        sc = self.scene; o = sc.selected()
        if o and self.view.snap:
            ms = sc.members(o)
            if mode in ('move', 'lift'):
                nx, nz = round(o.pos[0]*4)/4, round(o.pos[2]*4)/4; ny = max(0, round(o.pos[1]*4)/4) if mode == 'lift' else o.pos[1]
                dx, dy, dz = nx-o.pos[0], ny-o.pos[1], nz-o.pos[2]
                for m in ms: m.pos[0] += dx; m.pos[1] += dy; m.pos[2] += dz
            elif mode == 'spin' and len(ms) == 1: o.rot = [round(c/5)*5 for c in o.rot]
            elif mode == 'size': o.scale = [round(c*20)/20 for c in o.scale]
        self.refresh()

    # ---- drag & drop from the library
    def ghost_start(self, text):
        g = RaisedButton(text, 'green', size_hint=(None, None), size=(dp(100), dp(48)), font_size='12sp'); g.opacity = .9
        self.ghost = g; Window.add_widget(g)

    def ghost_move(self, pos):
        if self.ghost: self.ghost.center = pos

    def ghost_drop(self, payload, pos):
        if self.ghost: Window.remove_widget(self.ghost); self.ghost = None
        v = self.view
        if not v.collide_point(*pos): self.toast('Drop it on the 3D view'); return
        g = v.cam.ground_point(pos[0], pos[1], v.x, v.y, v.width, v.height, 0.0)
        if g is None: g = (v.cam.target[0], v.cam.target[2])
        self.place(payload, (g[0], 0, g[1]))

    def place(self, payload, target):
        if self.guard(): return
        kind, name = payload
        if kind == 'preset': self.scene.add_preset(name, target); self.toast('Added ' + name + ' (a group - drag moves all parts)')
        else: self.scene.add(name, target); self.toast('Added ' + self.scene.selected().name)
        self.view.dirty = True; self.refresh()

    def add_at_centre(self, payload):
        c = self.view.cam.target; x, z = round(c[0]*4)/4, round(c[2]*4)/4
        for _ in range(12):
            if any(abs(o.pos[0]-x) < .3 and abs(o.pos[2]-z) < .3 and o.kind != 'Plane' for o in self.scene.objects): x += .8
            else: break
        self.place(payload, (x, 0, z))

    # ---- actions
    def nudge(self, prop, axis, step):
        if self.guard(): return
        o = self.scene.selected()
        if not o: self.toast('Select an object first'); return
        sc = self.scene; sc.snapshot()
        if prop == 'pos':
            for m in sc.members(o): m.pos[axis] = round((m.pos[axis]+step)*100)/100
        elif prop == 'rot' and axis == 1: sc.rotate_group(o, step)
        elif prop == 'rot': o.rot[axis] = round((o.rot[axis]+step)*100)/100
        else: o.scale[axis] = max(.05, round((o.scale[axis]+step)*100)/100)
        self.refresh()

    def nudge_hole(self, step):
        o = self.need_obj()
        if not o: return
        if o.kind not in E.HOLE_KINDS: self.toast('Pierce works on Cube, Cylinder, Hex Prism and Pipe'); return
        self.scene.snapshot(); lo = .1 if o.kind == 'Pipe' else 0.0
        o.hole = round(max(lo, min(.85, o.hole+step))*100)/100; self.refresh()

    def need_obj(self):
        if self.guard(): return None
        o = self.scene.selected()
        if not o: self.toast('Select an object first')
        return o

    def select_index(self, i):
        if self.guard(): return
        self.scene.sel = i; o = self.scene.selected()
        if o: self.view.cam.target = [o.pos[0], max(0, o.pos[1]), o.pos[2]]
        self.refresh()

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
        elif name == 'desel': sc.sel = -1; self.multi = []
        elif name == 'focus':
            o = sc.selected()
            if o: self.view.cam.target = list(o.pos); self.view.cam.dist = max(3, 3.2*max(o.scale))
            elif sc.objects: self.view.cam.target = [0, .6, 0]; self.view.cam.dist = 8
        elif name == 'drop':
            o = self.need_obj()
            if o:
                sc.snapshot(); d = o.half_extents()[1]-o.pos[1]
                for m in sc.members(o): m.pos[1] += d
        elif name == 'reset':
            o = self.need_obj()
            if o: sc.snapshot(); o.rot = [0.0, 0.0, 0.0]; o.scale = [1.0, 1.0, 1.0]; o.pos[1] = o.half_extents()[1]
        elif name == 'snap': self.view.snap = not self.view.snap
        elif name == 'wire': self.view.wire = not self.view.wire
        elif name == 'grid': self.view.show_grid = not self.view.show_grid
        elif name == 'axis':
            o = self.need_obj()
            if o:
                if o.kind != 'Cube': self.toast('Hole direction can be changed on a Cube')
                else: sc.snapshot(); o.hole_axis = {'Y': 'X', 'X': 'Z', 'Z': 'Y'}[o.hole_axis]
        elif name == 'multi':
            if not self.guard():
                self.multi_mode = not self.multi_mode; self.multi = []
                self.toast('Tap objects to pick them, then press Group' if self.multi_mode else 'Pick multiple: off')
        elif name == 'group':
            if len(self.multi) < 2: self.toast('Turn on Pick multiple and tap 2 or more objects')
            elif not self.guard():
                sc.snapshot(); sc.group(self.multi); self.toast('Grouped %d objects' % len(self.multi)); self.multi = []; self.multi_mode = False
        elif name == 'ungroup':
            o = self.need_obj()
            if o and o.group:
                sc.snapshot(); gid = o.group
                for m in sc.objects:
                    if m.group == gid: m.group = ''
                self.toast('Ungrouped')
            elif o: self.toast('That object is not in a group')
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
        elif name == 'save': self.autosave(); self.toast('Scene saved')
        elif name == 'load':
            if not self.guard():
                try:
                    with open(self.save_path()) as f: sc.snapshot(); sc.load_json(f.read())
                    self.multi = []; self.toast('Scene loaded')
                except Exception: self.toast('No saved scene yet')
        elif name == 'demo':
            if not self.guard():
                sc.snapshot(); keep = list(sc.undo_stack); self.demo_scene(); sc.undo_stack = keep
                self.view.cam.target = [0, .6, 0]; self.view.cam.dist = 8; self.toast('Demo scene loaded')
        elif name == 'new':
            if not self.guard(): sc.snapshot(); sc.objects = []; sc.sel = -1; self.toast('New empty scene')
        elif name == 'export': return self.export()
        elif name == 'game': return self.export_game()
        elif name == 'import': return self.import_dialog()
        elif name == 'assist': return self.assist_dialog()
        self.refresh()

    def do_undo(self):
        if self.guard(): return
        self.multi = []; self.toast('Undone' if self.scene.undo() else 'Nothing to undo'); self.refresh()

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
        self.toast('Playing - D-pad moves the player, Jump jumps'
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

    # ---- files: export / import / game / assist
    def save_download(self, name, data, mime):
        where = None
        if platform == 'android':
            try:
                from jnius import autoclass
                act = autoclass('org.kivy.android.PythonActivity').mActivity
                CV = autoclass('android.content.ContentValues'); MD = autoclass('android.provider.MediaStore$Downloads')
                cv = CV(); cv.put('_display_name', name); cv.put('mime_type', mime); cv.put('relative_path', 'Download/GLORIFY')
                res = act.getContentResolver(); uri = res.insert(MD.EXTERNAL_CONTENT_URI, cv)
                out = res.openOutputStream(uri); out.write(bytearray(data)); out.close(); where = 'Downloads/GLORIFY/' + name
            except Exception: where = None
        if not where:
            d = os.path.join(self.user_data_dir, 'exports'); os.makedirs(d, exist_ok=True)
            where = os.path.join(d, name)
            with open(where, 'wb') as f: f.write(data)
        return where

    def info_popup(self, title, text, buttons=()):
        box = BoxLayout(orientation='vertical', padding=dp(12), spacing=dp(10))
        sv = ScrollView(do_scroll_x=False)
        l = Label(text=text, markup=True, font_size='13sp', color=WHITE, halign='left', valign='top', size_hint_y=None)
        l.bind(width=lambda w, v: setattr(w, 'text_size', (v, None))); l.bind(texture_size=lambda w, s: setattr(w, 'height', s[1]+dp(8)))
        sv.add_widget(l); box.add_widget(sv); row = BoxLayout(size_hint_y=None, height=dp(52), spacing=dp(8))
        p = Popup(title=title, content=box, size_hint=(.9, .55), separator_color=GREEN, background_color=(.1, .08, .22, 1))
        for t, v, fn in buttons:
            b = RaisedButton(t, v, size_hint_y=1); b.bind(on_release=lambda _, f=fn: (f() if f else None, p.dismiss())); row.add_widget(b)
        ok = RaisedButton('Close', 'tool', size_hint_y=1); ok.bind(on_release=p.dismiss); row.add_widget(ok); box.add_widget(row); p.open(); return p

    def export(self):
        if self.guard(): return
        if not self.scene.objects: self.toast('Nothing to export - add shapes first'); return
        data = E.export_glb(self.scene); where = self.save_download('glorify_%s.glb' % time.strftime('%Y%m%d_%H%M%S'), data, 'model/gltf-binary')
        self.info_popup('GLORIFY Export', 'GLB exported (%d objects, %.1f KB)\n[color=2dd98c]%s[/color]' % (
            len([o for o in self.scene.objects if o.visible]), len(data)/1024, where))

    def export_game(self):
        if self.guard(): return
        if not self.scene.objects: self.toast('Nothing to export - add shapes first'); return
        try:
            data = exporter.build_game_zip(self.scene.to_json(True), E.export_glb(self.scene), 'GLORIFY Game', HERE)
        except Exception as e:
            self.toast('Could not build the game folder: %s' % e, 4); return
        where = self.save_download('glorify_game_%s.zip' % time.strftime('%Y%m%d_%H%M%S'), data, 'application/zip')
        self.info_popup('Game exported', 'Game project saved (%.0f KB)\n[color=2dd98c]%s[/color]\n\nUnzip it, upload the folder to GitHub and run the [b]Build Game APK[/b] workflow to get an APK of this scene.' % (len(data)/1024, where))

    def import_dialog(self):
        if self.guard(): return
        if platform == 'android' and self.android_pick(): return
        names = []
        for d in (os.path.join(self.user_data_dir, 'exports'), os.path.join(self.user_data_dir, 'import'), '/storage/emulated/0/Download/GLORIFY', '/storage/emulated/0/Download'):
            try: names += [os.path.join(d, f) for f in os.listdir(d) if f.lower().endswith('.glb')]
            except Exception: pass
        names = sorted(set(names), key=lambda p: -os.path.getmtime(p))[:10]
        if not names: self.info_popup('Import GLB', 'No .glb files found. Export one first, or copy a .glb into the app import folder:\n%s' % os.path.join(self.user_data_dir, 'import')); return
        box = BoxLayout(orientation='vertical', padding=dp(10), spacing=dp(8)); sv = ScrollView(do_scroll_x=False)
        g = GridLayout(cols=1, spacing=dp(8), size_hint_y=None, row_default_height=dp(46), row_force_default=True); g.bind(minimum_height=g.setter('height'))
        p = Popup(title='Import GLB - pick a file', content=box, size_hint=(.92, .6), separator_color=GREEN, background_color=(.1, .08, .22, 1))
        for path in names:
            b = RaisedButton(os.path.basename(path), 'tool', font_size='11sp'); b.bind(on_release=lambda _, pth=path: (p.dismiss(), self.import_file(pth))); g.add_widget(b)
        sv.add_widget(g); box.add_widget(sv); c = RaisedButton('Cancel', 'danger'); c.bind(on_release=p.dismiss); box.add_widget(c); p.open()

    def android_pick(self):
        try:
            from android import activity
            from jnius import autoclass
            Intent = autoclass('android.content.Intent'); act = autoclass('org.kivy.android.PythonActivity').mActivity
            i = Intent(Intent.ACTION_GET_CONTENT); i.setType('*/*'); i.addCategory(Intent.CATEGORY_OPENABLE)
            activity.bind(on_activity_result=self._picked); act.startActivityForResult(i, 7421); return True
        except Exception: return False

    def _picked(self, req, res, data):
        if req != 7421: return
        try:
            from android import activity
            activity.unbind(on_activity_result=self._picked)
            if res != -1 or data is None: return
            from jnius import autoclass
            act = autoclass('org.kivy.android.PythonActivity').mActivity
            ins = act.getContentResolver().openInputStream(data.getData()); os.makedirs(os.path.join(self.user_data_dir, 'import'), exist_ok=True)
            dst = os.path.join(self.user_data_dir, 'import', 'picked.glb'); fos = autoclass('java.io.FileOutputStream')(dst)
            autoclass('android.os.FileUtils').copy(ins, fos); fos.close(); ins.close()
            Clock.schedule_once(lambda *_: self.import_file(dst))
        except Exception as e:
            Clock.schedule_once(lambda *_: self.toast('Could not read that file: %s' % e, 4))

    def import_file(self, path):
        try:
            with open(path, 'rb') as f: objs = E.import_glb(f.read())
        except Exception as e: self.toast('Import failed: %s' % e, 4); return
        sc = self.scene; sc.snapshot(); gid = sc.group(objs) if len(objs) > 1 else ''
        c = self.view.cam.target
        for o in objs: o.pos[0] += round(c[0]*4)/4; o.pos[2] += round(c[2]*4)/4
        sc.objects += objs; sc.sel = len(sc.objects)-len(objs); self.toast('Imported %d part(s) from %s' % (len(objs), os.path.basename(path))); self.refresh()

    def assist_dialog(self):
        tips = E.assist(self.scene)
        fixable = any(t[1] for t in tips)
        text = '\n\n'.join('- ' + t[0] for t in tips)
        self.info_popup('GLORIFY Assist', text, [('Apply fixes', 'green', self.apply_assist)] if fixable else [])

    def apply_assist(self):
        if self.guard(): return
        self.scene.snapshot(); n = E.apply_assist(self.scene); self.toast('Assist applied %d fix(es)' % n); self.refresh()

    # ---- ghost helper is above; panels
    def show_tab(self, key):
        self.tab = key; self.refs = {}
        for k, b in self.tab_btns.items(): b.active = (k == key)
        self._sig = None; self._build_tab(key); self.refresh()

    def _build_tab(self, key):
        self.refs = {}
        if key == 'shapes':
            col = BoxLayout(orientation='vertical', spacing=dp(6), padding=(dp(8), dp(6), dp(8), dp(6))); self.panel_shapes(col)
            self.panel_holder.clear_widgets(); self.panel_holder.add_widget(col); return
        sv = ScrollView(do_scroll_x=False, bar_width=dp(3), bar_color=(*GREEN, .8), scroll_type=['bars', 'content'])
        col = BoxLayout(orientation='vertical', size_hint_y=None, spacing=dp(8), padding=(dp(8), dp(8), dp(8), dp(10)))
        col.bind(minimum_height=col.setter('height')); getattr(self, 'panel_' + key)(col); sv.add_widget(col)
        self.panel_holder.clear_widgets(); self.panel_holder.add_widget(sv)

    def section(self, col, text):
        col.add_widget(lbl(text.upper(), '10sp', DIM, h=16, halign='left'))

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

    PAGES = {'basic': [('Cube', 'Cube'), ('Sphere', 'Sphere'), ('Cylinder', 'Cylinder'), ('Cone', 'Cone'), ('Pyramid', 'Pyramid'),
                       ('Torus', 'Torus'), ('Plane', 'Plane'), ('Capsule', 'Capsule')],
             'more': [('Dome', 'Dome'), ('Wedge', 'Wedge'), ('Stairs', 'Stairs'), ('Hex Prism', 'HexPrism'), ('Roof Prism', 'TriPrism'),
                      ('Gem', 'Octahedron'), ('Pipe', 'Pipe')],
             'presets': [(n, n) for n in E.PRESETS]}

    def panel_shapes(self, col):
        col.add_widget(lbl('TAP TO ADD, OR DRAG A TILE ONTO THE 3D VIEW', '10sp', DIM, h=14, halign='left'))
        row = GridLayout(cols=3, size_hint_y=None, height=dp(38), spacing=dp(6))
        for key, text in (('basic', 'Basic'), ('more', 'More shapes'), ('presets', 'Presets')):
            b = RaisedButton(text, 'tab', font_size='11sp'); b.active = (self.shape_page == key)
            b.bind(on_release=lambda _, k=key: (setattr(self, 'shape_page', k), self._build_tab('shapes'))); row.add_widget(b)
        col.add_widget(row)
        g = GridLayout(cols=4, spacing=dp(6), size_hint_y=1, row_default_height=dp(44), row_force_default=True)
        for label, name in self.PAGES[self.shape_page]:
            payload = ('preset' if self.shape_page == 'presets' else 'shape', name)
            t = DragTile(label, payload, self, font_size='10sp'); t.bind(on_release=lambda _, p=payload: self.add_at_centre(p)); g.add_widget(t)
        col.add_widget(g)

    def panel_xform(self, col):
        names = 'XYZ'; items = []
        for title, prop, step in (('Move', 'pos', .25), ('Spin', 'rot', 15), ('Size', 'scale', .1)):
            for a in range(3):
                def txt(p=prop, a=a, t=title):
                    o = self.scene.selected(); return '%s %s  %s' % (t, names[a], ('%.2f' % getattr(o, p)[a]) if o else '-')
                self.stepper(items, title, txt, lambda p=prop, a=a, s=step: self.nudge(p, a, -s), lambda p=prop, a=a, s=step: self.nudge(p, a, s))
        self.stepper_grid(col, items)
        self.section(col, 'Pierce - make a hole through the shape')
        hi = []
        self.stepper(hi, 'Hole', lambda: 'Hole size  ' + (('%.2f' % self.scene.selected().hole) if self.scene.selected() and self.scene.selected().kind in E.HOLE_KINDS else 'n/a'),
                     lambda: self.nudge_hole(-.1), lambda: self.nudge_hole(.1))
        hi.append(self.btn('', lambda: self.act('axis'), 'teal', ref=lambda: 'Direction: ' + (self.scene.selected().hole_axis if self.scene.selected() else '-')))
        self.stepper_grid(col, hi)
        self.grid(col, [self.btn('Snap', lambda: self.act('snap'), ref=lambda: 'Snap: ' + ('on' if self.view.snap else 'off'), active_fn=lambda: self.view.snap),
                        self.btn('Drop to floor', lambda: self.act('drop'), 'teal'), self.btn('Reset xform', lambda: self.act('reset'))])

    def panel_edit(self, col):
        self.grid(col, [self.btn('Undo', lambda: self.act('undo')), self.btn('Redo', lambda: self.act('redo')),
                        self.btn('Duplicate', lambda: self.act('dup'), 'teal'),
                        self.btn('Delete', lambda: self.act('del'), 'danger'), self.btn('< Prev', lambda: self.act('prev')),
                        self.btn('Next >', lambda: self.act('next')),
                        self.btn('Hide/Show', lambda: self.act('hide')), self.btn('Show all', lambda: self.act('showall')),
                        self.btn('Deselect', lambda: self.act('desel')), self.btn('Focus', lambda: self.act('focus'), 'green')])
        self.section(col, 'Grouping')
        self.grid(col, [self.btn('', lambda: self.act('multi'), ref=lambda: 'Pick multiple: ' + ('on' if self.multi_mode else 'off'), active_fn=lambda: self.multi_mode),
                        self.btn('Group', lambda: self.act('group'), 'teal'), self.btn('Ungroup', lambda: self.act('ungroup'))])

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

    def panel_scene(self, col):
        sc = self.scene
        self.section(col, 'Tap a name to select it  (%d objects)' % len(sc.objects))
        items = []
        for i, o in enumerate(sc.objects):
            b = RaisedButton(('(hidden) ' if not o.visible else '') + o.name + (' [G]' if o.group else ''), 'tool', font_size='10sp')
            b.active = (i == sc.sel); b.bind(on_release=lambda _, i=i: self.select_index(i)); items.append(b)
        if items: self.grid(col, items, cols=2, h=40)
        else: col.add_widget(lbl('No objects yet. Add some from the Shapes tab.', '12sp', DIM, h=40))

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
        self.grid(col, [self.btn('Export GLB', lambda: self.act('export'), 'green'), self.btn('Export game', lambda: self.act('game'), 'green'),
                        self.btn('Import GLB', lambda: self.act('import'), 'teal'), self.btn('Assist', lambda: self.act('assist'), 'teal'),
                        self.btn('Save', lambda: self.act('save')), self.btn('Load', lambda: self.act('load')),
                        self.btn('Demo scene', lambda: self.act('demo')), self.btn('New scene', lambda: self.act('new'), 'danger')])
        col.add_widget(lbl('GLB files go to Downloads/GLORIFY. Export game makes a project zip that GitHub Actions turns into an APK.', '10sp', DIM, h=40))

if __name__ == '__main__':
    GlorifyApp().run()
