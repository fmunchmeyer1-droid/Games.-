"""BLD04–05: transactional property market and room-bound furniture."""
import argparse,json,tempfile,sqlite3
from pathlib import Path
import rpg03_1 as old
import rpg01 as base
import rpg01_1 as core
import rpg02 as life
import rpg03 as rooms

def connect(path):
    with sqlite3.connect(path) as p: v=p.execute('PRAGMA user_version').fetchone()[0]
    p.close()
    if v>5: raise ValueError('Unsupported schema')
    db=old.connect(path) if v<5 else base.connect(path)
    with db:
        db.execute('CREATE TABLE IF NOT EXISTS lease(building TEXT PRIMARY KEY REFERENCES property(building), tenant TEXT NOT NULL REFERENCES npc(id), rent INTEGER NOT NULL CHECK(rent>0), due INTEGER NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS furniture(id TEXT PRIMARY KEY, room TEXT NOT NULL REFERENCES room(id), kind TEXT NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS treasury(id INTEGER PRIMARY KEY CHECK(id=1), money INTEGER NOT NULL CHECK(money>=0))')
        db.execute('INSERT OR IGNORE INTO treasury VALUES(1,0)')
        db.execute('PRAGMA user_version=5')
    return db

def seed(db):
    old.seed(db)
    with db:
        for r,k in db.execute('SELECT id,kind FROM room').fetchall():
            kinds={'apartment':['bed','fridge','sofa','desk','computer','cabinet'],'laboratory':['lab_device'],'shop':['counter']}.get(k,[])
            for f in kinds: db.execute('INSERT OR IGNORE INTO furniture VALUES(?,?,?)',(r+':'+f,r,f))

def debit(db,n,amount):
    if db.execute('UPDATE profile SET money=money-? WHERE npc=? AND money>=?',(amount,n,amount)).rowcount!=1: raise ValueError('Unknown NPC or insufficient funds')

def buy(db,buyer,b,seller=None):
    with db:
        db.execute('BEGIN IMMEDIATE')
        p=db.execute('SELECT owner,value FROM property WHERE building=?',(b,)).fetchone()
        if not p or p[0]!=seller or buyer==seller: raise ValueError('Invalid ownership')
        if db.execute('SELECT 1 FROM lease WHERE building=?',(b,)).fetchone(): raise ValueError('Active lease')
        debit(db,buyer,p[1])
        if seller: db.execute('UPDATE profile SET money=money+? WHERE npc=?',(p[1],seller))
        else: db.execute('UPDATE treasury SET money=money+?',(p[1],))
        db.execute('UPDATE property SET owner=? WHERE building=?',(buyer,b)); core.emit(db,'property_sale',{'building':b,'buyer':buyer,'seller':seller,'price':p[1]})

def rent(db,owner,tenant,b):
    with db:
        db.execute('BEGIN IMMEDIATE')
        p=db.execute('SELECT owner,rent FROM property WHERE building=?',(b,)).fetchone()
        if not p or p[0]!=owner or not owner or owner==tenant or p[1]<=0: raise ValueError('Invalid lease')
        now=db.execute('SELECT minute FROM clock').fetchone()[0]
        db.execute('INSERT INTO lease VALUES(?,?,?,?)',(b,tenant,p[1],now+1440)); core.emit(db,'lease_created',{'building':b,'tenant':tenant})

def collect(db,b):
    with db:
        db.execute('BEGIN IMMEDIATE')
        p=db.execute('SELECT tenant,lease.rent,due,owner FROM lease JOIN property USING(building) WHERE building=?',(b,)).fetchone()
        now=db.execute('SELECT minute FROM clock').fetchone()[0]
        if not p or now<p[2]: raise ValueError('Rent not due')
        debit(db,p[0],p[1]); db.execute('UPDATE profile SET money=money+? WHERE npc=?',(p[1],p[3])); db.execute('UPDATE lease SET due=due+1440 WHERE building=?',(b,)); core.emit(db,'rent_paid',{'building':b,'amount':p[1]})

def interact(db,n,f):
    with db:
        db.execute('BEGIN IMMEDIATE')
        p=db.execute('SELECT furniture.kind FROM furniture JOIN position ON position.room=furniture.room WHERE furniture.id=? AND position.npc=?',(f,n)).fetchone()
        if not p: raise ValueError('Furniture not in current room')
        k=p[0]
        if k in ('bed','sofa'): db.execute('UPDATE profile SET energy=min(100,energy+?) WHERE npc=?',(20 if k=='bed' else 8,n))
        elif k=='fridge':
            debit(db,n,5); db.execute('UPDATE profile SET hunger=max(0,hunger-25) WHERE npc=?',(n,))
        else: db.execute('UPDATE profile SET activity=? WHERE npc=?',('use_'+k,n))
        core.emit(db,'furniture_used',{'npc':n,'item':f,'kind':k})

def verify(db):
    r=old.verify(db)
    if db.execute('SELECT 1 FROM lease JOIN property USING(building) WHERE owner IS NULL OR owner=tenant').fetchone(): raise RuntimeError('Invalid lease')
    r.update(version='0.3.2',furniture=db.execute('SELECT count(*) FROM furniture').fetchone()[0],leases=db.execute('SELECT count(*) FROM lease').fetchone()[0]); return r

def test():
    old.test()
    with tempfile.TemporaryDirectory() as t:
        p=Path(t)/'world.db'; db=old.connect(p); old.seed(db); db.close(); db=connect(p); seed(db); seed(db); print('PASS BLD migration and idempotence',verify(db)['furniture'])
        def reject(fn,*a):
            try: fn(*a)
            except (ValueError,sqlite3.IntegrityError): return
            raise AssertionError('Expected rejection')
        reject(buy,db,'N001','B001'); assert db.execute('SELECT owner FROM property WHERE building="B001"').fetchone()==(None,); print('PASS insufficient funds rollback')
        with db: db.execute('UPDATE profile SET money=200000 WHERE npc IN ("N001","N002")')
        buy(db,'N001','B001'); buy(db,'N002','B001','N001'); assert db.execute('SELECT money FROM profile WHERE npc="N001"').fetchone()==(200000,); print('PASS purchase and resale')
        rent(db,'N002','N001','B001'); reject(collect,db,'B001'); reject(buy,db,'N003','B001','N002'); life.advance(db,1440); collect(db,'B001'); reject(collect,db,'B001'); print('PASS lease and rent due control')
        reject(interact,db,'N001','APT-N002:bed'); interact(db,'N001','APT-N001:fridge'); interact(db,'N001','APT-N001:bed'); print('PASS furniture location and effects')
        db.close(); db=connect(p); seed(db); assert verify(db)['leases']==1; db.close(); print('PASS BLD persistence')

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--db',default='living_world.db'); p.add_argument('--test',action='store_true'); p.add_argument('--buy',nargs=2); p.add_argument('--sell',nargs=3,metavar=('SELLER','BUYER','BUILDING')); p.add_argument('--rent',nargs=3); p.add_argument('--collect'); p.add_argument('--interact',nargs=2); p.add_argument('--advance',type=int); p.add_argument('--walk',nargs=2); p.add_argument('--backup'); p.add_argument('--furniture'); a=p.parse_args()
    if a.test: test(); return
    db=connect(a.db)
    try:
        seed(db)
        if a.buy: buy(db,*a.buy)
        if a.sell: buy(db,a.sell[1],a.sell[2],a.sell[0])
        if a.rent: rent(db,*a.rent)
        if a.advance is not None: life.advance(db,a.advance)
        if a.collect: collect(db,a.collect)
        if a.walk: old.walk(db,*a.walk)
        if a.interact: interact(db,*a.interact)
        r=verify(db)
        if a.furniture: r['items']=db.execute('SELECT * FROM furniture WHERE room=?',(a.furniture,)).fetchall()
        if a.backup: core.backup(db,a.backup)
        print(json.dumps(r,indent=2))
    finally: db.close()
if __name__=='__main__': main()
