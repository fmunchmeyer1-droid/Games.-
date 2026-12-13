"""RPG03: persistent logical interiors and NPC access control."""
import argparse, json, sqlite3, tempfile
from pathlib import Path
import rpg01 as base
import rpg01_1 as core
import rpg02 as life

SCHEMA = [
"CREATE TABLE IF NOT EXISTS room(id TEXT PRIMARY KEY, building TEXT REFERENCES building(id), kind TEXT NOT NULL, owner TEXT REFERENCES npc(id))",
"CREATE TABLE IF NOT EXISTS door(id TEXT PRIMARY KEY, a TEXT NOT NULL REFERENCES room(id), b TEXT NOT NULL REFERENCES room(id), state TEXT NOT NULL CHECK(state IN ('open','closed','locked')), CHECK(a<>b), UNIQUE(a,b))",
"CREATE TABLE IF NOT EXISTS position(npc TEXT PRIMARY KEY REFERENCES npc(id), room TEXT NOT NULL REFERENCES room(id))",
"CREATE TRIGGER IF NOT EXISTS apartment_move AFTER UPDATE OF building ON household BEGIN UPDATE room SET building=NEW.building WHERE id=NEW.id; UPDATE door SET a=NEW.building||'-hall' WHERE b=NEW.id; END"
]

def connect(path):
    with sqlite3.connect(path) as probe: version=probe.execute('PRAGMA user_version').fetchone()[0]
    probe.close()
    if version>3: raise ValueError('Unsupported schema')
    db=life.connect(path) if version<3 else base.connect(path)
    with db:
        for sql in SCHEMA: db.execute(sql)
        db.execute('PRAGMA user_version=3')
    return db

def seed(db):
    life.seed(db)
    with db:
        db.execute("INSERT OR IGNORE INTO room VALUES('STREET',NULL,'street',NULL)")
        for b,k in db.execute('SELECT id,kind FROM building').fetchall():
            hall=b+'-hall'; db.execute('INSERT OR IGNORE INTO room VALUES(?,?,?,NULL)',(hall,b,'hall'))
            db.execute('INSERT OR IGNORE INTO door VALUES(?,?,?,?)',(b+'-entry','STREET',hall,'closed'))
            if k!='residential':
                r=b+'-work'; db.execute('INSERT OR IGNORE INTO room VALUES(?,?,?,NULL)',(r,b,k))
                db.execute('INSERT OR IGNORE INTO door VALUES(?,?,?,?)',(b+'-inner',hall,r,'closed'))
        for n,h,b in db.execute('SELECT p.npc,p.household,h.building FROM profile p JOIN household h ON h.id=p.household').fetchall():
            db.execute('INSERT OR IGNORE INTO room VALUES(?,?,?,?)',(h,b,'apartment',n))
            db.execute('INSERT OR IGNORE INTO door VALUES(?,?,?,?)',(h+'-door',b+'-hall',h,'closed'))
            db.execute('INSERT OR IGNORE INTO position VALUES(?,?)',(n,h))

def allowed(db,npc,room):
    row=db.execute('SELECT r.kind,r.owner,r.building,b.kind FROM room r LEFT JOIN building b ON b.id=r.building WHERE r.id=?',(room,)).fetchone()
    if not row: return False
    k,owner,b,bkind=row
    home,work=db.execute('SELECT n.home,p.workplace FROM npc n JOIN profile p ON p.npc=n.id WHERE n.id=?',(npc,)).fetchone()
    hour=db.execute('SELECT minute FROM clock').fetchone()[0]//60%24
    return k=='street' or (k=='apartment' and owner==npc) or (k=='hall' and bkind=='residential' and home==b) or (bkind=='shop' and 8<=hour<20) or (bkind!='residential' and work==b)

def walk(db,npc,target):
    with db:
        row=db.execute('SELECT room FROM position WHERE npc=?',(npc,)).fetchone()
        if not row: raise ValueError('Unknown NPC')
        start=row[0]
        if start==target: return
        door=db.execute('SELECT id,state FROM door WHERE (a=? AND b=?) OR (a=? AND b=?)',(start,target,target,start)).fetchone()
        if not door or door[1]=='locked' or not allowed(db,npc,target): raise ValueError('Access denied or no adjacent room')
        db.execute("UPDATE door SET state='open' WHERE id=?",(door[0],))
        db.execute('UPDATE position SET room=? WHERE npc=?',(target,npc))
        core.emit(db,'room_entered',{'npc':npc,'from':start,'to':target})

def set_door(db,door,state):
    if state not in ('open','closed','locked'): raise ValueError('Invalid state')
    with db:
        if db.execute('UPDATE door SET state=? WHERE id=?',(state,door)).rowcount!=1: raise ValueError('Unknown door')
        core.emit(db,'door_changed',{'door':door,'state':state})

def verify(db):
    result=life.verify(db)
    counts={t:db.execute(f'SELECT count(*) FROM {t}').fetchone()[0] for t in ('room','door','position')}
    if counts['position']!=result['counts']['npc']: raise RuntimeError('Missing position')
    if db.execute("SELECT 1 FROM profile p JOIN household h ON h.id=p.household LEFT JOIN room r ON r.id=h.id WHERE r.id IS NULL OR r.owner IS NOT p.npc OR r.building IS NOT h.building LIMIT 1").fetchone(): raise RuntimeError('Apartment mismatch')
    if db.execute("SELECT 1 FROM door d JOIN room a ON a.id=d.a JOIN room b ON b.id=d.b WHERE a.building IS NOT b.building AND a.kind!='street' AND b.kind!='street' LIMIT 1").fetchone(): raise RuntimeError('Cross-building interior door')
    return dict(result,version='0.3.0',interiors=counts)

def test():
    life.test()
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'world.db'; db=life.connect(path); life.seed(db); db.close()
        db=connect(path); seed(db); seed(db); assert verify(db)['interiors']==dict(room=161,door=160,position=100); print('PASS RPG02 migration and idempotence')
        walk(db,'N001','B001-hall'); walk(db,'N001','STREET'); print('PASS adjacent movement')
        def denied(target):
            try: walk(db,'N001',target)
            except ValueError: return
            raise AssertionError('Access unexpectedly granted')
        denied('APT-N002'); denied('B022-hall'); print('PASS nonadjacent and closed shop denial')
        life.advance(db,540); walk(db,'N001','B022-hall'); walk(db,'N001','B022-work'); walk(db,'N001','B022-hall'); walk(db,'N001','STREET'); print('PASS shop opening hours')
        set_door(db,'B001-entry','locked'); denied('B001-hall'); set_door(db,'B001-entry','closed'); walk(db,'N001','B001-hall'); denied('APT-N002'); print('PASS locked door and private apartment')
        core.move(db,'N001','B003'); verify(db); print('PASS apartment relocation')
        db.close(); db=connect(path); seed(db); assert db.execute("SELECT room FROM position WHERE npc='N001'").fetchone()==('B001-hall',); verify(db); db.close(); print('PASS persistent positions')

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--db',default='living_world.db'); p.add_argument('--test',action='store_true'); p.add_argument('--walk',nargs=2); p.add_argument('--door',nargs=2); p.add_argument('--advance',type=int); p.add_argument('--move',nargs=2); p.add_argument('--rooms'); p.add_argument('--backup'); a=p.parse_args()
    if a.test: test(); return
    db=connect(a.db)
    try:
        seed(db)
        if a.advance is not None: life.advance(db,a.advance)
        if a.move: core.move(db,*a.move)
        if a.door: set_door(db,*a.door)
        if a.walk: walk(db,*a.walk)
        result=verify(db)
        if a.backup: core.backup(db,a.backup)
        if a.rooms: result['rooms']=db.execute('SELECT id,kind FROM room WHERE building=?',(a.rooms,)).fetchall()
        print(json.dumps(result,indent=2,ensure_ascii=False))
    finally: db.close()
if __name__=='__main__': main()
