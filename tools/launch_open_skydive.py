import json, os, socket, subprocess, sys, time
mcp = json.load(open(os.path.expanduser(r'~\mcp-longctx-lab\longctx-mcp\cherry-studio-mcp.json'), encoding='utf-8'))
ds_key = mcp['mcpServers']['longctx']['env']['LONGCTX_API_KEY']
model = sys.argv[1] if len(sys.argv) > 1 else 'deepseek-flash'
logname = sys.argv[2] if len(sys.argv) > 2 else 'open-skydive-run5.log'
env = {k: v for k, v in os.environ.items() if not k.startswith('ANTHROPIC') and k != 'ELECTRON_RUN_AS_NODE'}
def _port_up(port):
    sk = socket.socket(); sk.settimeout(0.3)
    try:
        sk.connect(('127.0.0.1', port)); return True
    except Exception:
        return False
    finally:
        sk.close()
if not _port_up(8084):
    subprocess.Popen([sys.executable, '-I', '-X', 'utf8', r'D:\Strata\longctx-proxy-2.9\proxy\desk_hub.py'],
                     stdout=open(r'D:\Strata\longctx-proxy-2.9\proxy\desk_hub_stdout.log', 'ab'),
                     stderr=subprocess.STDOUT, creationflags=0x00000008 | 0x00000200)
    time.sleep(1.0)
if _port_up(8084):
    env['SKYDIVE_WS_HUB'] = 'ws://127.0.0.1:8084/desk'
else:
    env.pop('SKYDIVE_WS_HUB', None)
env.update({
    'SKYDIVE_PROVIDER': 'chat',
    'CHAT_BASE_URL': 'http://127.0.0.1:8082/v1',
    'CHAT_MODEL': model,
    'CHAT_API_KEY': ds_key if model.startswith('deepseek') else '1',
    'SKYDIVE_DUAL_DECIDER': 'planner',
    'VALEN_DISABLED': '1',
    'SKYDIVE_TIMINGS': '1',
    'SKYDIVE_UI_CARD_URL': 'http://127.0.0.1:8082/desk/card',
})
exe = r'C:\Users\user\AppData\Local\Programs\Open Skydive\Open Skydive.exe'
out = open(os.path.join(r'D:\OpenSkydive_dl', logname), 'wb')
p = subprocess.Popen([exe, '--remote-debugging-port=9333'], env=env, stdout=out, stderr=subprocess.STDOUT, cwd=r'C:\Users\user\AppData\Local\Programs\Open Skydive')
print('launched', p.pid, 'model', model)
