"""Fail-closed Android debug build and device smoke-test pipeline."""
import argparse, hashlib, json, os, re, shutil, subprocess, time
from pathlib import Path
PACKAGE = 'com.livingworld.nexus'

def run(*args):
    return subprocess.run(args, check=True, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout

def sdktool(name):
    found = shutil.which(name)
    if found: return found
    roots = [os.environ.get('ANDROID_SDK_ROOT'), os.environ.get('ANDROID_HOME'), str(Path.home()/'.buildozer/android/platform/android-sdk')]
    for root in filter(None, roots):
        candidates = sorted(Path(root).glob('build-tools/*/'+name), reverse=True)
        if candidates: return str(candidates[0])
    raise RuntimeError(f'Missing SDK tool: {name}')

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def verify(apk):
    if not apk.is_file(): raise FileNotFoundError(apk)
    signature = run(sdktool('apksigner'), 'verify', '--verbose', '--print-certs', str(apk))
    metadata = run(sdktool('aapt'), 'dump', 'badging', str(apk))
    if f"package: name='{PACKAGE}'" not in metadata or "versionName='0.50.0'" not in metadata:
        raise RuntimeError('Unexpected APK identity')
    return {'B06':'APK present (build provenance not independently verified)', 'B07':'PASS', 'sha256':digest(apk), 'signature':signature, 'metadata':metadata}

def device(apk, serial):
    def adb(*args): return run('adb','-s',serial,*args)
    if adb('get-state').strip() != 'device': raise RuntimeError('Device unavailable')
    if 'Success' not in adb('install','-r',str(apk)): raise RuntimeError('Install failed')
    adb('shell','am','force-stop',PACKAGE)
    component = adb('shell','cmd','package','resolve-activity','--brief',PACKAGE).strip().splitlines()[-1]
    if not component.startswith(PACKAGE+'/'): raise RuntimeError('Launcher not resolved')
    launch = adb('shell','am','start','-W','-n',component)
    if 'Status: ok' not in launch: raise RuntimeError(launch)
    time.sleep(15)
    pid = adb('shell','pidof',PACKAGE).strip().split()[0]
    logs = adb('logcat','-d','--pid='+pid,'-t','500')
    Path('device-smoke.log').write_text(logs)
    if re.search(r'FATAL EXCEPTION|Traceback \(most recent call last\)',logs): raise RuntimeError('Runtime error in log')
    return {'B08':'PASS','B09':'Smoke test PASS; manual gameplay tests pending','B10':'BLOCKED: manual gameplay and persistence acceptance required','device':serial}

def main():
    p=argparse.ArgumentParser(); p.add_argument('mode',choices=['build','verify','device']); p.add_argument('--apk',type=Path); p.add_argument('--serial'); a=p.parse_args()
    if a.mode=='build': subprocess.run(['buildozer','-v','android','debug'],check=True)
    apk=a.apk
    if apk is None:
        candidates=list(Path('bin').glob('*.apk'))
        if len(candidates)!=1: p.error('Specify --apk; expected exactly one APK')
        apk=candidates[0]
    report=verify(apk)
    report.update(B08='PENDING',B09='PENDING',B10='BLOCKED')
    if a.mode=='device':
        if not a.serial: p.error('--serial required for explicit device selection')
        report.update(device(apk,a.serial))
    Path('build-report.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))
if __name__=='__main__': main()
