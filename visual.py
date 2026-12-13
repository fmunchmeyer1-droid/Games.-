import rpg04 as ai
import rpg03_1 as access

def snapshot(c):
 d,n=c.db,c.npc
 room,b=d.execute('SELECT room,building FROM position JOIN room ON room=id WHERE npc=?',(n,)).fetchone()
 buildings=d.execute('SELECT id,kind,x,y FROM building JOIN coords ON building=id ORDER BY id').fetchall()
 occupants=d.execute('SELECT npc,room,building FROM position JOIN room ON room=id ORDER BY npc').fetchall()
 nodes=d.execute('SELECT id,kind FROM room WHERE building IS ? ORDER BY id',(b,)).fetchall()
 edges=d.execute('SELECT a,b,state FROM door ORDER BY id').fetchall()
 allowed=[r for r,_ in ai.graph(d).get(room,[]) if access.allowed(d,n,r)]
 return dict(room=room,building=b,buildings=buildings,occupants=occupants,nodes=nodes,edges=edges,allowed=allowed)

def step_toward(c,target):
 s=snapshot(c); path=ai.route(c.db,c.npc,s['room'],target)
 if path is None: raise ValueError('Kein zugänglicher Weg')
 if path: c.execute('walk '+path[0][0])
 return len(path)

def inventory(c):
 return c.db.execute('SELECT item.id,name,qty,item.slot,equipment.slot FROM inventory JOIN item ON item.id=inventory.item LEFT JOIN equipment ON equipment.npc=inventory.npc AND equipment.item=item.id WHERE inventory.npc=? ORDER BY item.id',(c.npc,)).fetchall()

def hud(c):
 d,n=c.db,c.npc; p=c.view()['profile']; minute=d.execute('SELECT minute FROM clock').fetchone()[0]
 return dict(name=p['name'],money=p['money'],hunger=p['hunger'],energy=p['energy'],hp=d.execute('SELECT hp FROM health WHERE npc=?',(n,)).fetchone()[0],minute=minute)
