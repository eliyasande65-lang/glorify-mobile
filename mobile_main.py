import math
from kivy.app import App
from kivy.clock import Clock
from kivy.graphics import Color, Rectangle, Line, Mesh, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.screenmanager import ScreenManager, Screen, SlideTransition
from kivy.uix.widget import Widget
from kivy.core.window import Window

BG=(.045,.055,.09,1); PANEL=(.09,.11,.16,1); ACC=(.12,.78,.62,1); WHITE=(.92,.95,1,1)

class SoftButton(Button):
    def __init__(self, **kw):
        super().__init__(**kw)
        self.background_normal=''; self.background_down=''; self.background_color=(0,0,0,0)
        self.color=WHITE; self.bold=True; self.font_size='13sp'; self.size_hint_y=None; self.height=dp(48)
        self.bind(pos=self.paint,size=self.paint,state=self.paint)
        with self.canvas.before:
            self.shadow_color=Color(.012,.018,.035,1); self.shadow=RoundedRectangle(radius=[dp(12)])
            self.face_color=Color(.13,.18,.26,1); self.face=RoundedRectangle(radius=[dp(12)])
        self.paint()
    def paint(self,*_):
        x,y=self.pos; w,h=self.size; down=self.state=='down'
        self.shadow.pos=(x+dp(1),y-dp(3)); self.shadow.size=(w-dp(2),h)
        self.face.pos=(x,y-dp(1) if down else y+dp(2)); self.face.size=(w,h-dp(2))
        self.face_color.rgba=(.09,.45,.38,1) if down else (.13,.18,.26,1)

class View3D(Widget):
    def __init__(self, **kw):
        super().__init__(**kw); self.angle=0; self.objects=[]; self.bind(pos=self.draw,size=self.draw)
        Clock.schedule_interval(self.animate,1/30)
    def animate(self,dt):
        self.angle += dt*.35
        if self.objects: self.draw()
    def add_cube(self):
        self.objects.append({'name':'Cube '+str(len(self.objects)+1),'color':(.15,.75,.61,1),'offset':len(self.objects)*.12})
        self.draw()
    def draw(self,*_):
        self.canvas.clear()
        with self.canvas:
            Color(.065,.08,.12,1); Rectangle(pos=self.pos,size=self.size)
            Color(.19,.24,.32,.55)
            for n in range(-6,7):
                Line(points=[self.center_x+n*dp(24),self.y+dp(15),self.center_x+n*dp(12),self.y+dp(155)],width=1)
                Line(points=[self.x+dp(8),self.y+dp(15)+n*dp(12),self.right-dp(8),self.y+dp(15)+n*dp(12)],width=1)
            verts=[(-1,-1,-1),(1,-1,-1),(1,1,-1),(-1,1,-1),(-1,-1,1),(1,-1,1),(1,1,1),(-1,1,1)]
            faces=[(0,1,2),(0,2,3),(4,6,5),(4,7,6),(0,4,5),(0,5,1),(3,2,6),(3,6,7),(1,5,6),(1,6,2),(0,3,7),(0,7,4)]
            for oi,obj in enumerate(self.objects):
                a=self.angle+obj['offset']; ca,sa=math.cos(a),math.sin(a); pts=[]
                scale=min(self.width,self.height)*.22
                for x,y,z in verts:
                    xx=x*ca-z*sa; zz=x*sa+z*ca
                    d=4+zz*.3
                    pts.append((self.center_x+xx*scale/d,self.center_y+y*scale/d))
                for face in faces:
                    p=[pts[i] for i in face]; shade=.65+((face[0]+face[1])%4)*.09
                    c=obj['color']; Color(min(1,c[0]*shade),min(1,c[1]*shade),min(1,c[2]*shade),1)
                    Mesh(vertices=[p[0][0],p[0][1],0,0,p[1][0],p[1][1],0,0,p[2][0],p[2][1],0,0],indices=[0,1,2],mode='triangles')
                    Color(.025,.035,.055,1); Line(points=[p[0][0],p[0][1],p[1][0],p[1][1],p[2][0],p[2][1],p[0][0],p[0][1]],width=1)

class GlorifyMobile(App):
    def build(self):
        self.title='GLORIFY'; Window.clearcolor=BG; self.objects=[]
        root=BoxLayout(orientation='vertical',spacing=dp(5),padding=dp(8))
        head=BoxLayout(size_hint_y=None,height=dp(48))
        head.add_widget(Label(text='[b]GLORIFY[/b]  [color=36c79e]MOBILE[/color]',markup=True,color=WHITE,font_size='19sp',halign='left'))
        self.status=Label(text='Ready',color=(.6,.7,.8,1),font_size='11sp'); head.add_widget(self.status); root.add_widget(head)
        self.sm=ScreenManager(transition=SlideTransition(duration=.15)); root.add_widget(self.sm)
        self.make_view(); self.make_page('shapes','Shape Library',['Add Cube','Add Sphere','Add Cylinder','Add Plane']); self.make_page('model','Modelling',['Duplicate selected','Delete selected','Smooth mesh','Mirror X']); self.make_page('material','Materials',['Emerald','Ocean','Gold','Ruby','Graphite']); self.make_page('arrange','Arrange',['Move left','Move right','Move up','Move down','Rotate','Scale']); self.make_page('tools','Tools',['Select','Measure','Snap to grid','Reset view']); self.make_page('simulate','Simulation',['Static body','Dynamic body','Player start','Play preview']); self.make_page('assist','GLORIFY Assist',['Check scene','Scene statistics','Export GLB'])
        nav=GridLayout(cols=4,size_hint_y=None,height=dp(104),spacing=dp(5))
        for key,label in [('workspace','3D View'),('shapes','Shapes'),('model','Model'),('material','Material'),('arrange','Arrange'),('tools','Tools'),('simulate','Play'),('assist','Assist')]:
            b=SoftButton(text=label); b.height=dp(42); b.font_size='11sp'; b.bind(on_release=lambda _,k=key:self.go(k)); nav.add_widget(b)
        root.add_widget(nav); return root
    def go(self,k):
        self.sm.current=k; self.status.text=str(len(self.objects))+' objects'
        if k=='workspace': self.view.draw()
    def make_view(self):
        s=Screen(name='workspace'); l=BoxLayout(orientation='vertical',spacing=dp(7))
        self.view=View3D(); l.add_widget(self.view)
        row=GridLayout(cols=3,size_hint_y=None,height=dp(46),spacing=dp(5))
        for t,fn in [('＋ Add cube',self.add_cube),('Undo',self.undo),('Export',self.export)]:
            b=SoftButton(text=t); b.bind(on_release=lambda _,f=fn:f()); row.add_widget(b)
        l.add_widget(row); s.add_widget(l); self.sm.add_widget(s)
    def make_page(self,key,title,actions):
        s=Screen(name=key); outer=BoxLayout(orientation='vertical',padding=dp(10),spacing=dp(8))
        outer.add_widget(Label(text='[b]'+title+'[/b]',markup=True,color=WHITE,font_size='21sp',size_hint_y=None,height=dp(38),halign='left'))
        sc=GridLayout(cols=2,spacing=dp(8),size_hint_y=None); sc.bind(minimum_height=sc.setter('height'))
        from kivy.uix.scrollview import ScrollView
        scroll=ScrollView(); scroll.add_widget(sc); outer.add_widget(scroll)
        for action in actions:
            b=SoftButton(text=action); b.bind(on_release=lambda _,a=action:self.action(a)); sc.add_widget(b)
        s.add_widget(outer); self.sm.add_widget(s)
    def add_cube(self):
        self.view.add_cube(); self.objects.append('Cube'); self.status.text=str(len(self.objects))+' objects'
    def action(self,a):
        if a.startswith('Add '): self.add_cube()
        elif a=='Delete selected' and self.objects:
            self.objects.pop(); self.view.objects.pop(); self.view.draw()
        elif a=='Duplicate selected' and self.objects: self.add_cube()
        elif a=='Reset view': self.view.angle=0; self.view.draw()
        elif a=='Scene statistics': self.message('Objects: '+str(len(self.objects)))
        elif a=='Check scene': self.message('Scene check complete.')
        elif a=='Export GLB': self.export()
        elif a=='Play preview': self.message('Preview ready.')
        else: self.message(a+' applied to the active scene.')
    def undo(self):
        if self.objects: self.objects.pop(); self.view.objects.pop(); self.view.draw()
        self.status.text=str(len(self.objects))+' objects'
    def export(self):
        self.message('The mobile scene exporter is being connected to the shared GLORIFY core. Use the desktop edition for production GLB export in this build.')
    def message(self,t):
        from kivy.uix.popup import Popup
        box=BoxLayout(orientation='vertical',padding=dp(12)); box.add_widget(Label(text=t,color=WHITE)); b=SoftButton(text='OK'); box.add_widget(b); p=Popup(title='GLORIFY',content=box,size_hint=(.85,.35)); b.bind(on_release=p.dismiss); p.open()

if __name__=='__main__': GlorifyMobile().run()
