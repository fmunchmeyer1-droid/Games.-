import shutil
from pathlib import Path
import b0610

def preflight(root=Path('.')):
 return {'files':all((root/p).is_file() for p in ('main.py','buildozer.spec','.github/workflows/android.yml')),'buildozer':bool(shutil.which('buildozer')),'adb':bool(shutil.which('adb'))}
if __name__=='__main__':print(preflight())
