"""RPG20 additive prototype; Python standard library only."""
import argparse, json, sqlite3, tempfile
from pathlib import Path
import rpg151 as old
import rpg01 as base
import rpg05 as items
import rpg07_master as econ
GROUPS={'material':['Steel','Copper','Glass','Wood','Concrete','Plastic','Ceramic','Fiber','Rubber','Silicon','Alloy'], 'food':['Bread','Rice','Apple','Beans','Cheese','Soup','Pasta','Potato','Carrot','Yogurt','Oats'], 'equipment':['Hammer','Wrench','Drill','Helmet','Gloves','Boots','Vest','Scanner','Saw','Pliers','Jacket'], 'component':['Motor','Sensor','Cable','Battery','Valve','Pump','Relay','Gear','Bearing','Circuit','Switch']}
CAT=[(f'{kind}_{j}_{i}',f'{name} – grade {j}',kind,15 if kind=='food' else 0,'hand' if kind=='equipment' else None) for kind,names in GROUPS.items() for j in range(1,7) for i,name in enumerate(names)] [:242]
def connect(path):
    with sqlite3.connect(path) as c: v=c.execute('pragma user_version').fetchone()[0]
    c.close()
    if v>11: raise ValueError('Unsupported schema')
    d=old.connect(path) if v<11 else base.connect(path)
    with d:
        d.executescript('''BEGIN IMMEDIATE;
        CREATE TABLE IF NOT EXISTS item_meta(item TEXT PRIMARY KEY REFERENCES item(id), weight INTEGER NOT NULL CHECK(weight>0), price INTEGER NOT NULL CHECK(price>0));
        CREATE TABLE IF NOT EXISTS building_state(building TEXT PRIMARY KEY REFERENCES building(id), condition INTEGER NOT NULL CHECK(condition BETWEEN 0 AND 100), land INTEGER NOT NULL CHECK(land>0), elevator INTEGER NOT NULL CHECK(elevator IN(0,1)));
        CREATE TABLE IF NOT EXISTS health(npc TEXT PRIMARY KEY REFERENCES npc(id), hp INTEGER NOT NULL CHECK(hp BETWEEN 0 AND 100));
        CREATE TABLE IF NOT EXISTS education(npc TEXT REFERENCES npc(id), subject TEXT, hours INTEGER NOT NULL CHECK(hours>=0), PRIMARY KEY(npc,subject));
        CREATE TABLE IF NOT EXISTS shipment(id INTEGER PRIMARY KEY, source TEXT REFERENCES merchant(building), destination TEXT REFERENCES merchant(building), item TEXT REFERENCES item(id), qty INTEGER CHECK(qty>0), due INTEGER, delivered INTEGER DEFAULT 0 CHECK(delivered IN(0,1)));
        CREATE TABLE IF NOT EXISTS world_control(id INTEGER PRIMARY KEY CHECK(id=1), paused INTEGER CHECK(paused IN(0,1)));
        ''')
        d.executemany('INSERT OR IGNORE INTO item VALUES(?,?,?,?,?)',CAT)
        d.execute('INSERT OR IGNORE INTO item_meta SELECT id,500,10 FROM item')
        d.execute('INSERT OR IGNORE INTO building_state SELECT id,100,100,0 FROM building')
        d.execute('INSERT OR IGNORE INTO health SELECT id,100 FROM npc')
        d.execute('INSERT OR IGNORE INTO world_control VALUES(1,0)')
        d.executemany('INSERT INTO module VALUES(?,?) ON CONFLICT(id) DO UPDATE SET version=excluded.version',[(f'RPG{i:02}','0.20.0') for i in range(1,21)])
        d.execute('PRAGMA user_version=11')
    return d

def renovate(d,b,n):
    with d:
        d.execute('BEGIN IMMEDIATE')
        if not d.execute('UPDATE building_state SET condition=min(100,condition+25) WHERE building=? AND condition<100',(b,)).rowcount: raise ValueError('No repair needed')
        if not d.execute('UPDATE profile SET money=money-50 WHERE npc=? AND money>=50',(n,)).rowcount: raise ValueError('Insufficient funds')

def produce(d,n):
    with d:
        d.execute('BEGIN IMMEDIATE'); items.take(d,'inventory','npc',n,'ore',2); items.add(d,'inventory','npc',n,'material_1_0',1); econ.xp(d,n,'industry',10)

def ship(d,a,b,i,q):
    if a==b or type(q) is not int or q<=0: raise ValueError('Invalid shipment')
    with d:
        d.execute('BEGIN IMMEDIATE')
        if not d.execute('UPDATE stock SET qty=qty-? WHERE building=? AND item=? AND qty>=?',(q,a,i,q)).rowcount: raise ValueError('Insufficient stock')
        d.execute('INSERT INTO shipment(source,destination,item,qty,due) VALUES(?,?,?,?,(SELECT minute+120 FROM clock))',(a,b,i,q))

def study(d,n,subject):
    if subject not in ('engineering','medicine','logistics'): raise ValueError('Unknown subject')
    with d:
        d.execute('INSERT INTO education VALUES(?,?,1) ON CONFLICT(npc,subject) DO UPDATE SET hours=hours+1',(n,subject)); econ.xp(d,n,subject,10)

def heal(d,n):
    with d:
        d.execute('BEGIN IMMEDIATE'); items.take(d,'inventory','npc',n,'kit',1); d.execute('UPDATE health SET hp=min(100,hp+30) WHERE npc=?',(n,))

def advance(d,hours):
    if type(hours) is not int or not 1<=hours<=168: raise ValueError('Invalid hours')
    for _ in range(hours):
        if d.execute('SELECT paused FROM world_control').fetchone()[0]: break
        old.advance(d,1)
        with d:
            d.execute('UPDATE health SET hp=max(0,hp-1) WHERE npc IN (SELECT npc FROM needs WHERE thirst>=90)')
            for sid,b,i,q in d.execute('SELECT id,destination,item,qty FROM shipment WHERE delivered=0 AND due<=(SELECT minute FROM clock)').fetchall():
                d.execute('INSERT INTO stock VALUES(?,?,?) ON CONFLICT(building,item) DO UPDATE SET qty=qty+excluded.qty',(b,i,q)); d.execute('UPDATE shipment SET delivered=1 WHERE id=?',(sid,))

def verify(d):
    old.verify(d)
    assert d.execute('pragma integrity_check').fetchone()==('ok',)
    assert not d.execute('pragma foreign_key_check').fetchone()
    return {t:d.execute(f'SELECT count(*) FROM {t}').fetchone()[0] for t in ('item','module','health','building_state','shipment')}

def test():
    old.test()
    with tempfile.TemporaryDirectory() as t:
        p=Path(t)/'world.db'; d=old.connect(p); d.close(); d=connect(p); n='N001'; assert verify(d)['item']==250 and verify(d)['module']==20; print('PASS RPG20 migration and catalog')
        with d: items.add(d,'inventory','npc',n,'ore',2)
        produce(d,n); assert d.execute("SELECT qty FROM inventory WHERE npc=? AND item='material_1_0'",(n,)).fetchone()==(1,); print('PASS production')
        a,b=[r[0] for r in d.execute('SELECT building FROM merchant LIMIT 2')]; ship(d,a,b,'food',2); advance(d,2); assert d.execute('SELECT delivered FROM shipment').fetchone()==(1,); print('PASS logistics')
        with d: d.execute('UPDATE health SET hp=50 WHERE npc=?',(n,)); items.add(d,'inventory','npc',n,'kit',1)
        heal(d,n); assert d.execute('SELECT hp FROM health WHERE npc=?',(n,)).fetchone()==(80,); print('PASS health')
        study(d,n,'engineering'); assert d.execute('SELECT hours FROM education').fetchone()==(1,); print('PASS education')
        with d: d.execute('UPDATE building_state SET condition=50 WHERE building=?',(a,))
        renovate(d,a,n); assert d.execute('SELECT condition FROM building_state WHERE building=?',(a,)).fetchone()==(75,); print('PASS renovation')
        with d: d.execute('UPDATE world_control SET paused=1')
        minute=d.execute('SELECT minute FROM clock').fetchone(); advance(d,1); assert d.execute('SELECT minute FROM clock').fetchone()==minute; d.close(); d=connect(p); assert verify(d)['item']==250 and d.execute('SELECT paused FROM world_control').fetchone()==(1,); d.close(); print('PASS pause and persistence')

def main():
    p=argparse.ArgumentParser(); p.add_argument('--db',default='world20.db'); p.add_argument('--test',action='store_true'); p.add_argument('--advance',type=int); p.add_argument('--pause',action='store_true'); p.add_argument('--resume',action='store_true'); p.add_argument('--catalog',action='store_true'); a=p.parse_args()
    if a.test: return test()
    d=connect(a.db)
    try:
        if a.pause or a.resume:
            with d: d.execute('UPDATE world_control SET paused=?',(int(a.pause),))
        if a.advance is not None: advance(d,a.advance)
        print(json.dumps(d.execute('SELECT * FROM item').fetchall() if a.catalog else verify(d),indent=2))
    finally: d.close()
if __name__=='__main__': main()
