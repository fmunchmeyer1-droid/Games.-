import unittest
from and06 import *
from android40 import Controller
class Test(unittest.TestCase):
 def test_inventory(self):
  c=Controller(':memory:'); self.addCleanup(c.close); self.assertTrue(items(c)); self.assertFalse(items(c,'zzzzzz'))
  with self.assertRaises(ValueError):equip_drop(c,'food','wrong')
