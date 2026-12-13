"""RPG05–07 extension: crafting, equipment, commerce and skills."""
import argparse, json, tempfile
from pathlib import Path
import rpg05 as old
import rpg01 as base
import rpg01_1 as core
RECIPES={'tool':({'ore':2},'crafting'), 'chip':({'ore':1},'crafting'), 'kit':({'chip':1,'sample':1},'crafting')}
PRICES={'food':5,'water':3,'ore':10,'chip':25,'tool':40,'coat':30,'kit':60,'sample':20}
def connect(path):
    import sqlite3
    with sqlite3.connect(path) as c: v=c.execute('PRAGMA user_version').fetchone()[0]
    c.close()
    if v>8: raise ValueError('Unsupported schema')
    db=old.connect(path) if v<8 else base.connect(path)
    old.seed(db)
    with db:
        for sql in [
          'CREATE TABLE IF NOT EXISTS skill(npc TEXT REFERENCES npc(id),name TEXT,xp INTEGER NOT NULL CHECK(xp>=0),PRIMARY KEY(npc,name))',
          'CREATE TABLE IF NOT EXISTS condition(npc TEXT,slot TEXT,durability INTEGER NOT NULL CHECK(durability BETWEEN 0 AND 100),quality TEXT NOT NULL,PRIMARY KEY(npc,slot),FOREIGN KEY(npc,slot) REFERENCES equipment(npc,slot) ON DELETE CASCADE)',
          'CREATE TABLE IF NOT EXISTS merchant(building TEXT PRIMARY KEY REFERENCES building(id),cash INTEGER NOT NULL CHECK(cash>=0))',
          'CREATE TABLE IF NOT EXISTS stock(building TEXT REFERENCES merchant(building),item TEXT REFERENCES item(id),qty INTEGER NOT NULL CHECK(qty>=0),PRIMARY KEY(building,item))']:
            db.execute(sql)
        for (b,) in db.execute("SELECT id FROM building WHERE kind='shop'").fetchall():
            if db.execute('INSERT OR IGNORE INTO merchant VALUES(?,10000)',(b,)).rowcount:
                db.executemany('INSERT INTO stock VALUES(?,?,20)',[(b,i) for i in PRICES])
        db.execute("INSERT OR IGNORE INTO condition SELECT npc,slot,100,'standard' FROM equipment")
        db.execute('PRAGMA user_version=8')
    return db

def xp(db,n,skill,amount):
    db.execute('INSERT INTO skill VALUES(?,?,?) ON CONFLICT(npc,name) DO UPDATE SET xp=xp+excluded.xp',(n,skill,amount))
def craft(db,n,item):
    if item not in RECIPES: raise ValueError('Unknown recipe')
    ingredients,skill=RECIPES[item]
    with db:
        db.execute('BEGIN IMMEDIATE')
        for i,q in ingredients.items(): old.take(db,'inventory','npc',n,i,q)
        old.add(db,'inventory','npc',n,item,1); xp(db,n,skill,20)
        core.emit(db,'crafted',{'npc':n,'item':item})
def equip(db,n,item):
    # Slot metadata describes the equipped stack, not individual instances.
    old.equip(db,n,item)
    with db: db.execute("INSERT OR IGNORE INTO condition SELECT npc,slot,100,'standard' FROM equipment WHERE npc=?",(n,))
def use(db,n,slot,repair=False):
    with db:
        db.execute('BEGIN IMMEDIATE')
        r=db.execute('SELECT durability FROM condition WHERE npc=? AND slot=?',(n,slot)).fetchone()
        if not r: raise ValueError('Empty slot')
        if repair:
            if r[0]==100: raise ValueError('Already repaired')
            old.take(db,'inventory','npc',n,'ore',1); d=min(100,r[0]+30)
        else:
            if r[0]==0: raise ValueError('Broken equipment')
            d=max(0,r[0]-10); xp(db,n,'equipment',5)
        db.execute('UPDATE condition SET durability=? WHERE npc=? AND slot=?',(d,n,slot))
def trade(db,n,b,item,q,sell=False):
    if type(q) is not int or not 1<=q<=1000 or item not in PRICES: raise ValueError('Invalid trade')
    with db:
        db.execute('BEGIN IMMEDIATE')
        if not db.execute('SELECT 1 FROM position p JOIN room r ON r.id=p.room JOIN service s ON s.building=r.building JOIN clock c ON c.id=1 WHERE p.npc=? AND r.building=? AND (c.minute/60)%24>=s.opens AND (c.minute/60)%24<s.closes',(n,b)).fetchone(): raise ValueError('Shop inaccessible or closed')
        row=db.execute('SELECT qty FROM stock WHERE building=? AND item=?',(b,item)).fetchone()
        if not row: raise ValueError('Unknown stock')
        price=max(1,PRICES[item]*(150-min(100,row[0]*2))//100); total=q*(max(1,price//2) if sell else price)
        if sell:
            if not db.execute('UPDATE merchant SET cash=cash-? WHERE building=? AND cash>=?',(total,b,total)).rowcount: raise ValueError('Merchant funds')
            old.take(db,'inventory','npc',n,item,q); db.execute('UPDATE profile SET money=money+? WHERE npc=?',(total,n)); delta=q
        else:
            if row[0]<q: raise ValueError('Insufficient stock')
            if not db.execute('UPDATE profile SET money=money-? WHERE npc=? AND money>=?',(total,n,total)).rowcount: raise ValueError('Insufficient funds')
            old.add(db,'inventory','npc',n,item,q); db.execute('UPDATE merchant SET cash=cash+? WHERE building=?',(total,b)); delta=-q
        db.execute('UPDATE stock SET qty=qty+? WHERE building=? AND item=?',(delta,b,item)); xp(db,n,'trade',q*5); core.emit(db,'trade',{'npc':n,'building':b,'item':item,'qty':q,'sell':sell,'total':total})
def status(db,n):
    return {'world':old.verify(db),'inventory':db.execute('SELECT item,qty FROM inventory WHERE npc=?',(n,)).fetchall(),'skills':[(s,x,1+x//100) for s,x in db.execute('SELECT name,xp FROM skill WHERE npc=?',(n,))],'equipment':db.execute('SELECT e.slot,e.item,c.durability,c.quality FROM equipment e JOIN condition c USING(npc,slot) WHERE e.npc=?',(n,)).fetchall()}
def test():
    old.test()
    with tempfile.TemporaryDirectory() as t:
        p=Path(t)/'world.db'; db=connect(p); n='N001'; b=db.execute('SELECT building FROM merchant LIMIT 1').fetchone()[0]
        with db:
            db.execute('UPDATE clock SET minute=600'); db.execute('UPDATE position SET room=? WHERE npc=?',(b+'-hall',n)); db.execute('UPDATE profile SET money=1000 WHERE npc=?',(n,))
        trade(db,n,b,'ore',3); print('PASS purchase')
        craft(db,n,'tool'); assert status(db,n)['skills']; print('PASS crafting and XP')
        equip(db,n,'tool'); use(db,n,'hand'); assert status(db,n)['equipment'][0][2]==90; use(db,n,'hand',True); assert status(db,n)['equipment'][0][2]==100; print('PASS equipment wear and repair')
        before=status(db,n)
        try: craft(db,n,'tool')
        except ValueError: pass
        else: raise AssertionError('Expected insufficient materials')
        assert status(db,n)==before; print('PASS crafting rollback')
        trade(db,n,b,'food',1,True); print('PASS sale')
        before=status(db,n); db.close(); db=connect(p); assert status(db,n)==before; assert not db.execute('PRAGMA foreign_key_check').fetchone(); db.close(); print('PASS persistence and integrity')
def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--db',default='living_world.db'); p.add_argument('--test',action='store_true'); p.add_argument('--npc',default='N001'); p.add_argument('--craft'); p.add_argument('--equip'); p.add_argument('--use'); p.add_argument('--repair'); p.add_argument('--buy',nargs=3); p.add_argument('--sell',nargs=3); a=p.parse_args()
    if a.test: test(); return
    db=connect(a.db)
    try:
        if a.craft: craft(db,a.npc,a.craft)
        if a.equip: equip(db,a.npc,a.equip)
        if a.use: use(db,a.npc,a.use)
        if a.repair: use(db,a.npc,a.repair,True)
        for args,sell in [(a.buy,False),(a.sell,True)]:
            if args: trade(db,a.npc,args[0],args[1],int(args[2]),sell)
        print(json.dumps(status(db,a.npc),indent=2))
    finally: db.close()
if __name__=='__main__': main()
