"""RPG02: persistent NPC profiles, households and simplified daily simulation."""
import argparse, json, sqlite3, tempfile
from pathlib import Path
import rpg01 as base
import rpg01_1 as core

SCHEMA = [
'''CREATE TABLE IF NOT EXISTS household(id TEXT PRIMARY KEY, building TEXT NOT NULL REFERENCES building(id))''',
'''CREATE TABLE IF NOT EXISTS profile(npc TEXT PRIMARY KEY REFERENCES npc(id), household TEXT NOT NULL UNIQUE REFERENCES household(id), age INTEGER NOT NULL CHECK(age>=18), job TEXT NOT NULL, workplace TEXT REFERENCES building(id), money INTEGER NOT NULL CHECK(money>=0), hunger INTEGER NOT NULL CHECK(hunger BETWEEN 0 AND 100), energy INTEGER NOT NULL CHECK(energy BETWEEN 0 AND 100), activity TEXT NOT NULL)''',
'''CREATE TABLE IF NOT EXISTS relation(a TEXT REFERENCES npc(id), b TEXT REFERENCES npc(id), kind TEXT NOT NULL, PRIMARY KEY(a,b), CHECK(a<b))''',
'''CREATE TRIGGER IF NOT EXISTS sync_home AFTER UPDATE OF home ON npc BEGIN UPDATE household SET building=NEW.home WHERE id=(SELECT household FROM profile WHERE npc=NEW.id); END''']

def connect(path):
    db=sqlite3.connect(path); version=db.execute('PRAGMA user_version').fetchone()[0]; db.close()
    if version>2: raise ValueError('Unsupported schema')
    db=core.connect(path) if version<2 else base.connect(path)
    with db:
        for sql in SCHEMA: db.execute(sql)
        db.execute('PRAGMA user_version=2')
    return db

def seed(db):
    base.seed(db)
    with db:
        for i,(npc,home) in enumerate(db.execute('SELECT id,home FROM npc ORDER BY id').fetchall()):
            if db.execute('SELECT 1 FROM profile WHERE npc=?',(npc,)).fetchone(): continue
            h='APT-'+npc
            db.execute('INSERT INTO household VALUES(?,?)',(h,home))
            job,work=('Handel',f'B{21+i%12:03}') if i%3==0 else ('Forschung',f'B{37+i%4:03}') if i%3==1 else ('Industrie',f'B{33+i%4:03}')
            db.execute('INSERT INTO profile VALUES(?,?,?,?,?,?,?,?,?)',(npc,h,20+i%45,job,work,1000+i*25,20,90,'home'))
        ids=[r[0] for r in db.execute('SELECT id FROM npc ORDER BY id')]
        for a,b in zip(ids[::2],ids[1::2]): db.execute('INSERT OR IGNORE INTO relation VALUES(?,?,?)',(a,b,'siblings'))

def advance(db,minutes):
    if type(minutes) is not int or not 1<=minutes<=10080: raise ValueError('1–10080 minutes required')
    with db:
        now=db.execute('SELECT minute FROM clock').fetchone()[0]
        for t in range(now+1,now+minutes+1):
            hour=t//60%24
            activity='sleep' if hour<6 or hour>=23 else 'work' if 9<=hour<17 else 'home'
            db.execute('UPDATE profile SET activity=?',(activity,))
            if t%60==0:
                db.execute('UPDATE profile SET hunger=min(100,hunger+4), energy=max(0,min(100,energy+?))',(8 if activity=='sleep' else -3,))
                if hour in (7,12,19): db.execute('UPDATE profile SET hunger=max(0,hunger-35),money=money-5 WHERE money>=5')
                if hour==17: db.execute('UPDATE profile SET money=money+80 WHERE workplace IS NOT NULL')
        db.execute('UPDATE clock SET minute=?',(now+minutes,)); core.emit(db,'npc_simulation',{'minutes':minutes})

def verify(db):
    result=core.verify(db); counts={t:db.execute(f'SELECT count(*) FROM {t}').fetchone()[0] for t in ('profile','household','relation')}
    if counts['profile']!=result['counts']['npc'] or counts['household']!=counts['profile']: raise RuntimeError('Missing profile or household')
    if db.execute('SELECT 1 FROM profile p JOIN npc n ON n.id=p.npc JOIN household h ON h.id=p.household WHERE n.home!=h.building LIMIT 1').fetchone(): raise RuntimeError('Home mismatch')
    result.update(version='0.2.0',life=counts); return result

def profile(db,npc):
    db.row_factory=sqlite3.Row
    try:
        row=db.execute('SELECT p.*,n.name,n.home FROM profile p JOIN npc n ON n.id=p.npc WHERE p.npc=?',(npc,)).fetchone()
        if row is None: raise ValueError('Unknown NPC')
        return dict(row)
    finally: db.row_factory=None

def test():
    core.test()
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'world.db'; db=core.connect(path); base.seed(db); core.move(db,'N001','B002'); db.close()
        db=connect(path); seed(db); seed(db); assert verify(db)['life']==dict(profile=100,household=100,relation=50); assert profile(db,'N001')['home']=='B002'; print('PASS migration and idempotence')
        core.move(db,'N001','B003'); assert verify(db)['life']['profile']==100; print('PASS synchronized home move')
        before=profile(db,'N001')['money']; advance(db,1440); assert profile(db,'N001')['money']==before+65; assert profile(db,'N001')['activity']=='sleep'; print('PASS daily simulation and income')
        try: advance(db,0)
        except ValueError: pass
        else: raise AssertionError('Invalid time accepted')
        print('PASS invalid time rejected')
        db.close(); db=connect(path); seed(db); assert profile(db,'N001')['money']==before+65; verify(db); print('PASS persistent NPC state'); db.close()

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--db',default='living_world.db'); p.add_argument('--test',action='store_true'); p.add_argument('--advance',type=int); p.add_argument('--npc'); p.add_argument('--move',nargs=2); p.add_argument('--backup'); a=p.parse_args()
    if a.test: test(); return
    db=connect(a.db)
    try:
        seed(db)
        if a.move: core.move(db,*a.move)
        if a.advance is not None: advance(db,a.advance)
        result=verify(db)
        if a.backup: core.backup(db,a.backup)
        print(json.dumps(profile(db,a.npc) if a.npc else result,ensure_ascii=False,indent=2))
    finally: db.close()
if __name__=='__main__': main()
