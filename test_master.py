import tempfile, unittest, sqlite3, subprocess, sys
from pathlib import Path
import nexus, rpg40, rpg30
class MasterTests(unittest.TestCase):
 def test_registry(self):
  with tempfile.TemporaryDirectory() as t:
   d=rpg40.connect(t+'/w.db')
   try:
    self.assertEqual(len(nexus.audit(d)['modules']),40)
    d.execute("DELETE FROM module WHERE rowid=(SELECT min(rowid) FROM module)")
    with self.assertRaises(ValueError): nexus.audit(d)
   finally: d.close()
 def test_migration_backup(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t)/'w.db'; b=Path(t)/'backup.db'; rpg30.connect(p).close()
   def run(*args): return subprocess.run([sys.executable,'nexus.py','--db',str(p),*map(str,args)],capture_output=True,check=True)
   run('act','deposit','--arg','10'); run('backup',b)
   with sqlite3.connect(b) as d:
    self.assertEqual(nexus.audit(d)['schema'],13)
    self.assertEqual(d.execute('SELECT balance FROM deposit').fetchone()[0],10)
   with self.assertRaises(subprocess.CalledProcessError): run('backup',b)
if __name__=='__main__': unittest.main()
