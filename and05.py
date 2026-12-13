from visual import snapshot

def furniture(c):
 return c.db.execute('select id,kind from furniture where room=? order by id',(snapshot(c)['room'],)).fetchall()
def interact(c,item):
 if item not in {i for i,k in furniture(c)}:raise ValueError('Nicht im Raum')
 return c.execute('interact '+item)
