"""RPG05: persistent items, inventory, equipment and room-bound storage."""
import argparse,json,sqlite3,tempfile
from pathlib import Path
import rpg04 as old
import rpg01 as base
import rpg01_1 as core
CATALOG=[('food','Nahrung','food',25,None),('water','Wasser','drink',5,None),('tool','Werkzeug','equipment',0,'hand'),('coat','Jacke','equipment',0,'body'),('kit','Medizinkoffer','equipment',0,'hand'),('ore','Erz','material',0,None),('chip','Mikrochip','material',0,None),('sample','Laborprobe','research',0,None)]
def connect(path):
    with sqlite3.connect(path) as p: v=p.execute('PRAGMA user_version').fetchone()[0]
    p.close()
    if v>7: raise ValueError('Unsupported schema')
    db=old.connect(path) if v<7 else base.connect(path)
    with db:
        db.execute('CREATE TABLE IF NOT EXISTS item(id TEXT PRIMARY KEY,name TEXT NOT NULL,kind TEXT NOT NULL,effect INTEGER NOT NULL,slot TEXT)')
        db.execute('CREATE TABLE IF NOT EXISTS inventory(npc TEXT REFERENCES npc(id),item TEXT REFERENCES item(id),qty INTEGER NOT NULL CHECK(qty>0),PRIMARY KEY(npc,item))')
        db.execute('CREATE TABLE IF NOT EXISTS storage(furniture TEXT REFERENCES furniture(id),item TEXT REFERENCES item(id),qty INTEGER NOT NULL CHECK(qty>0),PRIMARY KEY(furniture,item))')
        db.execute('CREATE TABLE IF NOT EXISTS equipment(npc TEXT,slot TEXT,item TEXT,PRIMARY KEY(npc,slot),FOREIGN KEY(npc,item) REFERENCES inventory(npc,item))')
        db.execute('CREATE TABLE IF NOT EXISTS inventory_seed(npc TEXT PRIMARY KEY REFERENCES npc(id))')
        db.execute('PRAGMA user_version=7')
    return db

def seed(db):
    old.seed(db)
    with db:
        db.executemany('INSERT OR IGNORE INTO item VALUES(?,?,?,?,?)',CATALOG)
        for (n,) in db.execute('SELECT id FROM npc').fetchall():
            if db.execute('INSERT OR IGNORE INTO inventory_seed VALUES(?)',(n,)).rowcount:
                for i,q in [('food',3),('water',2),('tool',1),('coat',1)]: add(db,'inventory','npc',n,i,q)

def add(db,t,k,n,i,q):
    db.execute(f'INSERT INTO {t}({k},item,qty) VALUES(?,?,?) ON CONFLICT({k},item) DO UPDATE SET qty=qty+excluded.qty',(n,i,q))
def take(db,t,k,n,i,q):
    if type(q) is not int or not 1<=q<=1000000: raise ValueError('Invalid quantity')
    r=db.execute(f'SELECT qty FROM {t} WHERE {k}=? AND item=?',(n,i)).fetchone()
    if not r or r[0]<q: raise ValueError('Insufficient items')
    if t=='inventory' and r[0]==q and db.execute('SELECT 1 FROM equipment WHERE npc=? AND item=?',(n,i)).fetchone(): raise ValueError('Unequip first')
    if r[0]==q: db.execute(f'DELETE FROM {t} WHERE {k}=? AND item=?',(n,i))
    else: db.execute(f'UPDATE {t} SET qty=qty-? WHERE {k}=? AND item=?',(q,n,i))
def transfer(db,a,b,i,q):
    with db:
        db.execute('BEGIN IMMEDIATE')
        if a==b or not db.execute('SELECT 1 FROM position a JOIN position b ON a.room=b.room WHERE a.npc=? AND b.npc=?',(a,b)).fetchone(): raise ValueError('NPCs must share a room')
        take(db,'inventory','npc',a,i,q); add(db,'inventory','npc',b,i,q); core.emit(db,'item_transfer',{'from':a,'to':b,'item':i,'qty':q})
def store(db,n,f,i,q,withdraw=False):
    with db:
        db.execute('BEGIN IMMEDIATE')
        if not db.execute("SELECT 1 FROM furniture f JOIN position p ON p.room=f.room WHERE f.id=? AND p.npc=? AND f.kind='cabinet'",(f,n)).fetchone(): raise ValueError('Cabinet not accessible')
        a=('inventory','npc',n); b=('storage','furniture',f)
        if withdraw: a,b=b,a
        take(db,*a,i,q); add(db,*b,i,q); core.emit(db,'item_storage',{'npc':n,'item':i,'qty':q,'withdraw':withdraw})
def equip(db,n,i):
    with db:
        db.execute('BEGIN IMMEDIATE')
        r=db.execute('SELECT slot FROM item JOIN inventory ON item.id=inventory.item WHERE npc=? AND item.id=?',(n,i)).fetchone()
        if not r or not r[0]: raise ValueError('Not equippable or not owned')
        db.execute('INSERT INTO equipment VALUES(?,?,?) ON CONFLICT(npc,slot) DO UPDATE SET item=excluded.item',(n,r[0],i))
def unequip(db,n,slot):
    with db: db.execute('DELETE FROM equipment WHERE npc=? AND slot=?',(n,slot))
def consume(db,n,i):
    with db:
        db.execute('BEGIN IMMEDIATE')
        r=db.execute('SELECT kind,effect FROM item WHERE id=?',(i,)).fetchone()
        if not r or r[0] not in ('food','drink'): raise ValueError('Not consumable')
        take(db,'inventory','npc',n,i,1)
        field='hunger' if r[0]=='food' else 'energy'; op='max(0,hunger-?)' if field=='hunger' else 'min(100,energy+?)'
        db.execute(f'UPDATE profile SET {field}={op} WHERE npc=?',(r[1],n)); core.emit(db,'item_consumed',{'npc':n,'item':i})
def verify(db):
    r=old.verify(db)
    if db.execute('PRAGMA foreign_key_check').fetchone() or db.execute('SELECT 1 FROM equipment e JOIN item i ON i.id=e.item WHERE i.slot IS NULL OR i.slot!=e.slot').fetchone(): raise RuntimeError('Inventory integrity')
    r.update(version='0.5.0',items=db.execute('SELECT count(*) FROM item').fetchone()[0],inventory_units=db.execute('SELECT coalesce(sum(qty),0) FROM inventory').fetchone()[0]); return r

def test():
    old.test()
    with tempfile.TemporaryDirectory() as t:
        p=Path(t)/'world.db'; db=old.connect(p); old.seed(db); db.close(); db=connect(p); seed(db); seed(db); assert verify(db)['inventory_units']==700; print('PASS inventory migration and idempotence')
        consume(db,'N001','food'); assert db.execute("SELECT qty FROM inventory WHERE npc='N001' AND item='food'").fetchone()==(2,); print('PASS consumption')
        equip(db,'N001','tool'); f='APT-N001:cabinet'
        try: store(db,'N001',f,'tool',1)
        except ValueError: pass
        else: raise AssertionError('equipped item moved')
        unequip(db,'N001','hand'); store(db,'N001',f,'tool',1); store(db,'N001',f,'tool',1,True); print('PASS equipment and storage roundtrip')
        try: transfer(db,'N001','N002','food',1)
        except ValueError: pass
        else: raise AssertionError('remote transfer')
        with db: db.execute("UPDATE position SET room='STREET' WHERE npc IN ('N001','N002')")
        transfer(db,'N001','N002','food',1); print('PASS local transfer and remote rejection')
        before=verify(db)['inventory_units']
        try: transfer(db,'N001','N002','food',999)
        except ValueError: pass
        else: raise AssertionError('overspend')
        assert verify(db)['inventory_units']==before; print('PASS insufficient quantity rollback')
        db.close(); db=connect(p); seed(db); assert verify(db)['inventory_units']==before; old.advance(db,1); verify(db); db.close(); print('PASS persistence and agent compatibility')
def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--db',default='living_world.db'); p.add_argument('--test',action='store_true'); p.add_argument('--advance',type=int); p.add_argument('--npc'); p.add_argument('--consume',nargs=2); p.add_argument('--equip',nargs=2); p.add_argument('--unequip',nargs=2); p.add_argument('--transfer',nargs=4); p.add_argument('--store',nargs=4); p.add_argument('--withdraw',nargs=4); p.add_argument('--backup'); a=p.parse_args()
    if a.test: test(); return
    db=connect(a.db)
    try:
        seed(db)
        for name,fn in [('consume',consume),('equip',equip),('unequip',unequip)]:
            if getattr(a,name): fn(db,*getattr(a,name))
        for name,fn in [('transfer',transfer),('store',store),('withdraw',lambda *x:store(*x,withdraw=True))]:
            if getattr(a,name): x=getattr(a,name); fn(db,*x[:3],int(x[3]))
        if a.advance is not None: old.advance(db,a.advance)
        r=verify(db)
        if a.npc: r['inventory']=db.execute('SELECT item,qty FROM inventory WHERE npc=?',(a.npc,)).fetchall(); r['equipment']=db.execute('SELECT slot,item FROM equipment WHERE npc=?',(a.npc,)).fetchall()
        if a.backup: core.backup(db,a.backup)
        print(json.dumps(r,indent=2))
    finally: db.close()
if __name__=='__main__': main()
