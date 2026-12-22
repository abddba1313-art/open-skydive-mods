"""One-click desktop launcher: ensure longctx 8082/8084, then Open Skydive with a model.

Usage: python -I -X utf8 launch_desktop.py [model] [logname]
Default model: local qwen4-35b-a3b-gsq-iq3s-uncensored-nocvec (via longctx 8082 -> 8080).
"""
import importlib.util
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

BASE = Path(r'D:\Strata\longctx-proxy-2.9')
MODEL = sys.argv[1] if len(sys.argv) > 1 else 'qwen4-35b-a3b-gsq-iq3s-uncensored-nocvec'
LOG = sys.argv[2] if len(sys.argv) > 2 else 'open-skydive-desktop.log'


def port_up(port):
    sk = socket.socket()
    sk.settimeout(0.3)
    try:
        sk.connect(('127.0.0.1', port))
        return True
    except Exception:
        return False
    finally:
        sk.close()


def start_proxy():
    for k, fn in (('LONGCTX_GUI_PROFILES', 'profiles.json'),
                  ('LONGCTX_GUI_TARGETS', 'targets.json'),
                  ('LONGCTX_GUI_ROUTING', 'routing.json'),
                  ('LONGCTX_GUI_THINKING', 'thinking.json'),
                  ('LONGCTX_GUI_PRICING', 'pricing.json')):
        os.environ[k] = str(BASE / 'app' / fn)
    sys.path.insert(0, str(BASE / 'app-src'))
    spec = importlib.util.spec_from_file_location('gm', BASE / 'app-src' / 'main.py')
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    profs = m.load_profiles()
    tg = m.load_targets(profs)
    p = profs[0]
    t = next((x for x in tg if x.get('enabled')), {})
    env = m.build_env(p, t, '127.0.0.1', 8082)
    cat = {}
    for x in tg:
        mid = (x.get('model') or '').strip()
        burl = (x.get('base_url') or '').strip()
        if not mid or not burl:
            continue
        ent = {'id': mid, 'base_url': burl, 'api_key': (x.get('api_key') or '').strip(),
               'extra_json': (x.get('extra_json') or '').strip(),
               'max_think': int(x.get('max_think') or 0)}
        nm = x.get('name') or ''
        if mid not in cat:
            cat[mid] = ent
        elif mid == 'qwen4-max' and nm.startswith('百炼 token-plan'):
            cat[mid] = ent
    env['PROXY_MODEL_CATALOG'] = json.dumps(list(cat.values()), ensure_ascii=False)
    py = sys.executable
    out = open(str(BASE / 'proxy' / 'proxy-stdout.log'), 'ab')
    subprocess.Popen([py, 'proxy.py'], cwd=str(BASE / 'proxy'), env=env,
                     stdout=out, stderr=subprocess.STDOUT,
                     creationflags=0x00000008 | 0x00000200)
    for _ in range(30):
        if port_up(8082):
            return True
        time.sleep(0.5)
    return False


if not port_up(8082):
    print('starting longctx 8082 ...')
    if not start_proxy():
        print('longctx 8082 failed to start')
        sys.exit(1)
if not port_up(8084):
    subprocess.Popen([sys.executable, '-I', '-X', 'utf8', str(BASE / 'proxy' / 'desk_hub.py')],
                     stdout=open(str(BASE / 'proxy' / 'desk_hub_stdout.log'), 'ab'),
                     stderr=subprocess.STDOUT, creationflags=0x00000008 | 0x00000200)
    time.sleep(1.0)

env = {k: v for k, v in os.environ.items() if not k.startswith('ANTHROPIC') and k != 'ELECTRON_RUN_AS_NODE'}
if port_up(8084):
    env['SKYDIVE_WS_HUB'] = 'ws://127.0.0.1:8084/desk'
else:
    env.pop('SKYDIVE_WS_HUB', None)
env.update({
    'SKYDIVE_PROVIDER': 'chat',
    'CHAT_BASE_URL': 'http://127.0.0.1:8082/v1',
    'CHAT_MODEL': MODEL,
    'CHAT_API_KEY': '1',
    'SKYDIVE_DUAL_DECIDER': 'planner',
    'VALEN_DISABLED': '1',
    'SKYDIVE_TIMINGS': '1',
    'SKYDIVE_UI_CARD_URL': 'http://127.0.0.1:8082/desk/card',
})
exe = r'D:\Open Skydive\Open Skydive.exe'
out = open(os.path.join(r'D:\OpenSkydive_dl', LOG), 'wb')
p = subprocess.Popen([exe, '--remote-debugging-port=9333'], env=env, stdout=out,
                     stderr=subprocess.STDOUT, cwd=r'D:\Open Skydive')
print('launched Open Skydive pid', p.pid, 'model', MODEL)
