import unittest,tempfile
from main import Controller
from visual import snapshot,inventory,hud,step_toward
class VisualTests(unittest.TestCase):
 def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.c=Controller(self.tmp.name+'/test.db')
 def tearDown(self):self.c.close();self.tmp.cleanup()
 def test_map(self):
  s=snapshot(self.c);self.assertEqual(len(s['buildings']),67);self.assertEqual(len(s['occupants']),100)
 def test_step(self):
  s=snapshot(self.c);target=s['allowed'][0];self.assertEqual(step_toward(self.c,target),1);self.assertEqual(snapshot(self.c)['room'],target)
 def test_invalid(self):
  s=snapshot(self.c)
  with self.assertRaises(ValueError):step_toward(self.c,'invalid')
  self.assertEqual(snapshot(self.c)['room'],s['room'])
 def test_inventory(self):
  before=dict((i,q) for i,_,q,_,_ in inventory(self.c));self.c.execute('consume food');after=dict((i,q) for i,_,q,_,_ in inventory(self.c));self.assertEqual(after.get('food',0),before['food']-1)
 def test_hud(self):
  h=hud(self.c);self.assertTrue(0<=h['hp']<=100);self.assertTrue(h['name'])
if __name__=='__main__':unittest.main(verbosity=2)
