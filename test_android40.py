import tempfile,unittest
import rpg30
from android40 import Controller,PAGES,page_data
class Android40(unittest.TestCase):
 def test_migration_and_actions(self):
  with tempfile.TemporaryDirectory() as t:
   p=t+'/world30.db'; d=rpg30.connect(p); d.execute("update profile set money=1234 where npc='N001'");d.commit();d.close()
   c=Controller(p)
   try:
    self.assertEqual(c.db.execute("select money from profile where npc='N001'").fetchone()[0],1234)
    for page in (*PAGES,'Slots'): self.assertTrue(page_data(c,page),page)
    for cmd in ('rpg40 plant','rpg40 mine','rpg40 produce','rpg40 deposit 10','rpg40 withdraw 5','rpg40 insure','rpg40 permit','rpg40 vote yes','rpg40 message N002 Hello world','rpg40 fund '+c.db.execute('select id from building limit 1').fetchone()[0]): c.execute(cmd)
    self.assertEqual(c.execute('verify')['module'],40)
    c.execute('tick 24');c.execute('rpg40 harvest');c.execute('rpg40 collect')
    self.assertRaises(ValueError,c.execute,'rpg40 deposit -1')
    c.execute('npc N002');self.assertTrue(any('Hello world' in x[0] for x in page_data(c,'RPG40')))
   finally:c.close()
   c=Controller(p)
   try:self.assertEqual(c.db.execute('select balance from deposit').fetchone(),(5,))
   finally:c.close()
