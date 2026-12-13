import unittest
from and05 import *
from android40 import Controller
class Test(unittest.TestCase):
 def test_room(self):
  c=Controller(':memory:'); self.addCleanup(c.close); self.assertIsInstance(furniture(c),list)
  with self.assertRaises(ValueError):interact(c,'missing')
