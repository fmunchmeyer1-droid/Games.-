"""RPG01.1 extension. Requires the adjacent original rpg01.py."""
import argparse
import json
import sqlite3
import tempfile
from pathlib import Path
import rpg01 as base


def connect(path):
    db = base.connect(path)
    with db:
        version = db.execute('PRAGMA user_version').fetchone()[0]
        if version > 1:
            db.close()
            raise ValueError('Unsupported schema version')
        if 'payload' not in {r[1] for r in db.execute('PRAGMA table_info(event)')}:
            db.execute("ALTER TABLE event ADD COLUMN payload TEXT NOT NULL DEFAULT '{}'")
        db.execute('PRAGMA user_version=1')
    return db


def emit(db, kind, payload):
    db.execute('INSERT INTO event(minute,kind,payload) SELECT minute,?,? FROM clock',
               (kind, json.dumps(payload, ensure_ascii=False, allow_nan=False)))


def advance(db, minutes):
    if type(minutes) is not int or minutes <= 0:
        raise ValueError('Positive integer required')
    with db:
        db.execute('UPDATE clock SET minute=minute+? WHERE id=1', (minutes,))
        emit(db, 'time_advanced', {'minutes': minutes})


def move(db, npc, home):
    with db:
        old = db.execute('SELECT home FROM npc WHERE id=?', (npc,)).fetchone()
        if old is None:
            raise ValueError('Unknown NPC')
        if old[0] == home:
            return False
        db.execute('UPDATE npc SET home=? WHERE id=?', (home, npc))
        emit(db, 'home_changed', {'npc': npc, 'old': old[0], 'new': home})
    return True


def history(db):
    return [dict(id=i, minute=m, kind=k, payload=json.loads(p)) for i,m,k,p in db.execute('SELECT id,minute,kind,payload FROM event ORDER BY id')]


def status(db):
    counts = base.verify(db)
    minute, = db.execute('SELECT minute FROM clock WHERE id=1').fetchone()
    return {'version':'0.1.1', 'counts':counts, 'time':{'day':minute//1440+1,'hour':minute//60%24,'minute':minute%60}}


def verify(db):
    result = status(db)
    last = -1
    now = db.execute('SELECT minute FROM clock').fetchone()[0]
    for event in history(db):
        if not last <= event['minute'] <= now or not isinstance(event['payload'], dict):
            raise RuntimeError('Invalid event history')
        last = event['minute']
    return result


def backup(db, destination):
    path = Path(destination)
    with path.open('xb'):
        pass
    try:
        target = sqlite3.connect(path)
        try:
            db.backup(target)
            if target.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
                raise RuntimeError('Invalid backup')
        finally:
            target.close()
    except Exception:
        path.unlink()
        raise


def test():
    base.self_test()
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp)/'old.db'
        db = base.connect(p); base.seed(db); base.advance(db, 60); db.close()
        db = connect(p)
        assert history(db)[0]['payload'] == {} and status(db)['counts']['npc']==100
        print('PASS legacy migration')
        advance(db, 1440)
        assert status(db)['time']=={'day':2,'hour':1,'minute':0}
        print('PASS day rollover and event payload')
        assert move(db,'N001','B002') and not move(db,'N001','B002')
        assert history(db)[-1]['payload']['old']=='B001'
        print('PASS move and no-op')
        n=len(history(db))
        for home in ('B021','missing'):
            try: move(db,'N001',home)
            except sqlite3.IntegrityError: pass
            else: raise AssertionError('Invalid move accepted')
        assert len(history(db))==n and db.execute("SELECT home FROM npc WHERE id='N001'").fetchone()==('B002',)
        print('PASS invalid move rollback')
        b=Path(tmp)/'backup.db'; backup(db,b)
        try: backup(db,b)
        except FileExistsError: pass
        else: raise AssertionError('Overwrite accepted')
        restored=connect(b); assert verify(restored)==verify(db) and history(restored)==history(db)
        restored.close(); db.close()
        print('PASS backup, restore and overwrite protection')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db',default='living_world.db'); p.add_argument('--test',action='store_true')
    p.add_argument('--advance',type=int); p.add_argument('--move',nargs=2,metavar=('NPC','HOME'))
    p.add_argument('--events',action='store_true'); p.add_argument('--backup'); p.add_argument('--verify',action='store_true')
    a=p.parse_args()
    if a.test: test(); return
    db=connect(a.db)
    try:
        base.seed(db)
        if a.advance is not None: advance(db,a.advance)
        if a.move: move(db,*a.move)
        if a.backup: backup(db,a.backup)
        print(json.dumps(history(db) if a.events else verify(db),ensure_ascii=False,indent=2))
    finally: db.close()

if __name__=='__main__': main()
