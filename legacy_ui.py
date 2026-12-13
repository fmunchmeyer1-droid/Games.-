"""Android alpha: shared controller and optional Kivy UI."""
import json
import rpg151 as expansion
import rpg15 as quests
from pathlib import Path
import rpg07_master as master
import rpg20 as world
import rpg04 as ai
import rpg03 as rooms
import rpg03_1 as access
import rpg03_2 as buildings
import rpg02 as life
import rpg05 as items
import rpg01_1 as core

class Controller:
    def __init__(self, path):
        self.db = world.connect(path)
        self.npc = 'N001'
    def select(self, npc):
        life.profile(self.db, npc)
        self.npc = npc
    def view(self):
        d,n=self.db,self.npc
        room=d.execute('SELECT room FROM position WHERE npc=?',(n,)).fetchone()[0]
        return {'profile':life.profile(d,n),'health':d.execute('SELECT hp FROM health WHERE npc=?',(n,)).fetchone()[0],'room':room,'world':master.status(d,n),
                'neighbors':[r for r,_ in ai.graph(d).get(room,[]) if access.allowed(d,n,r)],
                'furniture':d.execute('SELECT id,kind FROM furniture WHERE room=?',(room,)).fetchall(),
                'shops':d.execute('SELECT building FROM merchant ORDER BY building').fetchall()}
    def execute(self, command):
        p=command.split(); d,n=self.db,self.npc
        if not p: return
        op,*a=p
        if op=='npc' and len(a)==1: self.select(a[0])
        elif op=='tick' and len(a)==1: world.advance(d,int(a[0]))
        elif op=='walk' and len(a)==1:
            if a[0] not in self.view()['neighbors']: raise ValueError('Kein erlaubter Nachbarraum')
            rooms.walk(d,n,a[0])
        elif op=='interact' and len(a)==1: buildings.interact(d,n,a[0])
        elif op=='consume' and len(a)==1: items.consume(d,n,a[0])
        elif op=='craft' and len(a)==1: master.craft(d,n,a[0])
        elif op=='equip' and len(a)==1: master.equip(d,n,a[0])
        elif op in ('use','repair') and len(a)==1: master.use(d,n,a[0],op=='repair')
        elif op in ('buy','sell') and len(a)==3: master.trade(d,n,a[0],a[1],int(a[2]),op=='sell')
        elif op in ('pause','resume') and not a:
            with d: d.execute('UPDATE world_control SET paused=?',(int(op=='pause'),))
        elif op=='study' and len(a)==1: world.study(d,n,a[0])
        elif op=='produce' and not a: world.produce(d,n)
        elif op=='heal' and not a: world.heal(d,n)
        elif op=='quest' and len(a)==2 and a[0] in ('accept','complete'): expansion.quest(d,n,a[1],a[0]=='complete')
        elif op=='research' and len(a)==1: expansion.research(d,n,a[0])
        elif op=='join' and len(a)==1: expansion.join(d,n,a[0])
        elif op=='unequip' and len(a)==1: items.unequip(d,n,a[0])
        elif op=='verify' and not a: return world.verify(d)
        else: raise ValueError('Unbekannter Befehl oder falsche Parameter')
    def close(self): self.db.close()


PAGES=('Welt','NPC','Gebäude','Inventar','Handel','Skills','Quests','Forschung','Konsole')

def page_data(c,page,search=''):
    d,n=c.db,c.npc
    def rows(sql,args=()): return d.execute(sql,args).fetchall()
    def entry(text,*actions): return (str(text),actions)
    p=life.profile(d,n); room=rows('SELECT room FROM position WHERE npc=?',(n,))[0][0]
    out=[]
    if page=='Welt':
        minute=rows('SELECT minute FROM clock')[0][0]; paused=rows('SELECT paused FROM world_control')[0][0]
        out=[entry(f'Tag {minute//1440+1} · {minute//60%24:02d}:{minute%60:02d} · '+('Pausiert' if paused else 'Bereit'),('Pause','pause'),('Fortsetzen','resume')),entry('Simulation',('1 Stunde','tick 1'),('24 Stunden','tick 24'))]
        for table in ('npc','building','item','module'): out.append(entry(f'{table}: {rows("SELECT count(*) FROM "+table)[0][0]}'))
    elif page=='NPC':
        out=[entry(f'{p["name"]} · {n} · {p["job"]}\nGeld: {p["money"]} | Hunger: {p["hunger"]} | Energie: {p["energy"]}\nWohnung: {p["home"]} · {room}'),entry('Gesundheit: '+str(rows('SELECT hp FROM health WHERE npc=?',(n,))[0][0]),('Behandeln','heal'))]
        out += [entry(f'{i} · {name}',('Auswählen','npc '+i)) for i,name in rows('SELECT id,name FROM npc ORDER BY id')]
    elif page=='Gebäude':
        out=[entry('Aktueller Raum: '+room)]
        out += [entry(r,('Betreten','walk '+r)) for r,_ in ai.graph(d).get(room,[]) if access.allowed(d,n,r)]
        out += [entry(k+' · '+f,('Benutzen','interact '+f)) for f,k in rows('SELECT id,kind FROM furniture WHERE room=?',(room,))]
        out += [entry(f'{b} · {k} · Zustand {v}%') for b,k,v in rows('SELECT id,kind,condition FROM building JOIN building_state ON building=id ORDER BY id')]
    elif page=='Inventar':
        for i,name,q,slot in rows('SELECT item.id,name,qty,slot FROM inventory JOIN item ON item.id=inventory.item WHERE npc=?',(n,)):
            a=[]
            if i in ('food','water'): a.append(('Verbrauchen','consume '+i))
            if slot: a.append(('Ausrüsten','equip '+i))
            out.append(entry(f'{name} · {q} Stück',*a))
        for slot,i,dur in rows('SELECT slot,item,durability FROM equipment JOIN condition USING(npc,slot) WHERE npc=?',(n,)):
            out.append(entry(f'{slot}: {i} · {dur}%',('Nutzen','use '+slot),('Reparieren','repair '+slot),('Ablegen','unequip '+slot)))
        out += [entry('Rezept: '+i,('Herstellen','craft '+i)) for i in master.RECIPES]
        out.append(entry('Industrie',('Produzieren','produce')))
        out += [entry(f'Katalog: {i} · {name}') for i,name in rows('SELECT id,name FROM item ORDER BY id')]
    elif page=='Handel':
        for b,i,q in rows('SELECT building,item,qty FROM stock ORDER BY building,item'):
            if i not in master.PRICES: continue
            price=expansion.quote(d,b,i)
            out.append(entry(f'{b} · {i} · Bestand {q} · Kauf {price} / Verkauf {max(1,price//2)}',('Kaufen 1',f'buy {b} {i} 1'),('Verkaufen 1',f'sell {b} {i} 1')))
    elif page=='Skills':
        out=[entry(f'{s} · {x} XP · Level {1+x//100}') for s,x in rows('SELECT name,xp FROM skill WHERE npc=?',(n,))]
        out += [entry(s,('Lernen','study '+s)) for s in ('engineering','medicine','logistics')]
    elif page=='Quests':
        state=dict(rows('SELECT name,done FROM quest WHERE npc=?',(n,)))
        out=[entry(f'{q} · '+('Abgeschlossen' if state.get(q)==1 else 'Aktiv' if q in state else 'Verfügbar'), *((('Abgeben','quest complete '+q),) if state.get(q)==0 else () if state.get(q)==1 else (('Annehmen','quest accept '+q),))) for q in expansion.QUEST]
    elif page=='Forschung':
        done={x[0] for x in rows('SELECT tech FROM research WHERE npc=?',(n,))}
        out=[entry(t+(' · Erforscht' if t in done else ''), *((('Erforschen','research '+t),) if t not in done else ())) for t in ('materials','electronics',*expansion.TECH)]
        out += [entry('Fraktion: '+f,('Beitreten','join '+f)) for f, in rows('SELECT id FROM faction')]
    elif page=='Konsole': out=[entry('Datenbankdiagnose',('Prüfen','verify'))]
    else: raise ValueError('Unbekannte Ansicht')
    return [e for e in out if search.casefold() in e[0].casefold()]

def run():
    from kivy.app import App
    from kivy.metrics import dp
    from kivy.uix.boxlayout import BoxLayout
    from kivy.uix.gridlayout import GridLayout
    from kivy.uix.button import Button
    from kivy.uix.label import Label
    from kivy.uix.scrollview import ScrollView
    from kivy.uix.textinput import TextInput
    from kivy.core.window import Window
    class Nexus(App):
        def build(self):
            Window.clearcolor=(.055,.085,.12,1)
            self.c=Controller(str(Path(self.user_data_dir)/'world20.db')); self.page='Welt'; self.offset=0
            root=BoxLayout(orientation='vertical',padding=dp(8),spacing=dp(5))
            self.header=Label(text='NEXUS / 0.20.1',size_hint_y=None,height=dp(42)); root.add_widget(self.header)
            nav=GridLayout(cols=3,size_hint_y=None,height=dp(132),spacing=dp(3))
            for p in PAGES: nav.add_widget(self.button(p,lambda p=p:self.switch(p)))
            root.add_widget(nav)
            self.search=TextInput(hint_text='Ansicht durchsuchen',multiline=False,size_hint_y=None,height=dp(42)); self.search.bind(text=lambda *_:self.filter()); root.add_widget(self.search)
            self.message=Label(text='',size_hint_y=None,height=dp(52)); self.message.bind(size=lambda w,s:setattr(w,'text_size',s)); root.add_widget(self.message)
            self.scroll=ScrollView(); self.panel=BoxLayout(orientation='vertical',size_hint_y=None,spacing=dp(5)); self.panel.bind(minimum_height=self.panel.setter('height')); self.scroll.add_widget(self.panel); root.add_widget(self.scroll)
            pager=BoxLayout(size_hint_y=None,height=dp(44)); pager.add_widget(self.button('Zurück',lambda:self.paginate(-1))); self.count=Label(); pager.add_widget(self.count); pager.add_widget(self.button('Weiter',lambda:self.paginate(1))); root.add_widget(pager)
            cmd=BoxLayout(size_hint_y=None,height=dp(48)); self.command=TextInput(multiline=False,hint_text='Entwicklerbefehl'); cmd.add_widget(self.command); cmd.add_widget(self.button('OK',lambda:self.act(self.command.text))); root.add_widget(cmd)
            self.refresh(); return root
        def button(self,text,fn):
            b=Button(text=text,background_normal='',background_color=(.12,.28,.39,1)); b.bind(on_release=lambda *_:fn()); return b
        def switch(self,p): self.page=p; self.offset=0; self.search.text=''; self.refresh()
        def filter(self): self.offset=0; self.refresh()
        def paginate(self,delta): self.offset=max(0,self.offset+delta*20); self.refresh()
        def act(self,cmd):
            try:
                result=self.c.execute(cmd); self.message.text='OK: '+cmd+((' · '+str(result)) if result is not None else '')
            except Exception as e: self.message.text=str(e)
            self.refresh()
        def refresh(self):
            self.header.text=f'NEXUS / {self.page} / {self.c.npc}'
            data=page_data(self.c,self.page,self.search.text); self.offset=min(self.offset,max(0,(len(data)-1)//20*20)); self.panel.clear_widgets()
            self.count.text=f'{self.offset+1 if data else 0}–{min(self.offset+20,len(data))} / {len(data)}'
            for text,actions in data[self.offset:self.offset+20]:
                w=Label(text=text,size_hint_y=None,halign='left',valign='middle'); w.bind(width=lambda obj,x:setattr(obj,'text_size',(x-dp(12),None))); w.bind(texture_size=lambda obj,x:setattr(obj,'height',max(dp(40),x[1]+dp(12)))); self.panel.add_widget(w)
                if actions:
                    bar=BoxLayout(size_hint_y=None,height=dp(46),spacing=dp(4))
                    for label,cmd in actions: bar.add_widget(self.button(label,lambda cmd=cmd:self.act(cmd)))
                    self.panel.add_widget(bar)
            self.scroll.scroll_y=1
        def on_stop(self): self.c.close()
    Nexus().run()
if __name__=='__main__': run()
