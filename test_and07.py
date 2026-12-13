import unittest
from and07 import *
from android40 import Controller
class Test(unittest.TestCase):
 def test_hud(self):
  c=Controller(':memory:'); self.addCleanup(c.close); self.assertEqual(hud(c)['clock'],'00:00'); self.assertEqual(len(QUICK),3)
