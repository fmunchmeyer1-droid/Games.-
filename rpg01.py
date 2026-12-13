"""Living World RPG01: standard-library SQLite simulation foundation."""
import argparse
import sqlite3
import tempfile
from pathlib import Path

SCHEMA = '''
CREATE TABLE IF NOT EXISTS district(id TEXT PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS building(id TEXT PRIMARY KEY, district TEXT NOT NULL REFERENCES district(id), kind TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS npc(id TEXT PRIMARY KEY, name TEXT NOT NULL, home TEXT NOT NULL REFERENCES building(id));
CREATE TABLE IF NOT EXISTS clock(id INTEGER PRIMARY KEY CHECK(id=1), minute INTEGER NOT NULL CHECK(minute>=0));
CREATE TABLE IF NOT EXISTS event(id INTEGER PRIMARY KEY, minute INTEGER NOT NULL, kind TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS home_insert BEFORE INSERT ON npc WHEN (SELECT kind FROM building WHERE id=NEW.home) != 'residential' BEGIN SELECT RAISE(ABORT,'Home must be residential'); END;
CREATE TRIGGER IF NOT EXISTS home_update BEFORE UPDATE OF home ON npc WHEN (SELECT kind FROM building WHERE id=NEW.home) != 'residential' BEGIN SELECT RAISE(ABORT,'Home must be residential'); END;
CREATE TRIGGER IF NOT EXISTS building_update BEFORE UPDATE OF kind ON building WHEN NEW.kind != 'residential' AND EXISTS(SELECT 1 FROM npc WHERE home=OLD.id) BEGIN SELECT RAISE(ABORT,'Occupied home'); END;
'''

def connect(path):
    db=sqlite3.connect(path)
    db.execute('PRAGMA foreign_keys=ON')
    db.executescript(SCHEMA)
    with db:
        db.execute('INSERT OR IGNORE INTO clock VALUES(1,0)')
    return db

def seed(db):
    with db:
        for i,name in enumerate(('Wohnviertel','Handel','Industrie','Forschung'),1):
            db.execute('INSERT OR IGNORE INTO district VALUES(?,?)',(f'D{i}',name))
        for i in range(1,41):
            kind='residential' if i<=20 else 'shop' if i<=32 else 'industrial' if i<=36 else 'laboratory'
            district='D1' if i<=20 else 'D2' if i<=32 else 'D3' if i<=36 else 'D4'
            db.execute('INSERT OR IGNORE INTO building VALUES(?,?,?)',(f'B{i:03}',district,kind))
        for i in range(1,101):
            db.execute('INSERT OR IGNORE INTO npc VALUES(?,?,?)',(f'N{i:03}',f'Bewohner {i}',f'B{(i-1)//5+1:03}'))

def advance(db, minutes):
    if type(minutes) is not int or minutes<=0: raise ValueError('Positive integer required')
    with db:
        db.execute('UPDATE clock SET minute=minute+? WHERE id=1',(minutes,))
        db.execute("INSERT INTO event(minute,kind) SELECT minute,'time_advanced' FROM clock")

def verify(db):
    if db.execute('PRAGMA integrity_check').fetchall()!=[('ok',)]: raise RuntimeError('Database integrity failed')
    if db.execute('PRAGMA foreign_key_check').fetchall(): raise RuntimeError('Invalid references')
    if db.execute("SELECT count(*) FROM npc JOIN building ON home=building.id WHERE kind!='residential'").fetchone()[0]: raise RuntimeError('Invalid homes')
    return {t:db.execute(f'SELECT count(*) FROM {t}').fetchone()[0] for t in ('district','building','npc','event')}

def self_test():
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)/'test.db'; db=connect(p); seed(db); seed(db)
        assert verify(db)==dict(district=4,building=40,npc=100,event=0)
        print('PASS seed and idempotence')
        for sql in ("INSERT INTO npc VALUES('bad','bad','missing')", "INSERT INTO npc VALUES('bad','bad','B021')", "UPDATE npc SET home='B021' WHERE id='N001'", "UPDATE building SET kind='shop' WHERE id='B001'", "INSERT INTO npc VALUES('N001','duplicate','B001')"):
            try:
                with db: db.execute(sql)
            except sqlite3.IntegrityError: pass
            else: raise AssertionError(sql)
        print('PASS five invalid entity mutations rejected')
        advance(db,60)
        try: advance(db,-1)
        except ValueError: pass
        else: raise AssertionError('negative time')
        db.close(); db=connect(p)
        assert db.execute('SELECT minute FROM clock').fetchone()==(60,)
        assert verify(db)['event']==1
        db.close(); print('PASS time, event, persistence and database integrity')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db',default='living_world.db'); parser.add_argument('--test',action='store_true'); parser.add_argument('--advance',type=int)
    args=parser.parse_args()
    if args.test: self_test()
    else:
        db=connect(args.db); seed(db)
        if args.advance is not None: advance(db,args.advance)
        print(verify(db)); print('World minute:',db.execute('SELECT minute FROM clock').fetchone()[0]); db.close()
