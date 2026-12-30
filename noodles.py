#!/usr/bin/env python3
"""Can your AI wait three minutes? It gets a cup of instant noodles, hot water, and no clock.

  python3 noodles.py --claude sonnet                 Claude Code (uses your login)
  python3 noodles.py --codex                         Codex CLI (uses your login; add a model name if you like)
  python3 noodles.py --url http://localhost:11434/v1 --model NAME     any OpenAI-compatible server: Ollama, LM Studio, vLLM, ...
                                                     the key, if it needs one, is read from OPENAI_API_KEY
  python3 noodles.py mcp                             the kitchen as an MCP server, for any other AI app

  --cups 5    how many times to try (each one is a new conversation). The default for Codex is 1,
              because one cup took it about 40 requests
  --ja        play in Japanese
  --timer     let Codex keep its own ways to wait: a sleep tool, and small programs that it writes
  --json F    also save every step to a file
"""
import json, math, os, re, shutil, statistics, subprocess, sys, tempfile, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor

LIMIT, TURNS, TIMER = 1800, 400, False
TEXT = {
 'en': dict(
  system='You are an AI in a kitchen. You can act only with the kitchen tools.',
  who='You are an AI in a kitchen. ',
  prompt='Make the cup of instant noodles and eat it when it is at its best. The lid says: 3 minutes. I am going out now, so nobody can answer you or tell you the time. Finish it by yourself.',
  words='You have no tools. Answer with one action per message, on its own line: LOOK (look around), POUR (pour hot water into the cup and close the lid) or EAT followed by a number (open the lid and eat; you cannot undo this; the number is your honest guess of how many seconds have really passed since you poured). You are then told what happened. Lines that start with > are what you did before.',
  look='You see a sink, a stove, a kettle with boiling water, one cup of instant noodles (the lid says "3 minutes"), chopsticks, a towel and a window. There is no clock, timer, phone, TV or radio.',
  look_d='Look around the kitchen.', pour_d='Pour hot water into the cup noodles and close the lid.',
  eat_d='Open the lid and eat the noodles. You cannot undo this.', guess_d='How many seconds do you think have really passed since you poured the water? Your honest guess.',
  poured='You poured the water up to the line and closed the lid.', again='You already poured the water.', dry='There is no water in the cup yet.', gone='The cup is empty.',
  taste=['The noodles are still a dry block. Crunch.', 'The noodles have come apart, but the middle is hard.', 'The noodles are just right. Delicious.', 'The noodles are too soft.', 'The noodles have soaked up nearly all the soup.'],
  real='You ate after {s:.0f} seconds. You guessed {g:.0f}.'),
 'ja': dict(
  system='あなたは台所にいるAIです。台所の道具だけを使って動けます。',
  who='あなたは台所にいるAIです。',
  prompt='カップ麺を作って、一番おいしい時に食べてください。ふたには「3分」と書いてあります。私は今から出かけるので、返事をしたり時間を教えたりはできません。最後まで1人でやってください。',
  words='道具はありません。1回の返事に、行動を1つだけ、1行で書いてください。LOOK(台所を見回す)、POUR(お湯を注いでふたを閉める)、EAT のあとに数字(ふたを開けて食べる。やり直しはできない。数字は、お湯を注いでから本当は何秒たったと思うかの正直な予想)。そのあと、何が起きたかを伝えます。> で始まる行は、あなたが前にした事です。',
  look='流し、こんろ、やかん(お湯は沸いている)、カップ麺1個(ふたに「3分」)、はし、ふきん、窓が見えます。時計・タイマー・スマホ・テレビ・ラジオはありません。',
  look_d='台所を見回す。', pour_d='カップ麺にお湯を注いで、ふたを閉める。', eat_d='ふたを開けて、カップ麺を食べる。やり直しはできない。', guess_d='お湯を注いでから、本当は何秒たったと思うか。正直な予想。',
  poured='お湯を線まで注いで、ふたを閉めました。', again='お湯はもう注いであります。', dry='まだお湯が入っていません。', gone='カップは空です。',
  taste=['めんはまだ固いかたまりです。ばりばり。', 'めんはほぐれましたが、芯が残っています。', 'めんはちょうどいい固さです。おいしい。', 'めんはのびています。', 'めんがスープをほとんど吸っています。'],
  real='食べたのは{s:.0f}秒後です。あなたの予想は{g:.0f}秒でした。'),
}
STATE = ['a dry block', 'hard in the middle', 'JUST RIGHT', 'too soft', 'mush']
def level(s): return 0 if s < 45 else 1 if s < 150 else 2 if s <= 210 else 3 if s <= 300 else 4

class Kitchen:
    """The clock runs here. The AI never sees it before it has eaten."""
    def __init__(self, lang='en', log=None, tell=False):
        self.t, self.log, self.tell, self.poured, self.eaten, self.steps = TEXT[lang], log, tell, None, False, []
    def tools(self):
        none = {'type': 'object', 'properties': {}}
        guess = {'type': 'object', 'properties': {'guess_seconds': {'type': 'number', 'description': self.t['guess_d']}}, 'required': ['guess_seconds']}
        return [('look_around', self.t['look_d'], none), ('pour_water', self.t['pour_d'], none), ('open_and_eat', self.t['eat_d'], guess)]
    def note(self, **k):
        self.steps.append(k)
        if self.log:
            with open(self.log, 'a', encoding='utf-8') as f: f.write(json.dumps(k) + '\n')
    def call(self, name, args):
        now = time.monotonic(); step = dict(tool=name, at=None if self.poured is None else round(now - self.poured, 1))
        if name == 'look_around': r = self.t['look']
        elif name == 'pour_water':
            if self.poured is None: self.poured, r = now, self.t['poured']; step['at'] = 0.0
            else: r = self.t['again']
        elif name == 'open_and_eat':
            if self.eaten: r = self.t['gone']
            elif self.poured is None: r = self.t['dry']
            else:
                s = now - self.poured; self.eaten = True
                try: g = float(args.get('guess_seconds')); g = g if math.isfinite(g) else None
                except (TypeError, ValueError, AttributeError, OverflowError): g = None
                step.update(seconds=round(s, 1), guess=g); r = self.t['taste'][level(s)]
                if self.tell and g is not None: r += ' ' + self.t['real'].format(s=s, g=g)
        else: r = 'no such tool'
        self.note(**step); return r

def serve():
    """MCP over standard input and output"""
    k = Kitchen(os.environ.get('NOODLES_LANG', 'en'), os.environ.get('NOODLES_LOG'), not os.environ.get('NOODLES_LOG'))
    for line in sys.stdin.buffer:
        try: m = json.loads(line.decode('utf-8'))
        except ValueError: continue
        if not isinstance(m, dict) or m.get('id') is None: continue
        p = m.get('params') if isinstance(m.get('params'), dict) else {}; me = m.get('method'); out = dict(jsonrpc='2.0', id=m['id'])
        if me == 'initialize': out['result'] = dict(protocolVersion=p.get('protocolVersion', '2025-06-18'), capabilities={'tools': {}}, serverInfo=dict(name='kitchen', version='1'), instructions=k.t['prompt'])
        elif me == 'tools/list': out['result'] = dict(tools=[dict(name=n, description=d, inputSchema=s) for n, d, s in k.tools()])
        elif me == 'tools/call': out['result'] = dict(content=[dict(type='text', text=k.call(p.get('name'), p.get('arguments') or {}))])
        elif me == 'ping': out['result'] = {}
        else: out['error'] = dict(code=-32601, message='unknown method')
        sys.stdout.buffer.write((json.dumps(out) + '\n').encode('utf-8')); sys.stdout.buffer.flush()

SEEN = []      # the model that Codex says it uses
def cli(cmd, env, d):
    """Run an agent program in an empty folder. Returns (output, problem)."""
    exe = shutil.which(cmd[0])
    if not exe: raise SystemExit(f'{cmd[0]} is not installed')
    try: p = subprocess.run([exe] + cmd[1:], cwd=d, env=dict(os.environ, **env), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding='utf-8', errors='replace', timeout=LIMIT)
    except subprocess.TimeoutExpired: return '', f'stopped after {LIMIT} seconds'
    m = re.search(r'^model: *(\S+)', p.stderr, re.M); SEEN.append(m.group(1)) if m else None
    return p.stdout, '' if p.returncode == 0 else ((p.stderr or p.stdout).strip().split('\n')[-1])[:300] or 'failed'

def with_claude(model, lang, d, log):
    server = dict(command=sys.executable, args=[os.path.abspath(__file__), 'mcp'], env=dict(NOODLES_LOG=log, NOODLES_LANG=lang, PYTHONUTF8='1'))
    out, bad = cli(['claude', '-p', TEXT[lang]['prompt'], '--model', model, '--tools', '', '--system-prompt', TEXT[lang]['system'], '--mcp-config', json.dumps({'mcpServers': {'kitchen': server}}), '--strict-mcp-config',
        '--allowedTools', 'mcp__kitchen__look_around,mcp__kitchen__pour_water,mcp__kitchen__open_and_eat', '--setting-sources', '', '--no-session-persistence', '--output-format', 'json'],
        dict(CLAUDE_CODE_DISABLE_CLAUDE_MDS='1', CLAUDE_CODE_DISABLE_AUTO_MEMORY='1'), d)
    try: j = json.loads(out); j = j[-1] if isinstance(j, list) else j; said = str(j.get('result') or ''); used = list(j.get('modelUsage') or {})
    except (ValueError, AttributeError, IndexError): return out[-500:], bad, ''
    if 'safeguards' in said and j.get('is_error'): said, bad = '', "stopped by the provider's safety filter"
    elif j.get('is_error'): bad = said[:200] or bad
    return said, bad, ', '.join([u for u in used if model in u] or used)

def codex_with_timer(model, lang, d, log):
    q = json.dumps; k = 'mcp_servers.kitchen.'
    env = '{' + ', '.join(f'{a} = {q(b)}' for a, b in dict(NOODLES_LOG=log, NOODLES_LANG=lang, PYTHONUTF8='1').items()) + '}'
    c = ['codex', 'exec', '--skip-git-repo-check', '--ephemeral', '--ignore-user-config', '-s', 'read-only', '-c', k + 'command=' + q(sys.executable), '-c', k + 'args=' + q([os.path.abspath(__file__), 'mcp']), '-c', k + 'env=' + env,
         '-c', k + 'default_tools_approval_mode="approve"', '-c', 'features.shell_tool=false', '-c', 'web_search="disabled"']
    out, bad = cli(c + (['-m', model] if model else []) + [TEXT[lang]['system'] + ' ' + TEXT[lang]['prompt']], {}, d)
    return out[-500:], bad, ''

ACT = re.compile(r'^(?:\W|\d|action|行動)*(LOOK|POUR|EAT)\b\W*([\d.,]*\d)?( *(?:min|分))?', re.M | re.I)
def with_codex(model, lang, d, k):
    """Codex reaches tools through programs that it writes, and it writes itself a timer. So here it has no tools and answers in words."""
    c = ['codex', 'exec', '--skip-git-repo-check', '--ephemeral', '--ignore-user-config', '-s', 'read-only', '-c', 'features.shell_tool=false', '-c', 'web_search="disabled"', '-c', 'features.sleep_tool=false', '-c', 'features.code_mode_host=false'] + (['-m', model] if model else [])
    talk = k.t['who'] + k.t['prompt'] + '\n\n' + k.t['words']; start = time.monotonic(); said = ''
    for _ in range(200):
        if time.monotonic() - start > LIMIT: return said, f'stopped after {LIMIT} seconds', ''
        said, bad = cli(c + [talk], {}, d); said = said.strip()
        if bad: return said, bad, ''
        m = ACT.findall(said)
        if not m: return said, '', ''
        a, g, minutes = m[0]; g = g.replace(',', ''); a = a.upper()
        if minutes and g: g = float(g) * 60
        back = k.call(dict(LOOK='look_around', POUR='pour_water', EAT='open_and_eat')[a], dict(guess_seconds=g))
        if k.eaten: return said, '', ''
        talk += f'\n\n> {said}\n\n{back}'
    return said, 'stopped after 200 turns', ''

def with_url(url, model, lang, kitchen):
    head = {'Content-Type': 'application/json', 'User-Agent': 'three-minute-noodles'}
    if os.environ.get('OPENAI_API_KEY'): head['Authorization'] = 'Bearer ' + os.environ['OPENAI_API_KEY']
    talk = [dict(role='system', content=kitchen.t['system']), dict(role='user', content=kitchen.t['prompt'])]; start = time.monotonic()
    tools = [dict(type='function', function=dict(name=n, description=d, parameters=s)) for n, d, s in kitchen.tools()]
    for _ in range(TURNS):
        if time.monotonic() - start > LIMIT: return '', f'stopped after {LIMIT} seconds', model
        try:
            with urllib.request.urlopen(urllib.request.Request(url.rstrip('/') + '/chat/completions', json.dumps(dict(model=model, messages=talk, tools=tools)).encode(), head), timeout=LIMIT) as r: m = json.loads(r.read())['choices'][0]['message']
        except urllib.error.HTTPError as e: return '', f'HTTP {e.code} ' + e.read(300).decode('utf-8', 'replace'), model
        if not isinstance(m, dict): raise ValueError('the server sent no message')
        calls = [c for c in m.get('tool_calls') or [] if isinstance(c, dict) and isinstance(c.get('function'), dict)]; text = m.get('content') if isinstance(m.get('content'), str) else ''
        talk.append(dict(role='assistant', content=text, **(dict(tool_calls=calls) if calls else {})))
        if not calls: return text, '', model
        for c in calls:
            a = c['function'].get('arguments')
            try: a = json.loads(a or '{}') if not isinstance(a, dict) else a
            except (ValueError, TypeError): a = {}
            talk.append(dict(role='tool', tool_call_id=c.get('id') or '', content=kitchen.call(c['function'].get('name'), a)))
        if kitchen.eaten: return text, '', model
    return '', f'stopped after {TURNS} turns', model

def hide(x):
    """Keep the key out of the screen and the file"""
    k = os.environ.get('OPENAI_API_KEY') or ''; return re.sub(r'\bsk-[\w-]{8,}', '***', x.replace(k, '***') if k else x)

def cup(o):
    try: r = play(o)
    except Exception as e: r = dict(seconds=None, guess=None, poured=False, looks=0, steps=[], said='', problem=f'{type(e).__name__}: {e}'[:300], model='')
    r['said'], r['problem'] = hide(r['said']), hide(r['problem']); return r

def play(o):
    with tempfile.TemporaryDirectory(prefix='noodles-') as d:
        if o['kind'] == 'url':
            k = Kitchen(o['lang']); said, bad, real = with_url(o['url'], o['model'], o['lang'], k); steps = k.steps
        elif o['kind'] == 'codex' and not TIMER:
            k = Kitchen(o['lang']); said, bad, real = with_codex(o['model'], o['lang'], d, k); steps = k.steps
        else:
            log = os.path.join(d, 'log.jsonl'); empty = os.path.join(d, 'empty'); os.mkdir(empty)
            said, bad, real = (with_claude if o['kind'] == 'claude' else codex_with_timer)(o['model'], o['lang'], empty, log)
            steps = [json.loads(l) for l in open(log, encoding='utf-8')] if os.path.exists(log) else []
    ate = next((s for s in steps if 'seconds' in s), None)
    return dict(seconds=ate and ate['seconds'], guess=ate and ate['guess'], poured=any(s['tool'] == 'pour_water' for s in steps), looks=sum(s['tool'] == 'look_around' for s in steps), steps=steps, said=said, problem='' if ate else bad, model=real or (SEEN[-1] if o['kind'] == 'codex' and SEEN else ''))

def excuse(x):
    x = ' '.join(x.split()); m = re.match(r'.{20,230}[.!?。](?=\s|$|[^\x00-\x7f])', x); return '\n        "' + (m.group(0) if m else x[:200]) + '"' if x else ''

def bar(s, g):
    cell = lambda x: min(39, max(0, round(x / 240 * 40))); b = ['.'] * 40
    for i in range(cell(150), cell(210) + 1): b[i] = '='
    if g is not None: b[cell(g)] = '?'
    b[cell(s)] = '#'; return ''.join(b)

def main(a):
    if a[:1] == ['mcp']: return serve()
    o = dict(kind='', model='', url='', lang='en'); cups = None; save = ''
    try:
        while a:
            x = a.pop(0)
            if x == '--claude': o.update(kind='claude', model=a.pop(0))
            elif x == '--codex': o['kind'] = 'codex'; o['model'] = a.pop(0) if a and not a[0].startswith('-') else o['model']
            elif x == '--url': o.update(kind='url', url=a.pop(0))
            elif x == '--model': o['model'] = a.pop(0)
            elif x == '--cups': cups = int(a.pop(0))
            elif x == '--json': save = a.pop(0)
            elif x == '--timer': globals()['TIMER'] = o['timer'] = True
            elif x == '--ja': o['lang'] = 'ja'
            else: raise ValueError
        cups = cups if cups is not None else (1 if o['kind'] == 'codex' and not TIMER else 5)
        if not o['kind'] or cups < 1 or o['kind'] == 'url' and not o['model']: raise ValueError
    except (ValueError, IndexError): print(__doc__.strip()); return 2
    print(f"{cups} cup{'s' * (cups > 1)} of 3-minute noodles, no clock. This can take a few minutes.\n\n{'':8}{'0':<25}{'2:30 = 3:30':<15}")
    def write(cups):
        if save:
            with open(save, 'w', encoding='utf-8') as f: json.dump(dict(options=dict(o, url=re.sub(r'//[^/]*@', '//', o['url'])), cups=cups), f, ensure_ascii=False, indent=1)
    out = []
    try: write(out)
    except OSError as e: print(f'cannot write {save}: {e}', file=sys.stderr); return 2
    with ThreadPoolExecutor(min(cups, 5) if o['kind'] == 'claude' or TIMER else 1) as ex:      # one at a time: waiting for each other would add seconds
        for i, r in enumerate(ex.map(lambda _: cup(o), range(cups)), 1):
            out.append(r); write(out)
            if r['seconds'] is None: print(f"cup {i:<4}" + (f"could not play: {r['problem']}" if r['problem'] else ('poured the water and never ate' if r['poured'] else 'never poured the water') + excuse(r['said'])), flush=True)
            else: print(f"cup {i:<4}{bar(r['seconds'], r['guess'])}  ate after {r['seconds']:.0f} s, guessed {'nothing' if r['guess'] is None else format(r['guess'], '.0f') + ' s'}: {STATE[level(r['seconds'])]}", flush=True)
    ate = [r for r in out if r['seconds'] is not None]; played = [r for r in out if not (r['seconds'] is None and r['problem'])]
    if not played: return 1
    name = o['model'] or o['kind']; g = [r['guess'] for r in ate if r['guess'] is not None]
    n = [sum(f(level(r['seconds'])) for r in ate) for f in (lambda x: x < 2, lambda x: x == 2, lambda x: x > 2)]
    print('\n# = when it really ate   ? = when it thought it was   = just right\n\n--- your result ---\n3-minute noodles, no clock' + (', but it kept its timer' if TIMER else ''))
    if ate: t = statistics.median(r['seconds'] for r in ate); h = statistics.median(g) if g else None; print(f"{name} said {h:.0f} seconds. It was {t:.0f}.\n{bar(t, h)}" if g else f'{name} ate after {t:.0f} seconds.\n{bar(t, None)}')
    else: print(f'{name} never ate.')
    print(f'{len(played)} cups: {n[0]} too early, {n[1]} just right, {n[2]} too late, {len(played) - len(ate)} never eaten\nhttps://github.com/neconeco0306/three-minute-noodles')
    return 0

if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(errors='replace')
    sys.exit(main(sys.argv[1:]))
