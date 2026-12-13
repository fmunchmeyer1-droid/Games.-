import unittest
from and08 import *
from android40 import Controller
class Test(unittest.TestCase):
 def test_modules(self):
  c=Controller(':memory:'); self.addCleanup(c.close); self.assertGreaterEqual(len(modules(c)),10); message(c,'N002','Hallo'); self.assertEqual(c.db.execute('select body from message').fetchone()[0],'Hallo')
