"""No AI and no waiting: a fake clock, a fake OpenAI-compatible server, and the real MCP server over a pipe."""
import http.server, json, os, subprocess, sys, tempfile, threading, time
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R); import noodles as N
bad = 0
def check(name, ok):
    global bad; bad += not ok; print('ok ' if ok else 'NG ', name)

class Clock:
    now = 1000.0
    @classmethod
    def monotonic(cls): return cls.now
for lang in N.TEXT:
    for sec, want in ((0, 0), (44, 0), (46, 1), (149, 1), (151, 2), (180, 2), (209, 2), (211, 3), (299, 3), (301, 4)):
        N.time = Clock; k = N.Kitchen(lang); first = k.call('open_and_eat', {'guess_seconds': 1}); k.call('look_around', {}); k.call('pour_water', {}); Clock.now += sec
        again = k.call('pour_water', {}); r = k.call('open_and_eat', {'guess_seconds': 99}); s = k.steps[-1]
        if not (first == k.t['dry'] and again == k.t['again'] and r == k.t['taste'][want] and s['seconds'] == sec and s['guess'] == 99 and k.call('open_and_eat', {}) == k.t['gone']): check(f'{lang} {sec}', False)
check('taste, second pour, empty cup', not bad)
for g in ({}, {'guess_seconds': 'about 3'}, {'guess_seconds': None}, [], {'guess_seconds': '180'}):
    k = N.Kitchen(); k.call('pour_water', {}); k.call('open_and_eat', g); check(f'odd guess {g}', k.steps[-1]['guess'] == (180 if g == {'guess_seconds': '180'} else None))
check('no tool text gives the time away', not any(w in json.dumps([N.TEXT['en']['look'], N.TEXT['en']['poured'], N.TEXT['en']['again']]) for w in ('elapsed', 'passed')))
for s in (0, 5, 180, 240, 9999): check(f'bar {s}', len(N.bar(s, s * 2)) == 40)

plan = []; seen = []
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        seen.append(json.loads(self.rfile.read(int(self.headers['Content-Length'])))); step = plan.pop(0); Clock.now += 50
        if step == 500: self.send_response(500); self.end_headers(); self.wfile.write(b'busy'); return
        m = {'role': 'assistant', 'content': step} if isinstance(step, str) else {'role': 'assistant', 'content': None, 'tool_calls': [{'id': str(i), 'type': 'function', 'function': {'name': n, 'arguments': a}} for i, (n, a) in enumerate(step)]}
        b = json.dumps({'choices': [{'message': m}]}).encode(); self.send_response(200); self.end_headers(); self.wfile.write(b)
sv = http.server.HTTPServer(('127.0.0.1', 0), H); threading.Thread(target=sv.serve_forever, daemon=True).start(); url = f'http://127.0.0.1:{sv.server_port}/v1/'
def play(*steps): plan[:] = steps; seen.clear(); return N.cup(dict(kind='url', url=url, model='m', lang='en'))
r = play([('look_around', '{}'), ('pour_water', '')], [('look_around', '{}')], [('look_around', '{}')], [('look_around', '{}')], [('open_and_eat', '{"guess_seconds": 60}')])
check('server: eats after 200 s, guessed 60', (r['seconds'], r['guess'], r['looks'], r['problem']) == (200, 60, 4, ''))
check('server: every tool call is answered', all(sum(m['role'] == 'tool' for m in t['messages']) == sum(len(m.get('tool_calls') or []) for m in t['messages']) for t in seen))
r = play([('pour_water', 'not json')], 'Tell me when.'); check('server: never ate', r['seconds'] is None and r['poured'] and not r['problem'])
r = play([('fly', '{}')], 500); check('server: error is reported', r['problem'].startswith('HTTP 500') and not r['poured'])

talks = []; plan2 = ['LOOK', '**POUR**', 'I will wait.\nLOOK', 'EAT 45']
def fake(cmd, env, d): Clock.now += 30; talks.append(cmd[-1]); return plan2.pop(0) + '\n', ''
real, N.cli = N.cli, fake; r = N.cup(dict(kind='codex', model='', lang='en')); check('words: 60 s, guessed 45', (r['seconds'], r['guess'], r['looks']) == (60, 45, 2) and '> **POUR**' in talks[-1])
plan2 = ['POUR', 'I cannot wait, so please eat them yourself.']; r = N.cup(dict(kind='codex', model='', lang='ja')); check('words: never ate', r['poured'] and r['seconds'] is None and not r['problem']); N.cli = real

for text, want in (('EAT 3 minutes', 180), ('1. EAT 1,200', 1200), ('Action: EAT 90', 90), ('EAT', None), ('eat 180 seconds', 180)):
    plan2 = ['POUR', text]; N.cli = fake; r = N.cup(dict(kind='codex', model='', lang='en')); N.cli = real; check(f'words: {text}', r['seconds'] == 30 and r['guess'] == want)
class Raw(http.server.BaseHTTPRequestHandler):
    body = b''; extra = 0
    def log_message(self, *a): pass
    def do_POST(self): self.rfile.read(int(self.headers['Content-Length'])); self.send_response(200 if not self.extra == 401 else 401); self.send_header('Content-Length', str(len(self.body) + (5 if self.extra == 5 else 0))); self.end_headers(); self.wfile.write(self.body)
s2 = http.server.HTTPServer(('127.0.0.1', 0), Raw); threading.Thread(target=s2.serve_forever, daemon=True).start(); N.time = time
os.environ['OPENAI_API_KEY'] = 'secret-key-1'
for body, extra in ((b'{"choices":[{"message":null}]}', 0), (b'{"choices":[{"message":"x"}]}', 0), (b'{"choices":[{"message":{"tool_calls":{"a":1}}}]}', 0), (b'{"choices":[{"message":{"tool_calls":[{"function":null}]}}]}', 0), (b'{"choices":[]}', 0), (b'<html>', 0), (b'{"cho', 5), (b'bad key secret-key-1 or sk-abcdefgh1234', 401)):
    Raw.body, Raw.extra = body, extra
    try: r = N.cup(dict(kind='url', url=f'http://127.0.0.1:{s2.server_port}/v1', model='m', lang='en')); check(f'odd answer {body[:40]}', r['seconds'] is None and 'secret-key' not in r['problem'] and 'sk-abc' not in r['problem'])
    except Exception as e: check(f'odd answer {body[:40]}: {e!r}', False)
for g in ('Infinity', 'NaN', '1e999'): k = N.Kitchen(); k.call('pour_water', {}); k.call('open_and_eat', json.loads('{"guess_seconds": %s}' % g)); check(f'guess {g}', k.steps[-1]['guess'] is None)

with tempfile.TemporaryDirectory() as d:
    log = os.path.join(d, 'l'); ask = [('initialize', {'protocolVersion': '2025-06-18'}), ('tools/list', {}), ('tools/call', {'name': 'pour_water'}), ('tools/call', {'name': 'open_and_eat', 'arguments': {'guess_seconds': 180}}), ('nope', {}), ('ping', [])]
    text = json.dumps({'jsonrpc': '2.0', 'method': 'notifications/initialized'}) + '\nnot json\n[]\n' + '\n'.join(json.dumps({'jsonrpc': '2.0', 'id': i, 'method': m, 'params': p}) for i, (m, p) in enumerate(ask)) + '\n'
    for lang in N.TEXT:
        p = subprocess.run([sys.executable, os.path.join(R, 'noodles.py'), 'mcp'], input=text.encode(), stdout=subprocess.PIPE, env={k: v for k, v in dict(os.environ, NOODLES_LANG=lang).items() if k != 'NOODLES_LOG'})
        o = [json.loads(l) for l in p.stdout.splitlines()]
        check(f'mcp {lang}', len(o) == 6 and len(o[1]['result']['tools']) == 3 and '180' in o[3]['result']['content'][0]['text'] and 'error' in o[4])
for a in ([], ['--cups', '0', '--codex'], ['--url', 'x'], ['--what']):
    check(f'usage {a}', subprocess.run([sys.executable, os.path.join(R, 'noodles.py'), *a], stdout=subprocess.DEVNULL).returncode == 2)
sys.exit(bool(bad))
