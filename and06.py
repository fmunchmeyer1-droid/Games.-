from visual import inventory

def items(c,query='',equipped=False):
 return [r for r in inventory(c) if query.casefold() in r[1].casefold() and (not equipped or r[4])]
def equip_drop(c,item,slot):
 if not any(r[0]==item and r[3]==slot for r in inventory(c)):raise ValueError('Unpassender Slot')
 return c.execute('equip '+item)
