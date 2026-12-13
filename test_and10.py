import unittest
from and10 import *
class Test(unittest.TestCase):
 def test_preflight(self):self.assertTrue(preflight()['files']);self.assertFalse(preflight(Path('/nonexistent'))['files'])
