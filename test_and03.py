import unittest
from and03 import *
from unittest.mock import Mock
class Test(unittest.TestCase):
 def test_joystick(self):
  c=Mock(); self.assertFalse(move(c,.01,.01)); c.direction.assert_not_called(); self.assertTrue(move(c,3,4)); c.direction.assert_called_once_with(.6,.8)
