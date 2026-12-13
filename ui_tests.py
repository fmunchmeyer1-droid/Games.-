import tempfile, unittest
from main import Controller, PAGES, page_data
class Tests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(); self.c=Controller(self.tmp.name+'/world.db')
 def tearDown(self): self.c.close(); self.tmp.cleanup()
 def test_pages(self):
  for p in PAGES: self.assertTrue(page_data(self.c,p),p)
 def test_search(self):
  self.assertEqual(len(page_data(self.c,'Inventar','Katalog:')),250)
  self.assertEqual(page_data(self.c,'NPC','zzzzzz'),[])
 def test_selection(self):
  self.c.execute('npc N002'); self.assertEqual(self.c.npc,'N002'); self.assertIn('N002',page_data(self.c,'NPC')[0][0])
 def test_pause(self):
  self.c.execute('pause'); before=self.c.db.execute('select minute from clock').fetchone(); self.c.execute('tick 1'); self.assertEqual(before,self.c.db.execute('select minute from clock').fetchone()); self.c.execute('resume'); self.c.execute('tick 1'); self.assertNotEqual(before,self.c.db.execute('select minute from clock').fetchone())
 def test_quest(self):
  cmd=page_data(self.c,'Quests')[0][1][0][1]; self.c.execute(cmd); self.assertIn('Aktiv',page_data(self.c,'Quests')[0][0])
 def test_study(self):
  self.c.execute('study engineering'); self.assertTrue(any('10 XP' in t for t,a in page_data(self.c,'Skills')))
 def test_invalid(self):
  with self.assertRaises(ValueError): self.c.execute('npc invalid')
  self.assertEqual(self.c.npc,'N001')
if __name__=='__main__': unittest.main(verbosity=2)
