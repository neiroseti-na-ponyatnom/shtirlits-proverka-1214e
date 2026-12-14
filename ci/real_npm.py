"""Настоящие npm-пакеты Claude Code и Codex на чистой Windows: Штирлиц их находит и запускает (только --version, модель не вызывается)."""
import json, subprocess, sys
from pathlib import Path
kit = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(kit / 'Проекты' / 'Штирлиц' / 'tools'))
import ai_provider
bad = []
for tool in ('claude', 'codex'):
    found = ai_provider.find_cli(tool)
    argv = (ai_provider.windows_launch(found) if tool == 'claude' else [found]) if found else None
    r = subprocess.run(argv + ['--version'], capture_output=True, text=True, timeout=120) if argv else None
    ok = bool(r and r.returncode == 0 and r.stdout.strip())
    print(('OK   ' if ok else 'FAIL ') + tool, json.dumps({'found': found, 'launch': argv, 'version': r and r.stdout.strip()[:80], 'err': r and r.stderr[-200:]}, ensure_ascii=False))
    if not ok: bad.append(tool)
sys.exit(1 if bad else 0)
