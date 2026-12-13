import unittest
from and04 import *
from android40 import Controller
class Test(unittest.TestCase):
 def test_map(self):
  c=Controller(':memory:'); self.addCleanup(c.close); s=snapshot(c); self.assertEqual(waypoint(c,s['room']),s['room']); self.assertEqual(len(minimap(c)),67)
