import tempfile,unittest
import rpg20,rpg30
from visual30 import Controller
from visual import snapshot
class Tests(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.p=self.t.name+'/world.db';rpg20.connect(self.p).close();self.c=Controller(self.p)
 def tearDown(self):self.c.close();self.t.cleanup()
 def test_migration(self):self.assertEqual(rpg30.verify(self.c.db)['module'],30)
 def test_move(self):
  s=snapshot(self.c);self.c.execute('walk '+s['allowed'][0]);self.assertEqual(self.c.db.execute('select steps from transit where npc=?',(self.c.npc,)).fetchone(),(1,))
 def test_denial(self):
  with self.assertRaises(ValueError):self.c.execute('walk invalid')
  self.assertEqual(self.c.db.execute('select count(*) from security_log').fetchone(),(1,))
 def test_tick(self):
  self.c.execute('tick 1');self.assertEqual(self.c.db.execute('select ticks from diagnostic').fetchone(),(1,));self.assertIn('thirst',self.c.hud())
 def test_contract(self):
  rpg30.contract(self.c.db,self.c.npc,'food');rpg30.contract(self.c.db,self.c.npc,'food',True)
  with self.assertRaises(ValueError):rpg30.contract(self.c.db,self.c.npc,'food',True)
 def test_pause(self):
  self.c.execute('pause');self.c.execute('tick 1');self.assertEqual(self.c.db.execute('select ticks from diagnostic').fetchone(),(0,))
 def test_achievement(self):
  for _ in range(10):rpg30.record_step(self.c.db,self.c.npc)
  self.assertEqual(self.c.db.execute('select count(*) from achievement').fetchone(),(1,))
if __name__=='__main__':unittest.main(verbosity=2)
