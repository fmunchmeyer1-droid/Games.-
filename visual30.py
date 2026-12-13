from legacy_ui import Controller as Legacy
import rpg30
from visual import snapshot, hud, inventory, step_toward
import rpg04 as ai
class Controller(Legacy):
    def __init__(self,path): self.db=rpg30.connect(path); self.npc='N001'
    def execute(self,command):
        p=command.split()
        if not p:return
        if p[0]=='tick' and len(p)==2:return rpg30.advance(self.db,int(p[1]))
        if p==['verify']:return rpg30.verify(self.db)
        if p[0]=='walk' and len(p)==2:
            try: super().execute(command)
            except ValueError:
                with self.db:self.db.execute('INSERT INTO security_log(npc,detail) VALUES(?,?)',(self.npc,'Denied movement'))
                raise
            return rpg30.record_step(self.db,self.npc)
        return super().execute(command)
    def target_room(self,building):
        s=snapshot(self); paths=[]
        for r, in self.db.execute('SELECT id FROM room WHERE building=?',(building,)):
            p=ai.route(self.db,self.npc,s['room'],r)
            if p is not None:paths.append((len(p),r))
        if not paths:raise ValueError('Gebäude nicht erreichbar')
        return min(paths)[1]
    def direction(self,dx,dy):
        s=snapshot(self); nodes=[r for r,k in s['nodes']]; origin=s['room']; idx=nodes.index(origin); x,y=idx%5,idx//5
        candidates=[]
        for r in s['allowed']:
            if r not in nodes:continue
            j=nodes.index(r); vx,vy=j%5-x,y-j//5
            dot=vx*dx+vy*dy
            if dot>0:candidates.append((-(dot/(vx*vx+vy*vy)**.5),r))
        if candidates:self.execute('walk '+min(candidates)[1]);return True
        return False
    def hud(self):
        h=hud(self);h['thirst']=self.db.execute('SELECT thirst FROM needs WHERE npc=?',(self.npc,)).fetchone()[0];h['weather']=self.db.execute('SELECT weather FROM climate').fetchone()[0];return h
