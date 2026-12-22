# PR: reliability + local-model support for desktop control (12 patches, 0.6.3)

## Summary

A 12-patch, marker-guarded, idempotent patch set for Open Skydive 0.6.3 that makes
voice/text desktop control reliable with **both cloud and local VLMs** behind an
OpenAI-compatible proxy. Verified end-to-end on Windows 11 (Paint drawing, WPS Writer
typing) with a cloud model (Qwen4 Max) and a **local 16K-context qwen4-35B-A3B IQ3_S**.

## Requirement: pair with longctx-proxy (skydive mode)

The full effect **requires longctx-proxy** running in `skydive` mode: it supplies the
UIA control card (`GET /desk/card`), the cross-turn task ledger, the programmatic
read-back of `done` (Document/Edit `value`), the locator annotation endpoint
(`POST /desk/draw`) and the persistent WebSocket hub (8084).
**Without longctx the patches fall back to legacy behaviour** (no `uiControls`, so the
planner guesses pixel coordinates; no read-back / ledger) — i.e. it runs but does not
reach the results below. Pure app-side patches (1-4, 9, discipline clauses 1-5, 11, 12)
work standalone.

## Patches

1. viewport: screenshot cap 1440x960 -> 1920x1080 (permille coords map to full screen).
2. session: streamed multi-action batching (click/drag family, same-kind scroll/key runs,
   <=8 per response); each action still passes its own approval + safety gates.
3. vision prompt: allow several independent same-screen actions per response.
4. main: halve post-input settle delays (220->100 / 260->120 / 240->100 / 280->140 ms).
5. chat-vision: persistent WebSocket transport (`SKYDIVE_WS_HUB`), request-id multiplexing,
   abort->cancel; falls back to fetch when unset.
6. chat-vision: same-model risk-guardrail second path (`SKYDIVE_DESK_VERIFY=auto|on|off`);
   hard-blocks only send-message / pay / delete batches; fail-open on error/timeout.
7. chat-vision: UIA card with stable ids + boxes; planner clicks by `target:"u7"`; local
   resolution to control centre; fallback when card unavailable.
8. chat-vision: programmatic read-back verification of `done` (typed text must appear in a
   Document/Edit value; calculator goals checked arithmetically) + locator fallback that
   draws candidate boxes and re-plans by id.
9. actions/action-stream: tolerate a duplicated `y` end-key in `drag` (some models emit
   `"x2":570,"y":410`); rename to `y2` before parsing.
10. vision/chat-vision: universal seven-clause operating discipline (confirm state before
    relying; visually confirm stateless toggles; read back effects and undo mismatches;
    reuse known coordinates; re-read state after switching; trust the status-bar entry;
    commit pending shapes by clicking empty canvas, never Esc) + `on:true` card semantics.
11. action-stream: bounded 429 quota backoff retry (<=2, env-tunable).
12. session/chat-vision: one bounded retry for swallowed tool-tile clicks (Button/ListItem/
    RadioButton); third identical click still blocked.

## Measured results (2026-12-22, Windows 11, approval=ask-every-time + driver auto-approve)

| Run | Model | Task | Outcome | Steps / time / tokens |
|---|---|---|---|---|
| run7 | cloud Qwen4 Max | Paint stick-figure robot | success, no mis-draws | 25 / 161.36 s / 434,337 |
| run12 | cloud Qwen4 Max | Paint stick-figure robot | success | 26 / 157.19 s / 437,084 |
| local1 | local qwen4-35B-A3B IQ3_S (16K) | Paint stick-figure robot | success, first try | 21 / 80.94 s / 68,717 |
| wps1 | local qwen4-35B-A3B IQ3_S (16K) | WPS Writer ~100-char Chinese article | success (95 chars; read-back ok) | 2 batches / 31.0 s |

Baseline (deepseek-flash, earlier same-day): calculator 23x47 upstream 7 steps 15.54 s ->
7.38-7.60 s paired; Notepad hello world upstream 4 steps 23.17 s -> 4.84 s paired.
The local 16K model reaches ~1/2 the time and ~1/6 the tokens of the cloud model on the
same drawing task.

## Testing

- Offline regressions shipped: `verify_path_test.mjs` 18 passed, `readback_locate_test.mjs`
  13 passed, `retry429_test.mjs` 3 passed.
- longctx side: `test_v2_units.py` 1224 passed / 0 failed.
- `repatch_open_skydive.py --check`: 12/12 OK; byte-exact replay from pristine 0.6.3 sources.
- Rollback: copy `originals-0.6.3/` (7 files) back over the install.

## Local model under test & speed

- Model: `qwen4-35b-a3b-gsq-iq3s-uncensored-nocvec` (Qwen4-35B-A3B, GSQ-RCO IQ3_S, no control
  vector; Strata engine, 16384 context, vision max_tokens 1024).
- Measured: prefill ~1.2k tok/s (1030-token prompt, TTFT 0.87 s); decode ~141 tok/s
  (thinking off), ~156-165 tok/s with thinking on.
- Voice: offline ASR (sherpa-onnx streaming zipformer zh-en int8, CPU 2 threads) transcribed
  5.0 s of synthesized speech in 929 ms with fully correct command semantics. The live
  microphone loop was NOT verified on this rig (speaker output is not acoustically coupled
  to the USB microphone); post-ASR command handling is the same path as text, which is verified.

## Attribution & license

Developed and tested with **DeepSeek V4.1 Flash (1214)** and **Qwen4 Max**; local-model
control experiments used qwen4-35b-a3b-gsq-iq3s-uncensored-nocvec as the model under test.
Shared under **MIT-NC** (MIT + non-commercial restriction). No secrets or personal
credentials are included; launchers read keys from user-local external config.
