#!/usr/bin/env node
// Учебная подмена программы kimi для проверки Штирлица: модель не вызывается.
const fs = require('fs');
const argv = process.argv.slice(2);
const tool = 'kimi';
if (tool === 'claude') {
  const i = argv.indexOf('--system-prompt');
  if (i < 0 || !argv[i + 1].includes('\n') || argv.indexOf('--json-schema') < 0) { console.error('аргументы искажены: ' + JSON.stringify(argv).slice(0, 300)); process.exit(3); }
} else if ((tool === 'codex' || tool === 'mcode') && argv[0] !== 'exec') { console.error('нет exec'); process.exit(3); }
else if (tool === 'kimi' && (argv[0] !== '-p' || argv.indexOf('--print') >= 0 || !fs.existsSync('task.md'))) { console.error('kimi: нужен -p и task.md: ' + JSON.stringify(argv).slice(0, 300)); process.exit(3); }
let input = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', c => input += c);
process.stdin.on('end', () => {
  if (tool === 'kimi') { if (input) { console.error('kimi: stdin не пустой'); process.exit(3); } input = fs.readFileSync('task.md', 'utf8'); }
  const t = JSON.parse(fs.readFileSync(process.env.SHT_E2E_LABELS, 'utf8'));
  const keys = [...new Set([...input.matchAll(/"key":\s*"([^"]+)"/g)].map(m => m[1]).filter(k => t.items[k]))];
  const sha = (input.match(/"input_sha256":\s*"([0-9a-f]{64})"/) || [, ''])[1];
  const labels = { input_sha256: sha, taxonomy: t.taxonomy, items: keys.map(k => t.items[k]) };
  let out = JSON.stringify(labels);
  if (tool === 'claude') out = JSON.stringify({ type: 'result', subtype: 'success', is_error: false, structured_output: labels });
  if (tool === 'kimi') out = 'Готово\n```json\n' + out + '\n```';
  if (tool === 'mcode') out = 'Ниже разметка. ' + out + ' Конец.';
  process.stdout.write(out);
});
