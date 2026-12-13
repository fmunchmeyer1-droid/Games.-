import tempfile,unittest
from merge_ui import Controller,PAGES,page_data,paginate
import rpg30,rpg20
class Merge(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.path=self.t.name+'/world.db';rpg20.connect(self.path).close();self.c=Controller(self.path)
 def tearDown(self):self.c.close();self.t.cleanup()
 def test_pages(self):
  for p in (*PAGES,'Slots'):self.assertTrue(page_data(self.c,p),p)
 def test_pagination(self):
  data=page_data(self.c,'Inventar','Katalog:');self.assertEqual(len(data),250);self.assertEqual(paginate(data,999)[1:],(240,250));self.assertEqual(len(paginate(data,999)[0]),10)
 def test_contract(self):
  self.c.execute('contract accept food');self.c.execute('contract complete food');self.assertEqual(self.c.db.execute('select done from contract').fetchone(),(1,))
 def test_persistence(self):
  self.c.execute('pause');self.c.close();self.c=Controller(self.path);self.assertEqual(self.c.db.execute('select paused from world_control').fetchone(),(1,));self.assertEqual(rpg30.verify(self.c.db)['module'],30)
if __name__=='__main__':unittest.main()
