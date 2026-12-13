"""RPG04: deterministic autonomous agents, transactional hourly ticks."""
import argparse, json, sqlite3, tempfile
from collections import deque, Counter
from pathlib import Path
import rpg03_2 as old
import rpg03_1 as access
import rpg01 as base
import rpg01_1 as core
import rpg02 as life
import rpg03 as rooms

def connect(path):
    with sqlite3.connect(path) as probe: v=probe.execute('PRAGMA user_version').fetchone()[0]
    probe.close()
    if v>6: raise ValueError('Unsupported schema')
    db=old.connect(path) if v<6 else base.connect(path)
    with db:
        db.execute('CREATE TABLE IF NOT EXISTS agent(npc TEXT PRIMARY KEY REFERENCES npc(id), diligence INTEGER NOT NULL CHECK(diligence BETWEEN 0 AND 100), curiosity INTEGER NOT NULL CHECK(curiosity BETWEEN 0 AND 100), goal TEXT NOT NULL, target TEXT REFERENCES room(id), blocked INTEGER NOT NULL DEFAULT 0, worked INTEGER NOT NULL DEFAULT 0)')
        db.execute('PRAGMA user_version=6')
    return db

def seed(db):
    old.seed(db)
    with db:
        for i,(n,) in enumerate(db.execute('SELECT id FROM npc ORDER BY id').fetchall()):
            db.execute('INSERT OR IGNORE INTO agent VALUES(?,?,?,\'home\',NULL,0,0)',(n,40+i%61,30+(i*7)%71))

def graph(db):
    g={}
    for d,a,b in db.execute("SELECT id,a,b FROM door WHERE state!='locked' ORDER BY id"):
        g.setdefault(a,[]).append((b,d)); g.setdefault(b,[]).append((a,d))
    return g

def route(db,n,start,target,g=None):
    if g is None: g=graph(db)
    q=deque([(start,[])]); seen={start}
    while q:
        here,path=q.popleft()
        if here==target: return path
        for nxt,d in g.get(here,[]):
            if nxt not in seen and access.allowed(db,n,nxt):
                seen.add(nxt); q.append((nxt,path+[(nxt,d)]))
    return None

def tick(db):
    with db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('UPDATE clock SET minute=minute+60')
        hour=db.execute('SELECT minute FROM clock').fetchone()[0]//60%24
        g=graph(db)
        rows=db.execute('SELECT p.npc,p.household,p.workplace,p.money,p.hunger,p.energy,a.diligence,a.curiosity,pos.room FROM profile p JOIN agent a USING(npc) JOIN position pos USING(npc) ORDER BY p.npc').fetchall()
        for n,home,work,m,h,e,d,c,start in rows:
            h=min(100,h+4); e=max(0,e-3)
            shop=db.execute("SELECT building FROM service JOIN building ON building.id=service.building WHERE kind='shop' AND opens<=? AND closes>? ORDER BY building LIMIT 1",(hour,hour)).fetchone()
            choices=[(10,'home',home),(c//5 if 17<=hour<22 else 0,'explore','STREET'),(110 if hour<6 or hour>=23 else 100-e,'sleep',home),(h+25 if h>=60 and m>=5 else 0,'eat',home),(h if h>=45 and m>=5 and shop else 0,'shop',shop[0]+'-work' if shop else home),(65-e if e<55 else 0,'rest',home)]
            if work and 9<=hour<17: choices.append((60+d//3,'work',work+'-work'))
            choices.sort(key=lambda x:-x[0]); desired=choices[0][1]; blocked=0
            for score,goal,target in choices:
                if score<=0: continue
                path=route(db,n,start,target,g)
                if path is not None: break
                blocked+=1
            else: goal,target,path='blocked',start,[]
            # One logical edge per hour; no teleportation or nested commits.
            if path:
                nxt,door=path[0]; db.execute("UPDATE door SET state='open' WHERE id=?",(door,)); db.execute('UPDATE position SET room=? WHERE npc=?',(nxt,n)); core.emit(db,'room_entered',{'npc':n,'from':start,'to':nxt}); start=nxt
            activity='travel' if start!=target else goal
            worked=0
            if start==target:
                if goal=='sleep': e=min(100,e+20)
                elif goal=='rest': e=min(100,e+8)
                elif goal in ('eat','shop') and m>=5: m-=5; h=max(0,h-25)
                elif goal=='work': m+=10; worked=1
            db.execute('UPDATE profile SET money=?,hunger=?,energy=?,activity=? WHERE npc=?',(m,h,e,activity,n))
            db.execute('UPDATE agent SET goal=?,target=?,blocked=blocked+?,worked=worked+? WHERE npc=?',(goal,target,blocked,worked,n))
        core.emit(db,'agent_tick',{'hour':hour,'agents':len(rows)})

def advance(db,hours):
    if type(hours) is not int or not 1<=hours<=168: raise ValueError('1–168 hours required')
    for _ in range(hours): tick(db)

def verify(db):
    r=old.verify(db); count=db.execute('SELECT count(*) FROM agent').fetchone()[0]
    if count!=r['counts']['npc'] or db.execute('PRAGMA foreign_key_check').fetchone(): raise RuntimeError('Agent integrity failure')
    r.update(version='0.4.0',agents=count,activities=dict(db.execute('SELECT activity,count(*) FROM profile GROUP BY activity'))); return r

def test():
    old.test()
    with tempfile.TemporaryDirectory() as t:
        p=Path(t)/'world.db'; db=old.connect(p); old.seed(db); db.close(); db=connect(p); seed(db); seed(db); assert verify(db)['agents']==100; print('PASS agent migration and idempotence')
        assert route(db,'N001','APT-N001','APT-N002') is None; assert route(db,'N001','APT-N001','STREET'); print('PASS private room navigation')
        rooms.set_door(db,'B001-entry','locked'); assert route(db,'N001','APT-N001','STREET') is None; rooms.set_door(db,'B001-entry','closed'); print('PASS locked path rejection')
        advance(db,24); r=verify(db); assert db.execute('SELECT sum(worked) FROM agent').fetchone()[0]>0; assert db.execute('SELECT count(*) FROM event WHERE kind="room_entered"').fetchone()[0]>0; print('PASS autonomous daily travel and paid work')
        assert not db.execute('SELECT 1 FROM profile WHERE hunger NOT BETWEEN 0 AND 100 OR energy NOT BETWEEN 0 AND 100 OR money<0').fetchone(); print('PASS bounded needs and balances')
        snapshot=db.execute('SELECT * FROM agent ORDER BY npc').fetchall(); db.close(); db=connect(p); seed(db); assert snapshot==db.execute('SELECT * FROM agent ORDER BY npc').fetchall(); verify(db); print('PASS persistent agent state')
        before=db.execute('SELECT minute FROM clock').fetchone();
        try: advance(db,0)
        except ValueError: pass
        else: raise AssertionError('Invalid duration')
        assert before==db.execute('SELECT minute FROM clock').fetchone(); db.close(); print('PASS invalid duration rejection')

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--db',default='living_world.db'); p.add_argument('--test',action='store_true'); p.add_argument('--advance',type=int,metavar='HOURS'); p.add_argument('--npc'); p.add_argument('--backup'); p.add_argument('--door',nargs=2); a=p.parse_args()
    if a.test: test(); return
    db=connect(a.db)
    try:
        seed(db)
        if a.door: rooms.set_door(db,*a.door)
        if a.advance is not None: advance(db,a.advance)
        r=verify(db)
        if a.npc: r['npc']=life.profile(db,a.npc); r['agent']=db.execute('SELECT * FROM agent WHERE npc=?',(a.npc,)).fetchone(); r['position']=db.execute('SELECT room FROM position WHERE npc=?',(a.npc,)).fetchone()
        if a.backup: core.backup(db,a.backup)
        print(json.dumps(r,indent=2,ensure_ascii=False))
    finally: db.close()
if __name__=='__main__': main()
