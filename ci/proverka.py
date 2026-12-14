"""Проверка ученического комплекта Штирлица как у ученика: install --check, --diagnose,
установка окружения (с тестами комплекта), запуск кабинета, повторный запуск, остановка.
Реальные ключи, Telegram и модель не используются."""
import json, os, subprocess, sys, time, urllib.request, pathlib, signal

root = pathlib.Path(sys.argv[1]).resolve()
out = pathlib.Path(sys.argv[2])
report = {'platform': sys.platform, 'python': sys.version.split()[0], 'steps': {}}


def step(name, ok, **info):
    report['steps'][name] = {'ok': bool(ok), **info}
    print(('OK   ' if ok else 'FAIL ') + name, json.dumps(info, ensure_ascii=False)[:600], flush=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    if not ok:
        sys.exit(1)


def run(args, **kw):
    return subprocess.run(args, cwd=root, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=900, **kw)

py = [sys.executable, '-I', '-X', 'utf8']
r = run(py + [str(root / 'install.py'), '--check'])
step('install --check', r.returncode == 0 and '"verified_files"' in r.stdout, out=r.stdout.strip()[:200], err=r.stderr[-300:])
r = run(py + [str(root / 'install.py'), '--diagnose'])
diag = json.loads(r.stdout) if r.returncode == 0 else {}
step('install --diagnose', r.returncode == 0 and diag.get('model_called') is False, out=r.stdout.strip()[:300], err=r.stderr[-300:])

sys.path.insert(0, str(root))
sys.path.insert(0, str(root / 'Проекты' / 'Штирлиц' / 'tools'))
import install  # noqa: E402

t = time.time()
try:
    py_env = install.install_environment(root, confirmed=True, progress=lambda m: print('  ·', m, flush=True))
    step('install_environment (pip + тесты комплекта)', True, seconds=round(time.time() - t), python=str(py_env))
except Exception as e:
    logs = sorted(root.glob('shtirlits-install-check-*.log'))
    tail = logs[-1].read_text(encoding='utf-8', errors='replace')[-6000:] if logs else ''
    print(tail)
    step('install_environment (pip + тесты комплекта)', False, error=str(e)[:300], log_tail=tail[-1500:])
logs = sorted(root.glob('shtirlits-install-check-*.log'))
if logs:
    text = logs[-1].read_text(encoding='utf-8', errors='replace')
    print('--- хвост журнала тестов комплекта ---'); print(text[-1500:])
    report['test_log_tail'] = text[-600:]

step('environment_status == ready', install.environment_status(root) == 'ready')

res = install.start_student_cabinet(root, open_browser=False)
url = res['url']
step('кабинет запущен', res['state'] == 'started', url_path='/…/settings')
pid = res.get('pid')
try:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    page = opener.open(url, timeout=10).read().decode('utf-8')
    home = opener.open(url.rsplit('/', 1)[0] + '/', timeout=10)
    home_html = home.read().decode('utf-8')
    step('страница настроек открывается', 'Штирлиц' in page or 'Telegram' in page, bytes=len(page))
    step('главная открывается, H1 «Штирлиц»', 'Штирлиц' in home_html, bytes=len(home_html))
    step('новый кабинет: меню «Сегодня / Идеи для постов / Конкуренты» и приветствие первого запуска',
         all(x in home_html for x in ('>Сегодня<', 'Идеи для постов', 'Конкуренты', 'Начать настройку')) and '<script' not in home_html)
    again = install.start_student_cabinet(root, open_browser=False)
    step('повторный запуск использует тот же кабинет', again['state'] == 'already_running')
    # Ярлык «Штирлиц» на рабочем столе: делает сам штатный запуск, повтор не плодит дублей.
    if sys.platform == 'win32':
        ps = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8;$d=[Environment]::GetFolderPath('Desktop');"
              "$n=@(Get-ChildItem -LiteralPath $d -Filter '*.lnk' | Where-Object { $_.BaseName -eq $env:N }).Count;"
              "$s=(New-Object -ComObject Shell.Application).Namespace($d).ParseName($env:N+'.lnk').GetLink;"
              "Write-Output $n;Write-Output $s.Path;Write-Output $d")
        r = subprocess.run(['powershell.exe', '-NoProfile', '-Command', ps], env=dict(os.environ, N='Штирлиц'), capture_output=True, timeout=60)
        lines = r.stdout.decode('utf-8', 'replace').strip().splitlines() + ['', '', '']
        target = lines[1].strip()
        step('ярлык Штирлиц.lnk на рабочем столе ведёт на START.cmd', lines[0].strip() == '1' and target.lower() == str(root / 'START.cmd').lower() and pathlib.Path(target).is_file(),
             count=lines[0].strip(), target=target, desktop=lines[2].strip(), err=r.stderr.decode('utf-8', 'replace')[-300:])
    else:
        desk = pathlib.Path.home() / 'Desktop'; lnk = desk / 'Штирлиц.command'
        text = lnk.read_text(encoding='utf-8') if lnk.is_file() else ''
        start = root / 'START.command'
        q = subprocess.run(['xattr', '-p', 'com.apple.quarantine', str(lnk)], capture_output=True)
        syn = subprocess.run(['sh', '-n', str(lnk)], capture_output=True)
        same = [p.name for p in desk.iterdir() if 'Штирлиц' in p.name] if desk.is_dir() else []
        step('ярлык Штирлиц.command на рабочем столе ведёт на START.command', lnk.is_file() and os.access(lnk, os.X_OK) and str(start) in text and start.is_file()
             and q.returncode != 0 and syn.returncode == 0 and len(same) == 1, files=same, text=text[-200:], quarantine=q.returncode == 0)
finally:
    if pid:
        try:
            if sys.platform == 'win32':
                subprocess.run(['taskkill', '/F', '/T', '/PID', str(pid)], capture_output=True)
            else:
                os.kill(pid, signal.SIGTERM)
        except Exception as e:
            print('stop err', e)

home_dir = pathlib.Path(os.environ['LOCALAPPDATA']) / 'Shtirlits' if sys.platform == 'win32' else pathlib.Path.home() / 'Library' / 'Application Support' / 'Shtirlits'
names = sorted(p.name for p in home_dir.rglob('*') if p.is_file()) if home_dir.exists() else []
bad = [n for n in names if any(k in n.lower() for k in ('session', 'credential', 'secret', 'token'))]
step('личные данные: сессий и ключей не создано', not bad, files=names[:20])
report['finished'] = True
out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
print('ВСЁ ЗЕЛЁНОЕ')
