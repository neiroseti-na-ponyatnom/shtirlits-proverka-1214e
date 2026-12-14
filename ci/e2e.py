"""E2E на чистой машине: исправленный Штирлиц, пачка 65 постов, режимы API (OpenAI/Anthropic, фейковый
сервер, который режет ответ без предела и отдаёт finish_reason=length) и подписка (CLI, поставленные настоящим npm
как у ученика: на Windows — .cmd-обёртки). Платных вызовов нет."""
import asyncio, copy, json, os, re, shutil, subprocess, sys, tempfile, threading
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

kit = Path(sys.argv[1]).resolve(); report_path = Path(sys.argv[2]); fakes = Path(sys.argv[3]).resolve()
tools = kit / 'Проекты' / 'Штирлиц' / 'tools'
sys.path.insert(0, str(tools))
import ai_provider
from analytics import Invalid, digest, prepare
from claude_labeler import ClaudeLabeler
from demo_data import fixture

KEY = 'sk-e2e-' + 'Z7' * 12
report = {'platform': sys.platform, 'checks': {}}
failed = []

def check(name, ok, **info):
    report['checks'][name] = {'ok': bool(ok), **info}
    print(('OK   ' if ok else 'FAIL ') + name, json.dumps(info, ensure_ascii=False)[:400], flush=True)
    if not ok: failed.append(name)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')

# ---- пачка 65 постов (5 копий учебного набора, тексты различаются) ----
cfg, raw, topics, items = fixture()
by_key = {r['key']: r for r in items}
posts, label_items = [], {}
for n in range(5):
    for p in raw['posts']:
        q = dict(p, message_id=p['message_id'] + 1000 * n, text=p['text'] + ' (выпуск ' + str(n + 1) + ')')
        posts.append(q)
        row = copy.deepcopy(by_key[p['channel_id'] + ':' + str(p['message_id'])])
        row['key'] = q['channel_id'] + ':' + str(q['message_id'])
        row['evidence'] = 'Пересказ своими словами ' + row['key']
        row['idea_presentation'] = ({'title': 'Заголовок', 'angle': 'Замысел', 'format': 'Пост'} if row['idea'] else None)
        label_items[row['key']] = row
raw = dict(raw, posts=posts)
batch = prepare(raw, cfg)
N = len(batch['posts'])
approval = {'format': 1, 'operation': 'label_one_collected_batch', 'job_id': 'a' * 32, 'run_id': 'b' * 32,
            'input_sha256': batch['input_sha256'], 'posts': N, 'processor': 'current_claude_cli',
            'max_budget_usd': '1.00', 'expires_at': (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()}
approval['approval_sha256'] = digest(approval)
template = {'taxonomy': topics, 'items': label_items}
tfile = Path(tempfile.mkdtemp()) / 'labels.json'; tfile.write_text(json.dumps(template, ensure_ascii=False), encoding='utf-8')
check('пачка не меньше 52 постов', N >= 52, posts=N)

def labels_for(text):
    keys = list(dict.fromkeys(k for k in re.findall(r'"key":\s*"([^"]+)"', text) if k in label_items))
    sha = re.search(r'"input_sha256":\s*"([0-9a-f]{64})"', text)
    return {'input_sha256': sha.group(1) if sha else '', 'taxonomy': topics, 'items': [label_items[k] for k in keys]}

# ---- фейковый сервер нейросети ----
DEFAULT_LIMIT = 1000   # «предел продавца по умолчанию», если max_tokens не передан
class Fake(BaseHTTPRequestHandler):
    def log_message(self, *_): pass
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        s = self.server; s.seen.append(body)
        limit_keys = [k for k in ('max_tokens', 'max_completion_tokens') if k in body]
        if s.mode == 'reject_max_tokens' and 'max_tokens' in body or s.mode == 'reject_all_limits' and limit_keys:
            self.send_response(400); self.end_headers(); self.wfile.write(b'{"error":{"message":"Unsupported parameter"}}'); return
        user = body['messages'][-1]['content']
        text = 'Вот разметка, как просили.' if s.mode == 'garbage' else json.dumps(labels_for(user), ensure_ascii=False)
        limit = body.get('max_tokens') or body.get('max_completion_tokens') or DEFAULT_LIMIT
        tokens = len(text) // 3
        cut = tokens > limit
        if cut:
            text = text[:limit * 3]
        if self.path.endswith('/messages'):
            out = {'content': [{'type': 'text', 'text': text}], 'stop_reason': 'max_tokens' if cut else 'end_turn'}
        else:
            out = {'choices': [{'message': {'role': 'assistant', 'content': text}, 'finish_reason': 'length' if cut else 'stop'}]}
        data = json.dumps(out, ensure_ascii=False).encode('utf-8')
        self.send_response(200); self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(data))); self.end_headers(); self.wfile.write(data)

server = ThreadingHTTPServer(('127.0.0.1', 0), Fake); server.seen = []; server.mode = 'ok'
threading.Thread(target=server.serve_forever, daemon=True).start()
url = 'http://127.0.0.1:%d' % server.server_port

tmp = Path(tempfile.mkdtemp()).resolve()
root = tmp / 'private'; root.mkdir(mode=0o700); root.chmod(0o700)
work = tmp / 'work'; work.mkdir(mode=0o700)
fake_dpapi = lambda data, decrypt=False: bytes(b ^ 0x5A for b in data)   # хранение ключа здесь не проверяется

async def run_labeler():
    return await ClaudeLabeler(workdir=work, provider_root=root, timeout=120)(batch, approval)

def all_labeled(result):
    return sorted(r['key'] for r in result['items']) == sorted(p['key'] for p in batch['posts'])

saved = root / ai_provider.RAW_RESPONSE_NAME
with patch('personal.dpapi', fake_dpapi):
    # Как было бы без предела (старый комплект): ответ режется → понятная ошибка, сырой ответ сохранён.
    ai_provider.save_settings(root, {'mode': 'api_key', 'api_format': 'openai', 'base_url': url + '/v1', 'model': 'anthropic/claude-sonnet-5'}, api_key=KEY)
    for mode, title in (('ok', 'API OpenAI-формат: max_tokens передан, 65 постов размечены'),
                        ('reject_max_tokens', 'API OpenAI-формат: модель не знает max_tokens → max_completion_tokens')):
        server.mode = mode; server.seen.clear()
        try:
            result = asyncio.run(run_labeler()); ok = all_labeled(result); info = {'items': len(result['items'])}
        except Exception as exc:
            ok, info = False, {'error': str(exc)[:300]}
        info.update(requests=len(server.seen), limits=sorted({k for b in server.seen for k in b if 'tokens' in k}))
        check(title, ok and all(('max_tokens' in b) or ('max_completion_tokens' in b) for b in server.seen if b is not server.seen[0] or mode == 'ok'), **info)
    server.mode = 'reject_all_limits'; server.seen.clear()
    try:
        asyncio.run(run_labeler()); check('API: без предела ответ обрезан → понятная ошибка', False, error='нет ошибки')
    except Invalid as exc:
        m = str(exc)
        check('API: без предела ответ обрезан → понятная ошибка', 'обрезан по длине' in m and str(saved) in m and saved.is_file(),
              message=m[:300], requests=len(server.seen), last_finish='length')
    server.mode = 'garbage'; server.seen.clear()
    try:
        asyncio.run(run_labeler()); check('API: не JSON → сырой ответ сохранён, путь в ошибке', False)
    except Invalid as exc:
        m = str(exc)
        check('API: не JSON → сырой ответ сохранён, путь в ошибке', 'не вернула разметку' in m and str(saved) in m
              and saved.read_text(encoding='utf-8') == 'Вот разметка, как просили.' and KEY not in saved.read_text(encoding='utf-8'), message=m[:300])
    ai_provider.save_settings(root, {'mode': 'api_key', 'api_format': 'anthropic', 'base_url': url, 'model': 'claude-x'})
    server.mode = 'ok'; server.seen.clear()
    try:
        result = asyncio.run(run_labeler()); check('API Anthropic-формат: 65 постов размечены', all_labeled(result), requests=len(server.seen))
    except Exception as exc:
        check('API Anthropic-формат: 65 постов размечены', False, error=str(exc)[:300])

    # ---- подписка: программы, поставленные npm ----
    os.environ['SHT_E2E_LABELS'] = str(tfile)
    for tool in ('claude', 'codex', 'kimi', 'minimax'):
        found = ai_provider.find_cli(tool)
        info = {'found': found}
        if tool == 'claude' and found and sys.platform == 'win32':
            info['launch'] = ai_provider.windows_launch(found)
        ai_provider.save_settings(root, {'mode': 'subscription_cli', 'cli_tool': tool})
        try:
            result = asyncio.run(run_labeler()); ok = bool(found) and all_labeled(result); info['items'] = len(result['items'])
        except Exception as exc:
            ok = False; info['error'] = str(exc)[:300]
        if sys.platform == 'win32' and found:
            info['npm_cmd'] = found.lower().endswith('.cmd')
        check('Подписка ' + ai_provider.CLI_TITLES[tool] + ' (npm' + (', .cmd' if sys.platform == 'win32' else '') + '): 65 постов', ok, **info)
server.shutdown()
report['finished'] = True
report_path.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
print('ИТОГ:', 'ВСЁ ЗЕЛЁНОЕ' if not failed else 'ОШИБКИ: ' + ', '.join(failed))
sys.exit(1 if failed else 0)
