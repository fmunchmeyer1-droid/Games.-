import unittest
from and01 import *
class Test(unittest.TestCase):
 def test_layout(self): self.assertEqual((columns(320),columns(800)),(3,6)); self.assertIn('RPG40',pages()); self.assertEqual(len(pages()),len(set(pages())))
