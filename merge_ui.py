from visual30 import Controller as Base
from legacy_ui import PAGES as OLD_PAGES, page_data as old_data
from visual import snapshot, inventory
import rpg30, rpg20
PAGES=(*OLD_PAGES,'System')
class Controller(Base):
 def execute(self, command):
  p=command.split(); d,n=self.db,self.npc
  if len(p)==2 and p[0]=='social': return rpg30.social(d,n,p[1])
  if p==['visit']: return rpg30.visit(d,n)
  if len(p)==3 and p[0]=='contract' and p[1] in ('accept','complete'): return rpg30.contract(d,n,p[2],p[1]=='complete')
  if len(p)==2 and p[0]=='renovate': return rpg20.renovate(d,p[1],n)
  return super().execute(command)
def page_data(c,page,search=''):
 if page=='System':
  d,n=c.db,c.npc
  out=[(f'{t}: {d.execute(q,(n,) if "?" in q else ()).fetchone()[0]}',[]) for t,q in [('Schritte','select steps from transit where npc=?'),('Komfort','select comfort from housing where npc=?'),('Sozialpunkte','select score from social_score where npc=?'),('Wetter','select weather from climate'),('Takte','select ticks from diagnostic')]]
  out.append(('Dienstleistung',[('Besuchen','visit')]))
  out.extend((f'NPC {other}', [('Kontakt','social '+other)]) for other,r,b in snapshot(c)['occupants'] if other!=n and r==snapshot(c)['room'])
  out.extend((f'Vertrag {i}', [('Abgeben','contract complete '+i)] if done==0 else []) for i,done in d.execute('select item,done from contract where npc=?',(n,)))
  out.append(('Liefervertrag Nahrung',[('Annehmen','contract accept food')]))
  out.extend((f'Erfolg: {a}',[]) for a, in d.execute('select name from achievement where npc=?',(n,)))
  out.extend((f'{i}: {v}',[]) for i,v in d.execute('select * from module order by 1'))
 elif page=='Slots':
  out=[]
  for i,name,q,slot,equipped in inventory(c):
   a=[]
   if i in ('food','water'): a.append(('Verbrauchen','consume '+i))
   if equipped:a.append(('Ablegen','unequip '+equipped))
   elif slot:a.append(('Ausrüsten','equip '+i))
   out.append((f'{name} ×{q} | {equipped or "Inventar"}',a))
 else:return old_data(c,page,search)
 return [e for e in out if search.casefold() in e[0].casefold()]
def paginate(data,offset,size=20):
 offset=max(0,min(offset,max(0,(len(data)-1)//size*size)))
 return data[offset:offset+size],offset,len(data)
