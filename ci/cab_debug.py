"""Если кабинет не открылся: запускаем его той же командой, что install.py, и показываем вывод."""
import os, subprocess, sys, time
from pathlib import Path
root = Path(sys.argv[1]).resolve(); project = root / 'Проекты' / 'Штирлиц'
sys.path.insert(0, str(root)); sys.path.insert(0, str(project / 'tools'))
import install
from macos_platform import personal_home, ensure_private_root
data_root = ensure_private_root(personal_home())
python = root / '.venv' / 'bin' / 'python'
bootstrap = 'import sys;sys.path.insert(0,sys.argv[1]);from cabinet import serve;serve(sys.argv[2],open_browser=False)'
log = open('/tmp/cab.log', 'w')
t = time.time()
p = subprocess.Popen([str(python), '-I', '-u', '-X', 'utf8', '-X', 'importtime', '-c', bootstrap, str(project / 'tools'), str(data_root)], cwd=root, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
while time.time() - t < 120:
    url = install.cabinet_address(data_root)
    if install.cabinet_responds(url):
        print('кабинет ответил через', round(time.time() - t, 1), 'с'); break
    if p.poll() is not None:
        print('процесс завершился, код', p.returncode); break
    time.sleep(.5)
else:
    print('за 120 с не ответил')
p.terminate()
time.sleep(1)
text = open('/tmp/cab.log').read()
lines = [l for l in text.splitlines() if 'import time' not in l]
print('\n'.join(lines[-60:]))
imp = sorted((l for l in text.splitlines() if l.startswith('import time:') and '|' in l and l.split('|')[1].strip().isdigit()), key=lambda l: -int(l.split('|')[1]))[:15]
print('\n'.join(imp))
