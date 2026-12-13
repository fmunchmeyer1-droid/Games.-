"""RPG31–40 headless extension; schema 13, integer game currency."""
import sqlite3, argparse, json
import rpg30 as old
import rpg01 as base
import rpg05 as items
from rpg03_2 import debit
DDL = '''
CREATE TABLE IF NOT EXISTS farm(npc TEXT PRIMARY KEY REFERENCES npc(id), ready INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS deposit(npc TEXT PRIMARY KEY REFERENCES npc(id), balance INTEGER NOT NULL CHECK(balance>=0));
CREATE TABLE IF NOT EXISTS policy(npc TEXT PRIMARY KEY REFERENCES npc(id), expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS permit(npc TEXT PRIMARY KEY REFERENCES npc(id));
CREATE TABLE IF NOT EXISTS ballot(npc TEXT REFERENCES npc(id), day INTEGER, choice TEXT CHECK(choice IN ('yes','no')), PRIMARY KEY(npc,day));
CREATE TABLE IF NOT EXISTS message(id INTEGER PRIMARY KEY, sender TEXT REFERENCES npc(id), recipient TEXT REFERENCES npc(id), body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS development(building TEXT PRIMARY KEY REFERENCES building(id), funding INTEGER NOT NULL CHECK(funding BETWEEN 0 AND 100));
CREATE TABLE IF NOT EXISTS audit40(id INTEGER PRIMARY KEY, module TEXT NOT NULL, npc TEXT REFERENCES npc(id), minute INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS resource40(npc TEXT PRIMARY KEY REFERENCES npc(id), day INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS factory40(npc TEXT PRIMARY KEY REFERENCES npc(id), ready INTEGER NOT NULL);
'''
def connect(path):
    with sqlite3.connect(path) as p: v=p.execute('pragma user_version').fetchone()[0]
    p.close()
    if v>13: raise ValueError('Unsupported schema')
    d=old.connect(path) if v<13 else base.connect(path)
    try:
        with d:
            d.executescript('BEGIN IMMEDIATE;'+DDL)
            d.executemany('INSERT OR IGNORE INTO module VALUES(?,?)',[(f'RPG{i}', '0.40.0') for i in range(31,41)])
            d.execute('pragma user_version=13')
        return d
    except Exception:
        d.close(); raise

def now(d): return d.execute('SELECT minute FROM clock').fetchone()[0]
def require(d,n):
    if not d.execute('SELECT 1 FROM npc WHERE id=?',(n,)).fetchone(): raise ValueError('Unknown NPC')
def act(d,n,action,arg=None):
    with d:
        d.execute('BEGIN IMMEDIATE'); require(d,n); t=now(d)
        if action=='plant':
            debit(d,n,5); d.execute('INSERT INTO farm VALUES(?,?)',(n,t+1440)); m=31
        elif action=='harvest':
            if not d.execute('DELETE FROM farm WHERE npc=? AND ready<=?',(n,t)).rowcount: raise ValueError('Crop not ready')
            items.add(d,'inventory','npc',n,'food',3); m=31
        elif action=='mine':
            if d.execute('SELECT 1 FROM resource40 WHERE npc=? AND day=?',(n,t//1440)).fetchone(): raise ValueError('Daily limit')
            d.execute('INSERT OR REPLACE INTO resource40 VALUES(?,?)',(n,t//1440)); items.add(d,'inventory','npc',n,'ore',2); m=32
        elif action=='produce':
            items.take(d,'inventory','npc',n,'ore',2); d.execute('INSERT INTO factory40 VALUES(?,?)',(n,t+60)); m=33
        elif action=='collect':
            if not d.execute('DELETE FROM factory40 WHERE npc=? AND ready<=?',(n,t)).rowcount: raise ValueError('Order not ready')
            items.add(d,'inventory','npc',n,'tool',1); m=33
        elif action in ('deposit','withdraw'):
            if type(arg) is not int or not 1<=arg<=1000000: raise ValueError('Invalid amount')
            if action=='deposit':
                debit(d,n,arg); d.execute('INSERT INTO deposit VALUES(?,?) ON CONFLICT(npc) DO UPDATE SET balance=balance+excluded.balance',(n,arg))
            else:
                if not d.execute('UPDATE deposit SET balance=balance-? WHERE npc=? AND balance>=?',(arg,n,arg)).rowcount: raise ValueError('Insufficient deposit')
                d.execute('UPDATE profile SET money=money+? WHERE npc=?',(arg,n))
            m=34
        elif action=='insure':
            if d.execute('SELECT 1 FROM policy WHERE npc=? AND expires>?',(n,t)).fetchone(): raise ValueError('Active policy')
            debit(d,n,10); d.execute('INSERT OR REPLACE INTO policy VALUES(?,?)',(n,t+10080)); m=35
        elif action=='permit':
            debit(d,n,20); d.execute('INSERT INTO permit VALUES(?)',(n,)); m=36
        elif action=='vote':
            if arg not in ('yes','no'): raise ValueError('Invalid vote')
            d.execute('INSERT INTO ballot VALUES(?,?,?)',(n,t//1440,arg)); m=37
        elif action=='message':
            recipient,body=arg; require(d,recipient)
            if not isinstance(body,str) or not 1<=len(body.strip())<=500: raise ValueError('Invalid message')
            d.execute('INSERT INTO message(sender,recipient,body) VALUES(?,?,?)',(n,recipient,body)); m=38
        elif action=='fund':
            if not d.execute('SELECT 1 FROM permit WHERE npc=?',(n,)).fetchone(): raise ValueError('Permit required')
            debit(d,n,25); d.execute('INSERT INTO development VALUES(?,25) ON CONFLICT(building) DO UPDATE SET funding=funding+25',(arg,)); m=39
        else: raise ValueError('Unknown action')
        d.execute('INSERT INTO audit40(module,npc,minute) VALUES(?,?,?)',(f'RPG{m}',n,t))
def advance(d,hours): old.advance(d,hours)
def verify(d):
    import rpg20
    r=rpg20.verify(d)
    if r['module']!=40 or d.execute('pragma user_version').fetchone()!=(13,): raise ValueError('Registry/schema mismatch')
    if d.execute('pragma integrity_check').fetchone()!=('ok',) or d.execute('pragma foreign_key_check').fetchone(): raise ValueError('Database integrity failure')
    return dict(r,audit=d.execute('SELECT count(*) FROM audit40').fetchone()[0])
if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--db',default='world40.db'); p.add_argument('--npc',default='N001'); p.add_argument('--action'); p.add_argument('--arg',help='JSON argument'); p.add_argument('--advance',type=int); a=p.parse_args(); d=connect(a.db)
    try:
        if a.action: act(d,a.npc,a.action,json.loads(a.arg) if a.arg else None)
        if a.advance is not None: advance(d,a.advance)
        print(json.dumps(verify(d)))
    finally: d.close()
