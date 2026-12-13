import unittest,tempfile,sqlite3
import rpg30,rpg40 as r
class Test40(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory(); self.p=self.t.name+'/w.db'; rpg30.connect(self.p).close(); self.d=r.connect(self.p); self.n='N001'
 def tearDown(self): self.d.close(); self.t.cleanup()
 def act(self,a,x=None): r.act(self.d,self.n,a,x)
 def val(self,q): return self.d.execute(q).fetchone()[0]
 def test31(self):
  self.act('plant'); self.assertRaises(ValueError,self.act,'harvest'); r.advance(self.d,24); self.act('harvest'); self.assertEqual(self.val('select count(*) from farm'),0)
 def test32(self):
  self.act('mine'); self.assertRaises(ValueError,self.act,'mine')
 def test33(self):
  self.act('mine'); self.act('produce'); self.assertRaises(ValueError,self.act,'collect'); r.advance(self.d,1); self.act('collect'); self.assertEqual(self.val('select count(*) from factory40'),0)
 def test34(self):
  self.act('deposit',100); self.act('withdraw',40); self.assertRaises(ValueError,self.act,'withdraw',61); self.assertEqual(self.val('select balance from deposit'),60)
 def test35(self):
  self.act('insure'); self.assertRaises(ValueError,self.act,'insure')
 def test36(self):
  self.act('permit'); money=self.val("select money from profile where npc='N001'"); self.assertRaises(sqlite3.IntegrityError,self.act,'permit'); self.assertEqual(money,self.val("select money from profile where npc='N001'"))
 def test37(self):
  self.act('vote','yes'); self.assertRaises(sqlite3.IntegrityError,self.act,'vote','no')
 def test38(self):
  self.act('message',['N002','hello']); self.assertEqual(self.val('select count(*) from message'),1)
 def test39(self):
  b=self.val('select id from building limit 1'); self.assertRaises(ValueError,self.act,'fund',b); self.act('permit'); self.act('fund',b); self.assertEqual(self.val('select funding from development'),25)
 def test40(self):
  self.act('deposit',10); self.d.close(); self.d=r.connect(self.p); self.assertEqual(r.verify(self.d)['module'],40); self.assertEqual(self.val('select balance from deposit'),10)
if __name__=='__main__': unittest.main()
