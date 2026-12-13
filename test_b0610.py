import unittest, tempfile
from pathlib import Path
from unittest.mock import patch
import b0610
class BuildTests(unittest.TestCase):
 def test_missing(self):
  with self.assertRaises(FileNotFoundError): b0610.verify(Path('/nonexistent.apk'))
 def test_digest(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'a.apk'; p.write_bytes(b'abc'); self.assertEqual(b0610.digest(p),'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad')
 def test_identity(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'a.apk'; p.touch()
   with patch('b0610.sdktool',return_value='tool'),patch('b0610.run',side_effect=['signature',"package: name='wrong'"]):
    with self.assertRaises(RuntimeError): b0610.verify(p)
 def test_verified(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'a.apk'; p.touch()
   with patch('b0610.sdktool',return_value='tool'),patch('b0610.run',side_effect=['signature',"package: name='com.livingworld.nexus' versionName='0.50.0'"]): self.assertEqual(b0610.verify(p)['B07'],'PASS')
if __name__=='__main__': unittest.main()
