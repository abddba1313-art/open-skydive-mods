# -*- coding: utf-8 -*-
"""voice_watcher.py — 5.2.7z80: the fast brain owns voice sending (with OS patch z79 disabling auto-submit).

Architecture (user 2026-12-26):
  - ASR silence windows no longer decide anything. The mic keeps transcribing into #prompt's placeholder.
  - This watcher polls every 2 s, accumulates ASR segments (a placeholder that stops being a prefix
    extension = new segment; commit the old one), and asks the fast brain (adapter :8089):
      idle  + stable 8 s or spoken 发送  -> intent_complete -> send
      task running + new speech          -> 改口(revise) / 补充(append) / 换任务(switch) -> send as composer input
  - Composer input while a task runs is the OS's own adjustment channel, so delivery needs no other hook.

Run: python -X utf8 voice_watcher.py     Log: D:\\OpenSkydive_dl\\voice_watcher.log
"""
import json
import sys
import time
import urllib.request

from playwright.sync_api import sync_playwright

CDP = 'http://127.0.0.1:9333'
ADAPTER = 'http://127.0.0.1:8089/v1/decisions'
POLL_S = 2.0
STABLE_S = 8.0
LOG = r'D:\OpenSkydive_dl\voice_watcher.log'
SEND_WORDS = ('发送', '发出去', '执行发送', '可以发送')
RUNNING = ('正在观察', '执行中', '正在核对', '你想询问进度', '已暂停')   # z80d: scan the WHOLE body, not
                                                 # line 1; 录音中/等待 are mic/UI states, not task states.
HINTS = ('请再说一遍', '说出或输入', '输入新的指令', '点击检测', '正在聆听', '正在准备语音',
         '询问进度或原因', '你想询问进度', '录音中', '正在核对点击位置',
         '或输入完整指令', '你想做的事', '输入新的指令以调整', '以调整')   # z80d: UI status strings leak into #prompt's placeholder —
                                                 # they are not user speech. z80e adds the two survivors.

REVIEW_Q = ('A desktop agent proposes an action and the user enabled per-action approval (请确认). '
            'Approve ordinary navigation: clicking controls, typing search queries or text into fields, '
            'switching tabs/windows (primary+tab), scrolling, Enter, moving panels, waiting. '
            "Deny anything destructive, externally sending, or not clearly part of the user's request: "
            'deleting files/content, emptying trash, closing or quitting apps, submitting 发送/下单/支付, running commands.',
            [('approve', 'ordinary navigation or typing that serves the stated task'),
             ('deny', 'destructive, sending, paying, or unrelated to the user request')])

INTENT_Q = ('Does this (possibly multi-segment) dictation contain a complete, actionable request for a '
            'desktop agent? Judge the TEXT as a whole; trailing hesitations do not make it incomplete if '
            'the action and object are stated.',
            [('ready', 'action and object are stated enough to begin'),
             ('wait', 'a required action or object is still missing'),
             ('unknown', 'too unclear to decide')])
FOLLOW_Q = ('A desktop task is already running. Classify this new utterance relative to it.',
            [('revise', 'corrects or changes something the agent should do differently now (改成/不要/先别/我说错了)'),
             ('append', 'adds a requirement or detail to the running task (还要/补充/再加/另外)'),
             ('switch', 'abandons the running task and states a different new task (别做了/换个任务/先管这个)'),
             ('interrupt', 'orders the agent to STOP what it is doing right now without naming a new task (停下/别动/住手/取消/危险)'),
             ('wait', 'asks the agent to hold on because the user is not finished or will speak again soon (等一下/别急/我还没说完), or the utterance is clearly an unfinished fragment of what the agent should act on later'),
             ('unknown', 'neither: chit-chat, a question unrelated to control, or unclear')])


def log(msg):
    with open(LOG, 'a', encoding='utf-8') as fh:
        fh.write(time.strftime('%H:%M:%S ') + msg + '\n')


def ask(name, instr, choices, context):
    qs = [{'name': name, 'type': 'choice', 'instructions': instr,
           'choices': [{'value': v, 'description': d} for v, d in choices]}]
    body = {'model': 'x', 'input': context, 'questions': qs}
    req = urllib.request.Request(ADAPTER, data=json.dumps(body, ensure_ascii=False).encode('utf-8'),
                                 headers={'Content-Type': 'application/json'})
    try:
        r = json.load(urllib.request.urlopen(req, timeout=30))
        a = (r.get('answers') or [{}])[0]
        return a.get('choice'), (a.get('probabilities') or [{}])[0].get('probability', 0)
    except Exception as exc:  # noqa: BLE001
        log(f'ask failed: {type(exc).__name__}: {exc}')
        return None, 0


def grab_page(playwright):
    b = playwright.chromium.connect_over_cdp(CDP)
    return next(x for x in b.contexts[0].pages if 'index.html' in x.url)


def main():
    with sync_playwright() as p:
        pg = grab_page(p)
        log('watcher v2f up (z80): 2s poll, fast-brain owns sending, reconnects on dead page')
        buf, pending, last_change, pending_answer = '', '', time.time(), None
        asked_whole = None
        asked_review = None
        while True:
            time.sleep(POLL_S)
            try:
                ph = pg.evaluate("() => document.getElementById('prompt')?.placeholder || ''").strip()
                body = pg.evaluate("() => document.body.innerText")
                head = body.splitlines()[0]
            except Exception as exc:  # noqa: BLE001
                # z80f: the cached page dies when the OS reloads its renderer — re-acquire, don't retry dead.
                log(f'cdp lost: {type(exc).__name__}: {exc} — reconnecting')
                pg = None
                for _ in range(20):
                    time.sleep(3)
                    try:
                        pg = grab_page(p)
                        buf, pending, last_change, asked_whole = '', '', time.time(), None
                        log('cdp reconnected')
                        break
                    except Exception:  # noqa: BLE001
                        continue
                continue
            running = any(k in body for k in RUNNING)
            # z84: 每次询问的动作确认弹窗（请确认 · X）也归快脑代答，人不再碰鼠标
            rev = next((l for l in body.splitlines() if l.startswith('请确认')), '')
            if rev and rev != asked_review:
                asked_review = rev
                choice, prob = ask('action_review', REVIEW_Q[0], REVIEW_Q[1], {'action': rev})
                try:
                    if choice == 'approve':
                        pg.click('#allow', timeout=4000)
                        log(f'review approved: {rev[:40]!r} ({prob:.2f})')
                    elif choice == 'deny':
                        pg.click('#deny', timeout=4000)
                        log(f'review denied: {rev[:40]!r} ({prob:.2f})')
                except Exception as exc:  # noqa: BLE001
                    log(f'review click failed: {type(exc).__name__}: {exc}')
            elif not rev:
                asked_review = None

            if pending_answer:                              # z82b: (choice, text, task_title, t)
                pa, pa_text, pa_title, pa_t = pending_answer
                if time.time() - pa_t > 180:
                    pending_answer = None
                elif '你想询问进度' in body:
                    try:
                        if pa == 'resume':
                            pg.click('#resume', timeout=4000)
                            log('answered pause: 继续执行')
                        else:
                            merged = {'append': pa_title + '，补充要求：' + pa_text,
                                      'revise': pa_title + '，其中改为：' + pa_text,
                                      'switch': pa_text, 'interrupt': pa_text}[pa]
                            pg.fill('#prompt', '改口：' + merged)
                            pg.press('#prompt', 'Enter')
                            log(f'answered pause: 改口提交 ({pa}) {merged[:50]!r}')
                        pending_answer = None
                    except Exception as exc:  # noqa: BLE001
                        log(f'answer failed: {type(exc).__name__}: {exc}')
            if ph and any(h in ph for h in HINTS):
                # strip UI noise from a mixed placeholder; keep only the user's words (z80d)
                for h in HINTS:
                    ph = ph.replace(h, '').strip('，。… ')
                if not ph or ph in ('…', '。'):
                    ph = ''
            # segment accumulation: extension keeps pending, divergence commits it
            if ph and ph != pending:
                if pending and not ph.startswith(pending):
                    buf = (buf + '，' + pending) if buf else pending
                if ph != pending:
                    pending, last_change = ph, time.time()
            stable_for = time.time() - last_change
            whole = ((buf + '，' + pending) if buf and pending else (buf or pending)).strip('， ')
            if not whole:
                continue
            wants_send = whole.endswith(SEND_WORDS)
            if not (wants_send or stable_for >= STABLE_S):
                continue
            if wants_send:
                for w in sorted(SEND_WORDS, key=len, reverse=True):
                    if whole.endswith(w):
                        whole = whole[:-len(w)].strip('， 。！ ')
                        break
            if whole == asked_whole and not wants_send:
                continue                      # z80g: same text already judged — don't re-ask every poll
            asked_whole = whole
            if running:
                choice, prob = ask('follow_up', FOLLOW_Q[0], FOLLOW_Q[1],
                                   {'runningTask': head[:200], 'utterance': whole})
                log(f'follow-up {whole[:40]!r} -> {choice} {prob:.2f}')
                if choice in ('unknown', 'wait') or prob < 0.55:
                    # z83: unknown = stutter/garbage (01:12:18 实测) — DROP the buffer, else the junk
                    # merges into the next dictation and a garbage sentence gets sent as a new task
                    # (01:13:11 实证). wait = the user will continue — keep the buffer and allow re-judge.
                    if choice == 'wait':
                        asked_whole = None
                    else:
                        buf, pending, asked_whole = '', '', None
                    continue
                if choice == 'interrupt':
                    text = '立即暂停当前操作'
                else:
                    text = {'revise': whole, 'append': '补充要求：' + whole, 'switch': '别管原来的，新任务：' + whole}[choice]
            else:
                choice, prob = ask('intent_complete', INTENT_Q[0], INTENT_Q[1],
                                   {'speech': {'transcript': whole, 'stage': 'watcher'}})
                log(f'dictation {whole[:40]!r} stable {stable_for:.0f}s -> {choice} {prob:.2f}')
                if choice != 'ready' and not wants_send:
                    # z80g: a wait verdict USED to drop the buffer — the user's next breath-segment then
                    # started from zero and neither half was ever complete, so nothing sent (00:57/00:58 实测).
                    # Keep accumulating; expire only after the user went quiet for 90 s.
                    # z83: but 'unknown' (garbage/stutter) drops immediately — keeping junk poisons the merge.
                    if choice == 'unknown' or time.time() - last_change > 90:
                        log(f'{"expired" if choice != "unknown" else "junk dropped"}: {whole[:40]!r}')
                        buf, pending, asked_whole = '', '', None
                    continue
                text = whole
            try:                                    # z80e: the pause dialog appears AFTER the planner
                pg.fill('#prompt', text)            # runs (10-30 s), not right after send — remember the
                pg.press('#prompt', 'Enter')        # classification and answer it from the main poll loop
                buf, pending, last_change = '', '', time.time()
                if running:
                    # z82b: keep the running task title — the 改口 answer must be self-contained,
                    # a bare fragment makes the OS REPLACE the task (01:09:31 原任务丢失实证).
                    title = head.split('·', 1)[-1].strip() if '·' in head else head[:80]
                    pending_answer = (choice, whole, title, time.time())
                log(f'sent: {text[:70]!r}')
                # z80c: the UI tears the listening session down once a task starts — press the mic back
                # on so the user can keep talking (改口/补充). A user-pressed 停止 is respected: we only
                # resume in the 2 s right after our own send.
                time.sleep(1.5)
                if pg.evaluate("() => { const m = document.getElementById('mic');"
                               "return m && !m.hidden && m.getAttribute('aria-pressed') !== 'true' }"):
                    pg.click('#mic')
                    log('mic resumed after send')
            except Exception as exc:  # noqa: BLE001
                log(f'send failed: {type(exc).__name__}: {exc}')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    main()
