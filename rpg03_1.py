"""RPG03.1: property catalog, floors, services and controlled navigation."""
import argparse, json, sqlite3, tempfile
from pathlib import Path
import rpg03 as old
import rpg01 as base
import rpg01_1 as core
import rpg02 as life

CATALOG=[('house','residential'),('villa','residential'),('supermarket','shop'),('pharmacy','shop'),('equipment_shop','shop'),('electronics','shop'),('restaurant','shop'),('cafe','shop'),('hotel','shop'),('factory','industrial'),('workshop','industrial'),('warehouse','industrial'),('university','laboratory'),('technology_center','laboratory'),('hospital','service'),('clinic','service'),('town_hall','service'),('police','service'),('agency','service'),('bank','service'),('insurance','service'),('gym','service'),('library','service'),('cinema','service'),('station','service'),('power_plant','industrial'),('parking','service')]

def connect(path):
    with sqlite3.connect(path) as p: v=p.execute('PRAGMA user_version').fetchone()[0]
    p.close()
    if v>4: raise ValueError('Unsupported schema')
    db=old.connect(path) if v<4 else base.connect(path)
    with db:
        db.execute('CREATE TABLE IF NOT EXISTS property(building TEXT PRIMARY KEY REFERENCES building(id), subtype TEXT NOT NULL, owner TEXT REFERENCES npc(id), value INTEGER NOT NULL CHECK(value>=0), rent INTEGER NOT NULL CHECK(rent>=0))')
        db.execute('CREATE TABLE IF NOT EXISTS floor(room TEXT PRIMARY KEY REFERENCES room(id), level INTEGER NOT NULL CHECK(level>=0))')
        db.execute('CREATE TABLE IF NOT EXISTS service(building TEXT PRIMARY KEY REFERENCES building(id), opens INTEGER NOT NULL CHECK(opens BETWEEN 0 AND 23), closes INTEGER NOT NULL CHECK(closes BETWEEN 1 AND 24), CHECK(opens<closes))')
        db.execute('PRAGMA user_version=4')
    return db

def seed(db):
    old.seed(db)
    with db:
        for i,(sub,kind) in enumerate(CATALOG,41):
            b=f'B{i:03}'; district={'residential':'D1','shop':'D2','industrial':'D3','laboratory':'D4','service':'D2'}[kind]
            db.execute('INSERT OR IGNORE INTO building VALUES(?,?,?)',(b,district,kind))
            db.execute('INSERT OR IGNORE INTO property VALUES(?,?,NULL,?,?)',(b,sub,100000+i*1000,500+i*10))
    old.seed(db)
    with db:
        for b,k in db.execute('SELECT id,kind FROM building').fetchall():
            db.execute('INSERT OR IGNORE INTO property VALUES(?,?,NULL,100000,500)',(b,'apartment_block' if k=='residential' else k))
            if k in ('shop','service'): db.execute('INSERT OR IGNORE INTO service VALUES(?,8,20)',(b,))
            if k!='residential':
                for suffix,kind,level,parent in [('stairs','stairs',0,'hall'),('upper','upper_hall',1,'stairs'),('storage','storage',1,'upper')]:
                    r=b+'-'+suffix
                    db.execute('INSERT OR IGNORE INTO room VALUES(?,?,?,NULL)',(r,b,kind))
                    db.execute('INSERT OR IGNORE INTO door VALUES(?,?,?,?)',(r+'-door',b+'-'+parent,r,'closed'))
                    db.execute('INSERT OR IGNORE INTO floor VALUES(?,?)',(r,level))
        db.execute('INSERT OR IGNORE INTO floor SELECT id,0 FROM room')

def allowed(db,npc,target):
    row=db.execute('SELECT kind,building FROM room WHERE id=?',(target,)).fetchone()
    if not row: return False
    k,b=row
    work=db.execute('SELECT workplace FROM profile WHERE npc=?',(npc,)).fetchone()
    if not work: return False
    if k in ('stairs','upper_hall','storage'): return work[0]==b
    s=db.execute('SELECT opens,closes FROM service WHERE building=?',(b,)).fetchone()
    if s:
        hour=db.execute('SELECT minute FROM clock').fetchone()[0]//60%24
        return work[0]==b or s[0]<=hour<s[1]
    return old.allowed(db,npc,target)

def walk(db,npc,target):
    with db:
        row=db.execute('SELECT room FROM position WHERE npc=?',(npc,)).fetchone()
        if not row: raise ValueError('Unknown NPC')
        start=row[0]
        if start==target: return
        d=db.execute('SELECT id,state FROM door WHERE (a=? AND b=?) OR (a=? AND b=?)',(start,target,target,start)).fetchone()
        if not d or d[1]=='locked' or not allowed(db,npc,target): raise ValueError('Access denied')
        db.execute("UPDATE door SET state='open' WHERE id=?",(d[0],))
        db.execute('UPDATE position SET room=? WHERE npc=?',(target,npc))
        core.emit(db,'room_entered',{'npc':npc,'from':start,'to':target})

def verify(db):
    result=old.verify(db)
    for table,source,key in [('property','building','building'),('floor','room','room')]:
        if db.execute(f'SELECT count(*) FROM {table}').fetchone()!=db.execute(f'SELECT count(*) FROM {source}').fetchone(): raise RuntimeError('Missing '+table)
    result.update(version='0.3.1',properties=db.execute('SELECT count(*) FROM property').fetchone()[0],services=db.execute('SELECT count(*) FROM service').fetchone()[0]); return result

def test():
    old.test()
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)/'world.db'; db=old.connect(p); old.seed(db); db.close()
        db=connect(p); seed(db); seed(db); r=verify(db); assert r['properties']==67; print('PASS migration and idempotence')
        assert db.execute('SELECT count(*) FROM floor WHERE level=1').fetchone()[0]==90; print('PASS upper floors')
        walk(db,'N001','B001-hall'); walk(db,'N001','STREET')
        try: walk(db,'N001','B043-hall')
        except ValueError: pass
        else: raise AssertionError('closed service')
        life.advance(db,540); walk(db,'N001','B043-hall'); print('PASS service hours')
        try: walk(db,'N001','B043-stairs')
        except ValueError: pass
        else: raise AssertionError('private stairs')
        print('PASS restricted floors')
        walk(db,'N001','STREET'); b=db.execute("SELECT workplace FROM profile WHERE npc='N001'").fetchone()[0]
        walk(db,'N001',b+'-hall'); walk(db,'N001',b+'-stairs'); walk(db,'N001',b+'-upper'); walk(db,'N001',b+'-storage'); print('PASS employee navigation')
        db.close(); db=connect(p); seed(db); verify(db); assert db.execute("SELECT room FROM position WHERE npc='N001'").fetchone()[0]==b+'-storage'; db.close(); print('PASS persistence')

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--db',default='living_world.db'); p.add_argument('--test',action='store_true'); p.add_argument('--walk',nargs=2); p.add_argument('--rooms'); p.add_argument('--catalog',action='store_true'); p.add_argument('--advance',type=int); p.add_argument('--backup'); p.add_argument('--door',nargs=2); p.add_argument('--move',nargs=2); a=p.parse_args()
    if a.test: test(); return
    db=connect(a.db)
    try:
        seed(db)
        if a.advance is not None: life.advance(db,a.advance)
        if a.move: core.move(db,*a.move)
        if a.door: old.set_door(db,*a.door)
        if a.walk: walk(db,*a.walk)
        r=verify(db)
        if a.rooms: r['rooms']=db.execute('SELECT id,kind,level FROM room JOIN floor ON room.id=floor.room WHERE building=?',(a.rooms,)).fetchall()
        if a.catalog: r['catalog']=db.execute('SELECT * FROM property ORDER BY building').fetchall()
        if a.backup: core.backup(db,a.backup)
        print(json.dumps(r,indent=2))
    finally: db.close()
if __name__=='__main__': main()
