"""Additive RPG21–30 prototype, schema 12."""
import sqlite3
import rpg20 as old
import rpg01 as base
import rpg05 as items
import rpg07_master as econ
MODULES=('Transport','Housing','Energy','Environment','Social','Security','Services','Contracts','Achievements','Diagnostics')
def connect(path):
    with sqlite3.connect(path) as probe: v=probe.execute('pragma user_version').fetchone()[0]
    probe.close()
    if v>12: raise ValueError('Unsupported schema')
    d=old.connect(path) if v<12 else base.connect(path)
    with d:
        d.executescript('''BEGIN IMMEDIATE;
        CREATE TABLE IF NOT EXISTS transit(npc TEXT PRIMARY KEY REFERENCES npc(id), steps INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS housing(npc TEXT PRIMARY KEY REFERENCES npc(id), comfort INTEGER CHECK(comfort BETWEEN 0 AND 100));
        CREATE TABLE IF NOT EXISTS energy_grid(building TEXT PRIMARY KEY REFERENCES building(id), demand INTEGER CHECK(demand>=0));
        CREATE TABLE IF NOT EXISTS climate(id INTEGER PRIMARY KEY CHECK(id=1), weather TEXT);
        CREATE TABLE IF NOT EXISTS social_score(npc TEXT PRIMARY KEY REFERENCES npc(id), score INTEGER CHECK(score>=0));
        CREATE TABLE IF NOT EXISTS security_log(id INTEGER PRIMARY KEY, npc TEXT REFERENCES npc(id), detail TEXT);
        CREATE TABLE IF NOT EXISTS service_visit(npc TEXT REFERENCES npc(id), building TEXT REFERENCES building(id), visits INTEGER, PRIMARY KEY(npc,building));
        CREATE TABLE IF NOT EXISTS contract(npc TEXT REFERENCES npc(id), item TEXT REFERENCES item(id), done INTEGER CHECK(done IN(0,1)), PRIMARY KEY(npc,item));
        CREATE TABLE IF NOT EXISTS achievement(npc TEXT REFERENCES npc(id), name TEXT, PRIMARY KEY(npc,name));
        CREATE TABLE IF NOT EXISTS diagnostic(id INTEGER PRIMARY KEY CHECK(id=1), ticks INTEGER);
        ''')
        for table,value in [('transit',0),('housing',50),('social_score',0)]: d.execute(f'INSERT OR IGNORE INTO {table} SELECT id,? FROM npc',(value,))
        d.execute('INSERT OR IGNORE INTO energy_grid SELECT id,10 FROM building')
        d.execute("INSERT OR IGNORE INTO climate VALUES(1,'clear')")
        d.execute('INSERT OR IGNORE INTO diagnostic VALUES(1,0)')
        d.executemany('INSERT OR REPLACE INTO module VALUES(?,?)',[(f'RPG{i:02}','0.30.0') for i in range(21,31)])
        d.execute('pragma user_version=12')
    return d

def record_step(d,n):
    with d:
        d.execute('UPDATE transit SET steps=steps+1 WHERE npc=?',(n,))
        d.execute("INSERT OR IGNORE INTO achievement SELECT npc,'Explorer' FROM transit WHERE npc=? AND steps>=10",(n,))
def social(d,n,other):
    if n==other: raise ValueError('Select another NPC')
    with d:
        if d.execute('SELECT count(*) FROM position WHERE npc IN (?,?) AND room=(SELECT room FROM position WHERE npc=?)',(n,other,n)).fetchone()[0]!=2: raise ValueError('NPC not nearby')
        d.execute('UPDATE social_score SET score=score+1 WHERE npc IN (?,?)',(n,other))
def visit(d,n):
    with d:
        b=d.execute('SELECT building FROM room JOIN position ON room.id=position.room WHERE npc=?',(n,)).fetchone()[0]
        if not b or not d.execute('SELECT 1 FROM service WHERE building=?',(b,)).fetchone(): raise ValueError('No service here')
        d.execute('INSERT INTO service_visit VALUES(?,?,1) ON CONFLICT(npc,building) DO UPDATE SET visits=visits+1',(n,b))
def contract(d,n,item,complete=False):
    with d:
        if not complete: d.execute('INSERT OR IGNORE INTO contract VALUES(?,?,0)',(n,item)); return
        if not d.execute('UPDATE contract SET done=1 WHERE npc=? AND item=? AND done=0',(n,item)).rowcount: raise ValueError('No active contract')
        items.take(d,'inventory','npc',n,item,1); d.execute('UPDATE profile SET money=money+15 WHERE npc=?',(n,))
def advance(d,hours):
    if type(hours) is not int or not 1<=hours<=168: raise ValueError('Invalid hours')
    for _ in range(hours):
        if d.execute('SELECT paused FROM world_control').fetchone()[0]: break
        old.advance(d,1)
        with d:
            d.execute('UPDATE diagnostic SET ticks=ticks+1')
            day=d.execute('SELECT minute/1440 FROM clock').fetchone()[0]
            d.execute('UPDATE climate SET weather=?',(('clear','rain','cloudy')[day%3],))
            d.execute('UPDATE energy_grid SET demand=10+(SELECT count(*) FROM position JOIN room ON room.id=position.room WHERE room.building=energy_grid.building)')
            d.execute('UPDATE housing SET comfort=min(100,comfort+1) WHERE npc IN (SELECT position.npc FROM position JOIN room ON room.id=position.room WHERE room.kind=\'apartment\')')
def verify(d):
    result=old.verify(d)
    if result['module']!=30: raise ValueError('Module registry incomplete')
    return result
