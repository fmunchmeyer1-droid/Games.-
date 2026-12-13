"""Unified headless entry point for Nexus RPG01–40."""
import argparse
import json
from pathlib import Path
import sqlite3
import rpg40

def audit(db):
    result = rpg40.verify(db)
    actual = {row[0] for row in db.execute('SELECT name FROM module')} if 'name' in [r[1] for r in db.execute('PRAGMA table_info(module)')] else {row[0] for row in db.execute('SELECT * FROM module')}
    expected = {f'RPG{i:02}' for i in range(1,41)}
    if actual != expected:
        raise ValueError(f'Module mismatch: missing={expected-actual}, extra={actual-expected}')
    return dict(result, schema=13, modules=sorted(actual))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db',default='world30.db'); p.add_argument('--npc',default='N001')
    s=p.add_subparsers(dest='command',required=True)
    s.add_parser('status'); a=s.add_parser('advance'); a.add_argument('hours',type=int)
    a=s.add_parser('act'); a.add_argument('action'); a.add_argument('--arg',type=json.loads)
    a=s.add_parser('backup'); a.add_argument('destination',type=Path)
    a=p.parse_args()
    if a.command=='backup' and not Path(a.db).is_file(): p.error('Source database does not exist')
    d=rpg40.connect(a.db)
    try:
        if a.command=='advance': rpg40.advance(d,a.hours)
        if a.command=='act': rpg40.act(d,a.npc,a.action,a.arg)
        result=audit(d)
        if a.command=='backup':
            with a.destination.open('xb'): pass
            try:
                target=sqlite3.connect(a.destination)
                try: d.backup(target); audit(target)
                finally: target.close()
            except Exception:
                a.destination.unlink(); raise
        print(json.dumps(result,indent=2))
    finally: d.close()
if __name__=='__main__': main()
