# -*- coding: utf-8 -*-
"""Open Skydive 一键重打补丁（2026-12-22）

背景：Open Skydive 更新会覆盖 resources/app 里的 4 处本地补丁（viewport / session /
vision / main）。本脚本幂等检查并重打，可重复运行；未匹配到预期原文时报错不动文件，
提示人工核对新版源码。

用法：
  python -X utf8 repatch_open_skydive.py [--check] [app_dir]
  app_dir 默认 C:\\Users\\abd\\AppData\\Local\\Programs\\Open Skydive\\resources\\app
"""
from __future__ import annotations

import datetime
import json
import shutil
import sys
from pathlib import Path

DEFAULT_APP = Path(r"C:\Users\user\AppData\Local\Programs\Open Skydive\resources\app")

PATCHES = [
    {
        "name": "viewport 1920",
        "file": "src/viewport.mjs",
        "old": "  const scale = Math.min(1440 / w, 960 / h, 1)",
        "new": "  const scale = Math.min(1920 / w, 1080 / h, 1)",
        "count": 2,
    },
    {
        "name": "session 流式批量（click/drag/scroll/key 串 ≤8）",
        "file": "src/session.mjs",
        "old": "  if (batch[end].name === 'click') end++",
        "new": (
            "  // patched (5.2.6 streaming): one answer may carry a run of plain input\n"
            "  // actions that do not depend on intermediate screens — click/drag keypad or\n"
            "  // drawing style, repeated scrolls, or repeated non-send key presses — up to 8.\n"
            "  // Every action still goes through its own approval and safety checks.\n"
            "  const head = batch[end].name\n"
            "  if (head === 'click' || head === 'drag' || head === 'scroll' || head === 'key') {\n"
            "    end++\n"
            "    while (end - first < 8 && batch[end] && !batch[end].messageReview) {\n"
            "      const k = batch[end].name\n"
            "      const sameFamily = (head === 'click' || head === 'drag') ? (k === 'click' || k === 'drag') : k === head\n"
            "      if (!sameFamily) break\n"
            "      if (k === 'key' && ['enter', 'return', 'alt+enter', 'primary+enter', 'shift+enter'].includes(String(batch[end].key || '').toLowerCase())) break\n"
            "      end++\n"
            "    }\n"
            "  }"
        ),
        "marker": "patched (5.2.6 streaming)",
        "count": 1,
    },
    {
        "name": "vision 多动作一批 prompt",
        "file": "desktop/vision.mjs",
        "old": "  'Do one UI interaction per turn. If typing in a field, you may output up to THREE actions: click the field, optional primary+a, then type. If you already clicked a text field in completedActions (even if the focus ring or caret is subtle), emit primary+a (if replacing) and type directly without clicking it again. Never fill multiple fields in the same response. Never retype the same value after a completed type unless a clearly visible value disagrees. Do not add done until the result is visible.',",
        "new": "  'Do one UI interaction per turn by default. When several next actions are visible on the same screen and will not move or change because of the earlier ones (for example a run of keypad keys, consecutive list clicks, repeated drags, or repeated scrolls), you may output them together in one {\"actions\":[...]} array and they will run in order. If typing in a field, you may output up to THREE actions: click the field, optional primary+a, then type. If you already clicked a text field in completedActions (even if the focus ring or caret is subtle), emit primary+a (if replacing) and type directly without clicking it again. Never fill multiple fields in the same response. If the next step depends on what appears after an action, stop and wait for the next screenshot. Never retype the same value after a completed type unless a clearly visible value disagrees. Do not add done until the result is visible.',",
        "marker": "Do one UI interaction per turn by default.",
        "count": 1,
    },
    {
        "name": "main 输入后 settle 延时减半",
        "file": "desktop/main.mjs",
        "old": (
            "        const settleMs =\n"
            "          a.name === 'type' || (a.name === 'key' && (a.key === 'primary+k' || a.key === 'primary+f'))\n"
            "            ? 260\n"
            "            : a.name === 'scroll'\n"
            "              ? 240\n"
            "              : a.name === 'click' || a.name === 'move' || a.name === 'rightClick'\n"
            "                ? 220\n"
            "                : 0\n"
            "        // Give desktop UI transitions, smooth scrolling, search popovers and dropdown results a brief window to paint.\n"
            "        if (settleMs) await delay(settleMs, signal)\n"
            "        // Switching/opening another app (e.g. via Dock or background window click) takes longer to finish painting.\n"
            "        if (focusBefore != null && focusToken() !== focusBefore) await delay(280, signal)"
        ),
        "new": (
            "        const settleMs =\n"
            "          a.name === 'type' || (a.name === 'key' && (a.key === 'primary+k' || a.key === 'primary+f'))\n"
            "            ? 120\n"
            "            : a.name === 'scroll'\n"
            "              ? 100\n"
            "              : a.name === 'click' || a.name === 'move' || a.name === 'rightClick'\n"
            "                ? 100\n"
            "                : 0\n"
            "        // Give desktop UI transitions, smooth scrolling, search popovers and dropdown results a brief window to paint.\n"
            "        if (settleMs) await delay(settleMs, signal)\n"
            "        // Switching/opening another app (e.g. via Dock or background window click) takes longer to finish painting.\n"
            "        if (focusBefore != null && focusToken() !== focusBefore) await delay(140, signal)"
        ),
        "marker": "if (focusBefore != null && focusToken() !== focusBefore) await delay(140, signal)",
        "count": 1,
    },
]


def main(argv: list[str]) -> int:
    check_only = "--check" in argv
    args = [a for a in argv[1:] if not a.startswith("--")]
    app = Path(args[0]) if args else DEFAULT_APP
    if not app.exists():
        print(f"[FAIL] app dir not found: {app}")
        return 2
    print(f"app dir: {app}  mode: {'check' if check_only else 'apply'}")
    patches = list(PATCHES)
    for extra in sorted(Path(__file__).parent.glob("repatch_*.json")):
        try:
            patches += json.loads(extra.read_text(encoding="utf-8")).get("patches", [])
        except Exception as exc:
            print(f"[WARN] extra patches unreadable ({extra.name}):", exc)
    failed = 0
    for p in patches:
        f = app / p["file"]
        if not f.exists():
            print(f"  [FAIL] {p['name']}: 文件不存在 {f}")
            failed += 1
            continue
        raw = f.read_bytes()
        crlf = raw.count(b"\r\n")
        text = raw.decode("utf-8").replace("\r\n", "\n")
        if "repls" in p:
            if p["marker"] in text:
                print(f"  [OK]   {p['name']}: 已是补丁状态")
                continue
            if any(text.count(o) != 1 for o, _n in p["repls"]):
                print(f"  [FAIL] {p['name']}: 未匹配原文（共 {len(p['repls'])} 处）——新版源码可能变了，需人工核对")
                failed += 1
                continue
            if check_only:
                print(f"  [TODO] {p['name']}: 未打补丁（可运行本脚本）")
                continue
            bak = f.with_name(f.name + ".bak-" + datetime.date.today().strftime("%Y%m%d"))
            if not bak.exists():
                shutil.copy2(f, bak)
                print(f"         备份 -> {bak.name}")
            out = text
            for o, n in p["repls"]:
                out = out.replace(o, n, 1)
            f.write_bytes(out.encode("utf-8"))
            print(f"  [DONE] {p['name']}: 已打补丁（{len(p['repls'])} 处；原文件 CRLF={crlf}，改写为 LF）")
            continue
        want = p["count"]
        if text.count(p["new"]) == want:
            print(f"  [OK]   {p['name']}: 已是补丁状态")
            continue
        if text.count(p["old"]) != want:
            print(f"  [FAIL] {p['name']}: 未匹配原文（old={text.count(p['old'])} want={want}）——新版源码可能变了，需人工核对")
            failed += 1
            continue
        if check_only:
            print(f"  [TODO] {p['name']}: 未打补丁（可运行本脚本）")
            continue
        bak = f.with_name(f.name + ".bak-" + datetime.date.today().strftime("%Y%m%d"))
        if not bak.exists():
            shutil.copy2(f, bak)
            print(f"         备份 -> {bak.name}")
        out = text.replace(p["old"], p["new"])
        f.write_bytes(out.encode("utf-8"))
        print(f"  [DONE] {p['name']}: 已打补丁（原文件 CRLF={crlf}，改写为 LF）")
    print("result:", "ALL OK" if not failed else f"{failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
