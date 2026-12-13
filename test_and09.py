import unittest
from and09 import *
from unittest.mock import Mock
class Test(unittest.TestCase):
 def test_cache(self):
  clock=Mock(return_value=0); load=Mock(return_value=1); c=Cache(clock=clock); c.get('map',load); c.get('map',load); self.assertEqual(load.call_count,1); clock.return_value=1;c.get('map',load);c.invalidate();c.get('map',load);self.assertEqual(load.call_count,3)
