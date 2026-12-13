import unittest
from and02 import *
class Test(unittest.TestCase):
 def test_graphics(self): self.assertGreater(light(720),light(0)); self.assertEqual(light(0),light(1440)); self.assertNotEqual(color('shop'),color('laboratory')); self.assertLessEqual(abs(sprite(2)),.08)
