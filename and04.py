from visual import snapshot,step_toward
import rpg04

def waypoint(c,target,city=False):
 s=snapshot(c); rooms=[r for r, in c.db.execute('select id from room where building=?',(target,))] if city else [target]
 paths=[(len(p),r) for r in rooms if (p:=rpg04.route(c.db,c.npc,s['room'],r)) is not None]
 if not paths:raise ValueError('Kein zugänglicher Weg')
 return min(paths)[1]
def minimap(c):
 s=snapshot(c); return [(i,x,y,i==s['building']) for i,k,x,y in s['buildings']]
