"""RPG08–15: persistent quests, research, snapshots, world export and events."""
import argparse, json, sqlite3, tempfile
from pathlib import Path
import rpg07_master as old
import rpg01 as base
import rpg01_1 as core
import rpg04 as ai
import rpg05 as items

SCHEMA = '''
CREATE TABLE IF NOT EXISTS quest(npc TEXT REFERENCES npc(id), name TEXT, done INTEGER NOT NULL DEFAULT 0 CHECK(done IN(0,1)), PRIMARY KEY(npc,name));
CREATE TABLE IF NOT EXISTS research(npc TEXT REFERENCES npc(id), tech TEXT, PRIMARY KEY(npc,tech));
CREATE TABLE IF NOT EXISTS faction(id TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS reputation(npc TEXT REFERENCES npc(id), faction TEXT REFERENCES faction(id), score INTEGER NOT NULL CHECK(score BETWEEN -100 AND 100), PRIMARY KEY(npc,faction));
CREATE TABLE IF NOT EXISTS world_event(day INTEGER PRIMARY KEY, kind TEXT NOT NULL);
'''
TECH={'materials':(None, 'ore',2), 'electronics':('materials','chip',1)}
MODULES=('RPG08','RPG09','RPG10','RPG11','RPG12','RPG13','RPG14','RPG15')
def connect(path):
    with sqlite3.connect(path) as probe: v=probe.execute('PRAGMA user_version').fetchone()[0]
    probe.close()
    if v>9: raise ValueError('Unsupported schema')
    db=old.connect(path) if v<9 else base.connect(path)
    with db:
        db.executescript('BEGIN IMMEDIATE;'+SCHEMA)
        db.executemany('INSERT OR IGNORE INTO faction VALUES(?)',[(x,) for x in ('science','commerce','civic')])
        db.execute('PRAGMA user_version=9')
    return db

def require_npc(db,n):
    if not db.execute('SELECT 1 FROM npc WHERE id=?',(n,)).fetchone(): raise ValueError('Unknown NPC')

def quest(db,n,complete=False):
    with db:
        db.execute('BEGIN IMMEDIATE'); require_npc(db,n)
        if not complete:
            db.execute("INSERT OR IGNORE INTO quest VALUES(?,'supply',0)",(n,)); return
        if not db.execute("UPDATE quest SET done=1 WHERE npc=? AND name='supply' AND done=0",(n,)).rowcount: raise ValueError('No active quest')
        items.take(db,'inventory','npc',n,'food',1)
        db.execute('UPDATE profile SET money=money+15 WHERE npc=?',(n,)); old.xp(db,n,'quest',10)
        core.emit(db,'quest_completed',{'npc':n})

def research(db,n,tech):
    if tech not in TECH: raise ValueError('Unknown technology')
    pre,item,q=TECH[tech]
    with db:
        db.execute('BEGIN IMMEDIATE'); require_npc(db,n)
        if pre and not db.execute('SELECT 1 FROM research WHERE npc=? AND tech=?',(n,pre)).fetchone(): raise ValueError('Missing prerequisite')
        if db.execute('SELECT 1 FROM research WHERE npc=? AND tech=?',(n,tech)).fetchone(): raise ValueError('Already researched')
        items.take(db,'inventory','npc',n,item,q); db.execute('INSERT INTO research VALUES(?,?)',(n,tech)); old.xp(db,n,'research',20)

def reputation(db,n,f,delta):
    if type(delta) is not int or not -100<=delta<=100: raise ValueError('Invalid delta')
    with db:
        db.execute('BEGIN IMMEDIATE'); require_npc(db,n)
        if not db.execute('SELECT 1 FROM faction WHERE id=?',(f,)).fetchone(): raise ValueError('Unknown faction')
        db.execute('INSERT INTO reputation VALUES(?,?,?) ON CONFLICT(npc,faction) DO UPDATE SET score=max(-100,min(100,score+excluded.score))',(n,f,delta))

def advance(db,hours):
    if type(hours) is not int or not 1<=hours<=168: raise ValueError('Invalid hours')
    for _ in range(hours):
        ai.advance(db,1)
        day=db.execute('SELECT minute/1440 FROM clock').fetchone()[0]
        with db:
            if db.execute('INSERT OR IGNORE INTO world_event VALUES(?,?)',(day,('market_day','science_day','community_day')[day%3])).rowcount: core.emit(db,'world_event',{'day':day})

def export_world(db):
    return {t:[dict(zip(cols,row)) for row in db.execute('SELECT '+','.join(cols)+' FROM '+t+' ORDER BY '+cols[0])] for t,cols in {'building':['id','district','kind'],'room':['id','building','kind'],'door':['id','a','b','state'],'position':['npc','room']}.items()}

def verify(db):
    result=items.verify(db)
    if db.execute('PRAGMA integrity_check').fetchone()[0]!='ok' or db.execute('PRAGMA foreign_key_check').fetchone(): raise RuntimeError('Database integrity failure')
    return result

def snapshot(db,path):
    p=Path(path)
    if p.exists(): raise ValueError('Backup destination exists')
    with sqlite3.connect(p) as target: db.backup(target)
    target.close()

def status(db,n):
    require_npc(db,n)
    return {'modules':MODULES,'base':old.status(db,n),'quests':db.execute('SELECT name,done FROM quest WHERE npc=?',(n,)).fetchall(),'research':db.execute('SELECT tech FROM research WHERE npc=?',(n,)).fetchall(),'reputation':db.execute('SELECT faction,score FROM reputation WHERE npc=?',(n,)).fetchall(),'events':db.execute('SELECT * FROM world_event ORDER BY day').fetchall()}

def test():
    old.test()
    with tempfile.TemporaryDirectory() as t:
        p=Path(t)/'world.db'; d=connect(p); n='N001'
        quest(d,n); quest(d,n,True)
        try: quest(d,n,True)
        except ValueError: pass
        else: raise AssertionError('duplicate reward')
        print('PASS RPG08 quest and duplicate protection')
        with d: items.add(d,'inventory','npc',n,'ore',2); items.add(d,'inventory','npc',n,'chip',1)
        try: research(d,n,'electronics')
        except ValueError: pass
        else: raise AssertionError('prerequisite')
        research(d,n,'materials'); research(d,n,'electronics'); print('PASS RPG09 prerequisites and research')
        snapshot(d,Path(t)/'backup.db'); b=connect(Path(t)/'backup.db'); assert status(b,n)==status(d,n); b.close(); print('PASS RPG10 snapshot')
        w=export_world(d); assert len(w['position'])==100 and w['door']; print('PASS RPG11 world graph export')
        verify(d); print('PASS RPG12 integrity')
        reputation(d,n,'science',90); reputation(d,n,'science',20); assert status(d,n)['reputation']==[('science',100)]; print('PASS RPG13 reputation bounds')
        advance(d,25); assert len(status(d,n)['events'])>=2; print('PASS RPG14 daily events')
        before=status(d,n); d.close(); d=connect(p); assert status(d,n)==before; d.close(); print('PASS RPG15 persistence')

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--db',default='world.db'); p.add_argument('--npc',default='N001'); p.add_argument('--test',action='store_true'); p.add_argument('--quest',choices=['accept','complete']); p.add_argument('--research',choices=TECH); p.add_argument('--advance',type=int); p.add_argument('--backup'); p.add_argument('--export',action='store_true'); p.add_argument('--reputation',nargs=2); a=p.parse_args()
    if a.test: test(); return
    d=connect(a.db)
    try:
        if a.quest: quest(d,a.npc,a.quest=='complete')
        if a.research: research(d,a.npc,a.research)
        if a.advance is not None: advance(d,a.advance)
        if a.reputation: reputation(d,a.npc,a.reputation[0],int(a.reputation[1]))
        if a.backup: snapshot(d,a.backup)
        print(json.dumps(export_world(d) if a.export else status(d,a.npc),indent=2))
    finally: d.close()
if __name__=='__main__': main()
