"""Новый кабинет (меню, идеи, первый запуск из 4 шагов), путь до разрешений и поиск Kimi на установленном комплекте (заглушки вместо Telegram и нейросети).
Запускается Python-окружением самого комплекта. Платных вызовов и сети нет."""
import json, os, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

kit = Path(sys.argv[1]).resolve(); out = Path(sys.argv[2])
proj = kit / 'Проекты' / 'Штирлиц'
sys.path[:0] = [str(proj / 'tools'), str(proj / 'tests')]
report = {'platform': sys.platform, 'checks': {}}
failed = []

def check(name, ok, **info):
    report['checks'][name] = {'ok': bool(ok), **info}
    print(('OK   ' if ok else 'FAIL ') + name, json.dumps(info, ensure_ascii=False)[:500], flush=True)
    if not ok: failed.append(name)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')

import test_onboarding_ai as t
for cls in (t.TrialAfterWizardTests, t.AutoRefreshTests, t.CollectLimitTests, t.KimiCliTests, t.AgentNotesTests):
    for name in unittest.defaultTestLoader.getTestCaseNames(cls):
        result = unittest.TestResult(); cls(name).run(result)
        problems = [str(x[1])[-400:] for x in result.failures + result.errors]
        check(cls.__name__ + '.' + name, result.wasSuccessful() and not result.skipped, problems=problems, skipped=len(result.skipped))

import test_novyi_kabinet as nk_t
for cls in (nk_t.KabinetRoutesTests, nk_t.FirstStepTests):
    for name in unittest.defaultTestLoader.getTestCaseNames(cls):
        result = unittest.TestResult(); cls(name).run(result)
        problems = [str(x[1])[-400:] for x in result.failures + result.errors]
        check(cls.__name__ + '.' + name, result.wasSuccessful() and not result.skipped, problems=problems, skipped=len(result.skipped))

import ai_provider, ai_settings_view
if sys.platform == 'win32':
    # Настольное приложение Kimi там же, где у ученицы: %LOCALAPPDATA%\Programs\kimi\Kimi.exe + файлы Electron.
    app = Path(os.environ['LOCALAPPDATA']) / 'Programs' / 'kimi'
    (app / 'resources').mkdir(parents=True, exist_ok=True)
    for f in ('Kimi.exe', 'chrome_100_percent.pak', 'icudtl.dat', 'v8_context_snapshot.bin', 'resources/app.asar'):
        (app / f).write_bytes(b'MZ' if f.endswith('.exe') else b'')
    path_only_system = os.environ.get('SystemRoot', 'C:\\Windows') + '\\System32'
else:
    app = Path.home() / 'Applications' / 'Kimi.app' / 'Contents' / 'MacOS'
    app.mkdir(parents=True, exist_ok=True); (app / 'Kimi').write_bytes(b'#!/bin/sh\n'); (app / 'Kimi').chmod(0o755)
    path_only_system = '/usr/bin:/bin'
exe = app / ('Kimi.exe' if sys.platform == 'win32' else 'Kimi')
with patch.dict(os.environ, {'PATH': path_only_system}):
    found = ai_provider.find_cli('kimi')
    by_path = ai_provider.find_cli('kimi', str(exe))
    card = ai_settings_view.ai_card('/s', Path(tempfile.mkdtemp()))
check('Настольное приложение Kimi не принимается за Kimi Code CLI', found is None and by_path is None and ai_provider.desktop_app(exe),
      found=found, by_path=by_path)
check('Кабинет: «Kimi Code для командной строки не найдена» и официальная установка',
      'Kimi Code для командной строки не найдена' in card and 'code.kimi.com/kimi-code/install.ps1' in card and 'code.kimi.com/kimi-code/install.sh' in card)
report['finished'] = True
out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
print('ИТОГ:', 'ВСЁ ЗЕЛЁНОЕ' if not failed else 'ОШИБКИ: ' + ', '.join(failed))
sys.exit(1 if failed else 0)
