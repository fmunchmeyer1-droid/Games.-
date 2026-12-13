from merge_ui import PAGES, page_data, Controller, paginate
from visual import snapshot, step_toward, inventory, hud
from pathlib import Path

def run():
 from kivy.app import App
 from kivy.clock import Clock
 from kivy.metrics import dp
 from kivy.graphics import Color, Rectangle, Ellipse, Line
 from kivy.uix.widget import Widget
 from kivy.uix.boxlayout import BoxLayout
 from kivy.uix.gridlayout import GridLayout
 from kivy.uix.button import Button
 from kivy.uix.label import Label
 from kivy.uix.scrollview import ScrollView
 from kivy.uix.textinput import TextInput
 from kivy.uix.progressbar import ProgressBar
 from kivy.core.window import Window
 class Map(Widget):
  def __init__(self,app,city,**kw):
   super().__init__(**kw); self.app=app; self.city=city; self.hits=[]; self.bind(pos=self.draw,size=self.draw)
  def draw(self,*_):
   s=snapshot(self.app.c); self.hits=[]; self.canvas.clear(); x,y=self.pos; w,h=self.size
   if w<10 or h<10:return
   if self.city:
    data=[(i,k,a/20,b/20) for i,k,a,b in s['buildings']]; cols=10; rows=max(1,1+max((v[3] for v in data),default=0))
   else:
    cols=5; data=[(i,k,j%cols,j//cols) for j,(i,k) in enumerate(s['nodes'])]; rows=max(1,(len(data)+cols-1)//cols)
   cw=w/cols; ch=h/rows; centers={}
   with self.canvas:
    Color(.07,.12,.17); Rectangle(pos=self.pos,size=self.size)
    for i,k,a,b in data:
     px=x+a*cw; py=y+h-(b+1)*ch; centers[i]=(px+cw/2,py+ch/2)
     self.hits.append((px,py,cw,ch,i))
    if not self.city:
     for a,b,state in s['edges']:
      if a in centers and b in centers:
       Color(.8,.3,.3) if state=='locked' else Color(.35,.6,.65); Line(points=[*centers[a],*centers[b]],width=1.5)
    for i,k,a,b in data:
     px,py=centers[i]; selected=i==(s['building'] if self.city else s['room'])
     Color(.2,.7,.55) if selected else Color(.24,.38,.52); Rectangle(pos=(px-cw*.32,py-ch*.32),size=(cw*.64,ch*.64))
     Color(.65,.75,.8); Line(rectangle=(px-cw*.32,py-ch*.32,cw*.64,ch*.64),width=1)
     Color(.18,.24,.3); Rectangle(pos=(px-cw*.08,py-ch*.32),size=(cw*.16,ch*.19))
     people=[n for n,r,b in s['occupants'] if (b if self.city else r)==i]
     for j,n in enumerate(people[:8]):
      Color(1,.8,.25) if n==self.app.c.npc else Color(.8,.9,1); z=min(cw,ch)*.12; Ellipse(pos=(px-cw*.25+(j%4)*z*1.3,py-ch*.2+(j//4)*z*1.3),size=(z,z))
  def on_touch_down(self,touch):
   if not self.collide_point(*touch.pos):return super().on_touch_down(touch)
   for x,y,w,h,i in self.hits:
    if x<=touch.x<x+w and y<=touch.y<y+h:
     self.app.target=i; self.app.message.text='Ziel: '+i; return True
   return True
 class Nexus(App):
  def button(self,t,fn):
   b=Button(text=t,background_normal='',background_color=(.12,.29,.4,1)); b.bind(on_release=lambda *_:fn()); return b
  def build(self):
   Window.clearcolor=(.05,.08,.12,1); self.c=Controller(str(Path(self.user_data_dir)/'world30.db')); self.page='Stadt'; self.target=None; self.motion=None; self.offset=0
   root=BoxLayout(orientation='vertical',padding=dp(8),spacing=dp(5)); self.head=Label(size_hint_y=None,height=dp(36)); root.add_widget(self.head)
   self.bars=BoxLayout(size_hint_y=None,height=dp(44)); self.meters=[]
   for name in ('HP','Energie','Hunger','Durst'):
    col=BoxLayout(orientation='vertical'); col.add_widget(Label(text=name)); bar=ProgressBar(max=100); col.add_widget(bar); self.meters.append(bar); self.bars.add_widget(col)
   root.add_widget(self.bars); nav=GridLayout(cols=4,size_hint_y=None,height=dp(176),spacing=dp(3))
   for p in ('Stadt','Räume','Slots',*PAGES):nav.add_widget(self.button(p,lambda p=p:self.switch(p)))
   root.add_widget(nav); self.search=TextInput(hint_text='Suche',multiline=False,size_hint_y=None,height=dp(40)); root.add_widget(self.search); self.message=Label(size_hint_y=None,height=dp(40)); root.add_widget(self.message)
   self.body=BoxLayout(orientation='vertical'); root.add_widget(self.body)
   cmd=BoxLayout(size_hint_y=None,height=dp(48)); self.command=TextInput(multiline=False,hint_text='Befehl'); cmd.add_widget(self.command); cmd.add_widget(self.button('OK',lambda:self.act(self.command.text))); root.add_widget(cmd); self.search.bind(text=lambda *_:self.filter()); self.refresh(); return root
  def switch(self,p):self.page=p; self.target=None; self.offset=0; self.search.text=''; self.refresh()
  def filter(self):self.offset=0; self.refresh()
  def paginate(self,delta):self.offset+=delta*20; self.refresh()
  def act(self,cmd):
   try:
    result=self.c.execute(cmd); self.message.text='OK: '+cmd+(' | '+str(result) if result is not None else '')
   except Exception as e:self.message.text=str(e)
   self.refresh()
  def move(self):
   try:
    if not self.target:raise ValueError('Bitte Ziel antippen')
    target=self.target
    if self.page=='Stadt':
     candidates=self.c.db.execute('SELECT id FROM room WHERE building=? ORDER BY id',(target,)).fetchall()
     import rpg04 as ai
     s=snapshot(self.c); paths=[(len(p),r) for r, in candidates if (p:=ai.route(self.c.db,self.c.npc,s['room'],r)) is not None]
     if not paths:raise ValueError('Gebäude nicht erreichbar')
     target=min(paths)[1]
    remaining=step_toward(self.c,target); self.message.text=f'Weg: {max(0,remaining-1)} Schritte verbleiben'
   except Exception as e:self.message.text=str(e)
   self.refresh()
  def stop_motion(self):
   if self.motion:self.motion.cancel();self.motion=None
  def start_motion(self,dx,dy):
   self.stop_motion()
   def step(_):
    try:
     if self.c.direction(dx,dy):
      for w in self.body.children:
       if isinstance(w,Map):w.draw()
    except Exception as e:self.message.text=str(e);self.stop_motion()
   step(0);self.motion=Clock.schedule_interval(step,.35)
  def refresh(self):
   self.stop_motion()
   h=self.c.hud(); self.head.text=f"{h['name']} | Tag {h['minute']//1440+1} {h['minute']//60%24:02d}:00 | {h['money']} G | {h['weather']}"
   for bar,key in zip(self.meters,('hp','energy','hunger','thirst')):bar.value=h[key]
   self.body.clear_widgets()
   if self.page in ('Stadt','Räume'):
    self.body.add_widget(Map(self,self.page=='Stadt'));
    if self.page=='Räume':
     controls=BoxLayout(size_hint_y=None,height=dp(48))
     for label,dx,dy in [('←',-1,0),('↑',0,1),('↓',0,-1),('→',1,0)]:
      btn=Button(text=label);btn.bind(on_press=lambda _,dx=dx,dy=dy:self.start_motion(dx,dy),on_release=lambda *_:self.stop_motion());controls.add_widget(btn)
     self.body.add_widget(controls)
    b=self.button('Ein Schritt zum Ziel',self.move); b.size_hint_y=None;b.height=dp(48);self.body.add_widget(b);return
   scroll=ScrollView(); grid=GridLayout(cols=2 if self.page=='Slots' else 1,size_hint_y=None,spacing=dp(5));grid.bind(minimum_height=grid.setter('height'));scroll.add_widget(grid);self.body.add_widget(scroll)
   data,self.offset,total=paginate(page_data(self.c,self.page,self.search.text),self.offset)
   pager=BoxLayout(size_hint_y=None,height=dp(40)); pager.add_widget(self.button('Zurück',lambda:self.paginate(-1))); pager.add_widget(Label(text=f'{self.offset+1 if total else 0}–{min(self.offset+20,total)} / {total}')); pager.add_widget(self.button('Weiter',lambda:self.paginate(1))); self.body.add_widget(pager)
   for text,actions in data:
    tile=BoxLayout(orientation='vertical',size_hint_y=None,height=dp(70+44*len(actions))); lab=Label(text=text,halign='center');lab.bind(size=lambda o,s:setattr(o,'text_size',s));tile.add_widget(lab)
    for label,cmd in actions:tile.add_widget(self.button(label,lambda cmd=cmd:self.act(cmd)))
    grid.add_widget(tile)
  def on_stop(self):self.stop_motion();self.c.close()
 Nexus().run()
if __name__=='__main__':run()
