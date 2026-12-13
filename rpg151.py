"""Additive RPG01–15 expansion, schema 10. Standard library only."""
import argparse,json,sqlite3,tempfile,time
from pathlib import Path
import rpg15 as old
import rpg01 as base
import rpg05 as items
import rpg07_master as economy
import rpg04 as ai
MODULES=[f'RPG{i:02}' for i in range(1,16)]
TECH={'automation':('electronics','chip',2),'medicine':('materials','sample',2)}
QUEST={'water_supply':('water',2,12),'tool_supply':('tool',1,50)}
def connect(path):
    with sqlite3.connect(path) as p: v=p.execute('pragma user_version').fetchone()[0]
    p.close()
    if v>10: raise ValueError('Unsupported schema')
    d=old.connect(path) if v<10 else base.connect(path)
    with d:
        d.executescript('''BEGIN IMMEDIATE;
        CREATE TABLE IF NOT EXISTS module(id TEXT PRIMARY KEY, version TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS needs(npc TEXT PRIMARY KEY REFERENCES npc(id), thirst INTEGER NOT NULL CHECK(thirst BETWEEN 0 AND 100));
        CREATE TABLE IF NOT EXISTS utility(building TEXT PRIMARY KEY REFERENCES building(id), power INTEGER NOT NULL CHECK(power IN(0,1)), water INTEGER NOT NULL CHECK(water IN(0,1)));
        CREATE TABLE IF NOT EXISTS coords(building TEXT PRIMARY KEY REFERENCES building(id), x INTEGER,y INTEGER);
        CREATE TABLE IF NOT EXISTS specialty(npc TEXT REFERENCES npc(id), skill TEXT, PRIMARY KEY(npc,skill));
        CREATE TABLE IF NOT EXISTS membership(npc TEXT PRIMARY KEY REFERENCES npc(id), faction TEXT REFERENCES faction(id));
        CREATE TABLE IF NOT EXISTS expansion_event(day INTEGER PRIMARY KEY, kind TEXT NOT NULL);
        ''')
        d.executemany('INSERT OR IGNORE INTO module VALUES(?,?)',[(m,'0.15.1') for m in MODULES])
        d.execute('INSERT OR IGNORE INTO needs SELECT id,0 FROM npc')
        d.execute('INSERT OR IGNORE INTO utility SELECT id,1,1 FROM building')
        d.executemany('INSERT OR IGNORE INTO coords VALUES(?,?,?)',[(b,i%10*20,i//10*20) for i,(b,) in enumerate(d.execute('SELECT id FROM building ORDER BY id'))])
        d.execute('PRAGMA user_version=10')
    return d

def quest(d,n,name,complete=False):
    item,q,reward=QUEST[name]
    with d:
        d.execute('BEGIN IMMEDIATE'); old.require_npc(d,n)
        if not complete: d.execute('INSERT OR IGNORE INTO quest VALUES(?,?,0)',(n,name)); return
        if not d.execute('UPDATE quest SET done=1 WHERE npc=? AND name=? AND done=0',(n,name)).rowcount: raise ValueError('No active quest')
        items.take(d,'inventory','npc',n,item,q); d.execute('UPDATE profile SET money=money+? WHERE npc=?',(reward,n)); economy.xp(d,n,'quest',15)

def research(d,n,tech):
    if tech not in TECH: return old.research(d,n,tech)
    pre,item,q=TECH[tech]
    with d:
        d.execute('BEGIN IMMEDIATE')
        if not d.execute('SELECT 1 FROM research WHERE npc=? AND tech=?',(n,pre)).fetchone(): raise ValueError('Prerequisite')
        d.execute('INSERT INTO research VALUES(?,?)',(n,tech)); items.take(d,'inventory','npc',n,item,q); economy.xp(d,n,'research',30)

def specialize(d,n,skill):
    with d:
        if not d.execute('SELECT 1 FROM skill WHERE npc=? AND name=? AND xp>=100',(n,skill)).fetchone(): raise ValueError('Requires 100 XP')
        d.execute('INSERT OR IGNORE INTO specialty VALUES(?,?)',(n,skill))

def join(d,n,f):
    with d: d.execute('INSERT INTO membership VALUES(?,?) ON CONFLICT(npc) DO UPDATE SET faction=excluded.faction',(n,f))

def quote(d,b,i):
    q=d.execute('SELECT qty FROM stock WHERE building=? AND item=?',(b,i)).fetchone()[0]
    return max(1,economy.PRICES[i]*(150-min(100,q*2))//100)

def advance(d,hours):
    if type(hours) is not int or not 1<=hours<=168: raise ValueError('Invalid hours')
    for _ in range(hours):
        old.advance(d,1)
        with d:
            d.execute('UPDATE needs SET thirst=min(100,thirst+5)')
            for (n,) in d.execute("SELECT needs.npc FROM needs JOIN inventory USING(npc) WHERE thirst>=40 AND item='water'").fetchall():
                items.take(d,'inventory','npc',n,'water',1); d.execute('UPDATE needs SET thirst=max(0,thirst-40) WHERE npc=?',(n,))
            day=d.execute('SELECT minute/1440 FROM clock').fetchone()[0]
            if d.execute('INSERT OR IGNORE INTO expansion_event VALUES(?,?)',(day,['market','science','civic'][day%3])).rowcount and day%3==0:
                d.execute('UPDATE stock SET qty=qty+5 WHERE qty<20')

def export(d):
    w=old.export_world(d); w['coordinates']=d.execute('SELECT * FROM coords ORDER BY building').fetchall(); return w

def verify(d):
    old.verify(d)
    for table,source in [('needs','npc'),('utility','building'),('coords','building')]:
        if d.execute(f'SELECT count(*) FROM {table}').fetchone()!=d.execute(f'SELECT count(*) FROM {source}').fetchone(): raise RuntimeError(table)
    return {'modules':d.execute('SELECT * FROM module ORDER BY id').fetchall(),'schema':10,'minute':d.execute('SELECT minute FROM clock').fetchone()[0]}

def test():
    old.test()
    with tempfile.TemporaryDirectory() as t:
        p=Path(t)/'world.db'; d=old.connect(p); d.close(); d=connect(p); n='N001'
        assert len(verify(d)['modules'])==15; print('PASS migration and registry')
        quest(d,n,'water_supply'); quest(d,n,'water_supply',True); assert d.execute('SELECT done FROM quest WHERE npc=? AND name=?',(n,'water_supply')).fetchone()==(1,); print('PASS expanded quest')
        with d: economy.xp(d,n,'crafting',100); items.add(d,'inventory','npc',n,'ore',2); items.add(d,'inventory','npc',n,'sample',2)
        specialize(d,n,'crafting'); research(d,n,'materials'); research(d,n,'medicine'); print('PASS specialization and research')
        join(d,n,'science'); assert d.execute('SELECT faction FROM membership WHERE npc=?',(n,)).fetchone()==('science',); print('PASS membership')
        b,i=d.execute('SELECT building,item FROM stock LIMIT 1').fetchone(); assert quote(d,b,i)>0; assert len(export(d)['coordinates'])==67; print('PASS market quote and coordinates')
        start=time.monotonic(); advance(d,48); verify(d); print(f'PASS 48-hour simulation ({time.monotonic()-start:.2f}s)')
        old.snapshot(d,Path(t)/'backup-v10.db'); before=verify(d); d.close(); d=connect(Path(t)/'backup-v10.db'); assert verify(d)==before; d.close(); print('PASS backup and reopen')

def main():
    p=argparse.ArgumentParser(); p.add_argument('--db',default='world151.db'); p.add_argument('--test',action='store_true'); p.add_argument('--advance',type=int); p.add_argument('--export',action='store_true'); p.add_argument('--backup'); a=p.parse_args()
    if a.test: return test()
    d=connect(a.db)
    try:
        if a.advance is not None: advance(d,a.advance)
        if a.backup: old.snapshot(d,a.backup)
        print(json.dumps(export(d) if a.export else verify(d),indent=2))
    finally: d.close()
if __name__=='__main__': main()
