"""Android adapter for schema 13; legacy commands remain available."""
from merge_ui import Controller as Legacy, page_data as legacy_data, PAGES as LEGACY_PAGES, paginate
import rpg40
PAGES=(*LEGACY_PAGES,'RPG40')
class Controller(Legacy):
 def __init__(self,path):
  self.db=rpg40.connect(path); self.npc='N001'
 def execute(self,command):
  p=command.split(maxsplit=3)
  if p==['verify']: return rpg40.verify(self.db)
  if len(p)==2 and p[0]=='tick': return rpg40.advance(self.db,int(p[1]))
  if p and p[0]=='rpg40':
   if len(p)<2: raise ValueError('Aktion fehlt')
   a=p[1]; arg=None
   if a in ('deposit','withdraw','vote','fund') and len(p)==3: arg=int(p[2]) if a in ('deposit','withdraw') else p[2]
   elif a=='message' and len(p)==4: arg=(p[2],p[3])
   elif a not in ('plant','harvest','mine','produce','collect','insure','permit') or len(p)!=2: raise ValueError('Ungültige Parameter')
   return rpg40.act(self.db,self.npc,a,arg)
  return super().execute(command)
def page_data(c,page,search=''):
 if page!='RPG40': return legacy_data(c,page,search)
 d,n=c.db,c.npc
 def val(q,default=0):
  row=d.execute(q,(n,)).fetchone(); return row[0] if row else default
 t=rpg40.now(d)
 out=[(f'RPG31 Anbau | Erntezeit: {val("select ready from farm where npc=?","kein Anbau")}', [('Anbauen (5 G)','rpg40 plant'),('Ernten','rpg40 harvest')]),
 ('RPG32 Rohstoffe',[('Erz abbauen','rpg40 mine')]),
 (f'RPG33 Industrie | Fertig: {val("select ready from factory40 where npc=?","kein Auftrag")}', [('Produzieren','rpg40 produce'),('Abholen','rpg40 collect')]),
 (f'RPG34 Bank | {val("select balance from deposit where npc=?")} G',[('10 G einzahlen','rpg40 deposit 10'),('10 G auszahlen','rpg40 withdraw 10')]),
 (f'RPG35 Versicherung | aktiv: {val("select expires from policy where npc=?")>t}', [('Versichern (10 G)','rpg40 insure')]),
 (f'RPG36 Genehmigung | {val("select count(*) from permit where npc=?")}', [('Beantragen (20 G)','rpg40 permit')]),
 ('RPG37 Abstimmung',[('Ja','rpg40 vote yes'),('Nein','rpg40 vote no')]),
 ('RPG38 Nachrichten | Befehl: rpg40 message N002 Hallo',[]),
 ('RPG39 Stadtentwicklung | Finanzierung je 25 G',[]),
 (f'RPG40 Audit | {val("select count(*) from audit40 where npc=?")}', [('Integrität prüfen','verify')])]
 out.extend((f'Nachricht von {s}: {b}',[]) for s,b in d.execute('select sender,body from message where recipient=? order by id desc limit 100',(n,)))
 out.extend((f'Projekt {b} | {f}/100',[('Finanzieren','rpg40 fund '+b)]) for b,f in d.execute('select building.id,coalesce(development.funding,0) from building left join development on building.id=development.building order by building.id'))
 return [e for e in out if search.casefold() in e[0].casefold()]
