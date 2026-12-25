# Open Skydive 0.6.3 本地改动存档 + 实测（配套 longctx 5.2.7，2026-12-22）

**License: MIT-NC**（MIT 正文 + 非商业附加条款，见 `LICENSE`）。本目录所有共享内容同协议。
**脱敏声明**：本目录不含任何 API key / token / 个人路径凭据；启动器从用户本机外部配置读 key。
**开发/测试模型声明**：对 longctx 与 Open Skydive 的修改和实测由 **DeepSeek V4.1 Flash (1214)** 与 **Qwen4 Max** 完成；本机对照实验的被测模型为 qwen4-35b-a3b-gsq-iq3s-uncensored-nocvec（Strata 8080）。
**依赖声明（PR 必读）**：本补丁集**需搭配 longctx-proxy（skydive 档）才能发挥全部效果**——UIA 控件卡（`/desk/card`）、任务账本、`done` 的 UIA 回读、定位画框（`/desk/draw`）、WS 长连接（8084）都由 longctx 提供。**不搭配 longctx 时补丁自动退回旧行为**（无 uiControls → 模型只能猜坐标、无回读/账本），即"能跑但达不到本文效果"。纯 app 侧补丁（1–4、9、10①–⑤、11、12）单独可用。
**搭配效果与速度（实测，2026-12-22）**：云 qwen4-max 画板机器人 26 步 157.19 s 437,084 tok；**本机 16K 小模型 nocvec 同任务 21 步 80.94 s 68,717 tok（约 1/2 时间、1/6 token）**；WPS 写 100 字文章 2 批 31.0 s；早期 deepseek-flash 基线对照：计算器 23×47 原版 7 步 15.54 s → 搭配后 7.38–7.60 s，记事本 hello world 原版 4 步 23.17 s → 4.84 s。

> **English TL;DR (for upstream PR).** A 12-patch set for Open Skydive 0.6.3 that makes desktop control reliable with both cloud and *local* VLMs behind an OpenAI-compatible proxy (longctx): 1920×1080 screenshots; streamed multi-action batching; halved input settle delays; a persistent WebSocket transport; a same-model risk-guardrail second path that hard-blocks only send/pay/delete; UIA control cards with stable ids so the planner clicks by id instead of guessing pixels; programmatic UIA read-back verification of `done` plus a locator fallback; tolerance for a duplicated `y` end-key in `drag`; a universal seven-clause operating discipline (confirm state before relying on it, visually confirm stateless toggles, read back effects and undo mismatches, reuse known coordinates, re-read state after switching, trust the status-bar entry, commit pending shapes by clicking empty canvas — never Esc); bounded 429 quota backoff; and one bounded retry for swallowed tool-tile clicks. Verified end-to-end: cloud qwen4-max draws a stick-figure robot in Paint (26 steps / 157 s) and a local 16 K-context qwen4-35B-A3B IQ3_S does the same (21 steps / 81 s) and writes a ~100-character Chinese article into WPS Writer (31 s), with UIA read-back confirming the typed text. All patches are idempotent, marker-guarded, and ship with offline regressions (18 + 13 + 3 cases) and byte-exact replay from pristine 0.6.3 sources.

目标安装目录：`D:\Open Skydive\resources\app`
一键重打/检查脚本：本目录 `repatch_open_skydive.py`（`--check` 只检查；不带参数 = 打补丁）
双击版本：`repatch_open_skydive.bat`（纯 ASCII，`python -I -X utf8 repatch_open_skydive.py %*`）

## 〇、测试结果总表（2026-12-22，审批=每次询问+驱动自动批准）

| 轮次 | 模型 | 任务 | 结果 | 步/时/token |
|---|---|---|---|---|
| run1 | 云 qwen4-max(思考开) | 画板机器人 | 失败：思考吃光 1400 预算 | 8 步 62.36 s 26,492 |
| run2/3 | 云 qwen4-max(思考关) | 画板机器人 | 失败：drag 重复 y 键 | 3 步 90.33 s 28,247 / 3 步 24.53 s 31,599 |
| run4 | 云 qwen4-max | 画板机器人 | 成功但 2 处画错（多余竖矩形/断脖） | 22 步 110.35 s 288,843 |
| run5 | 云 qwen4-max | 画板机器人 | 失败：前台焦点 paused 循环 | 0 步 59.48 s |
| run6 | 云 qwen4-max | 画板机器人 | 失败：百炼 429 配额 | 0 步 6.01 s |
| run7 | 云 qwen4-max | 画板机器人 | **成功且无画错**（四条款） | 25 步 161.36 s 434,337 |
| run8 | 云 qwen4-max | 画板机器人 | 失败：工具点击被吞→重复闸 | 16 步 83.17 s 220,062 |
| run9 | 云 qwen4-max | 画板机器人 | 失败：同上+取证翻案 | 6 步 62.07 s 114,215 |
| run10 | 云 qwen4-max | 画板机器人 | 失败：esc 误删待定形状 | 13 步 93.37 s 194,383 |
| run11 | 云 qwen4-max | 画板机器人 | 失败：同上 | 10 步 69.28 s 153,368 |
| run12 | 云 qwen4-max | 画板机器人 | **成功**（七条款+补丁12） | 26 步 157.19 s 437,084 |
| local1 | 本机 8080 nocvec | 画板机器人 | **成功一次通过** | 21 步 80.94 s 68,717 |
| wps1 | 本机 8080 nocvec | WPS 写李白文 100 字 | **成功**（95 字，少 5=模型计数误差） | 2 批 31.0 s |

## 一、45 个补丁（12 通用 + 33 本机专用；15 个文件）

| # | 文件 | 补丁名 | 改动 | 来源 |
|---|---|---|---|---|
| 1 | `src/viewport.mjs` | viewport 1920 | 截图缩放上限 `1440/960` → `1920/1080`（坐标千分比对应全屏） | 早期适配 |
| 2 | `src/session.mjs` | session 流式批量 | `oneInteraction()` 批量：click/drag 族、同种 scroll 串、同种 key 串（遇 enter/return/alt+enter/primary+enter/shift+enter 截断）≤8 个同响应按序执行；每个动作仍各自走审批与安全闸 | 5.2.6 流式批量 |
| 3 | `desktop/vision.mjs` | vision 多动作一批 prompt | 主提示词：默认一次一个 interaction；同一屏可见、互不影响的多步动作可放进同一 `{"actions":[...]}` 一次输出；依赖新画面就停 | 5.2.6 流式批量 |
| 4 | `desktop/main.mjs` | main 输入后 settle 延时减半 | `perform()` 固定延时：click/move/rightClick 220→100 ms、type 260→120 ms、scroll 240→100 ms、焦点切换追加 280→140 ms | 5.2.6 harness |
| 5 | `desktop/chat-vision.mjs` | chat-vision WS 长连接传输层（`repatch_01_ws_hub.json`） | 新增 `wsHubFetch()`：环境变量 `SKYDIVE_WS_HUB`（如 `ws://127.0.0.1:8084/desk`）时保持**一条**持久 WebSocket 到 longctx 的 `proxy/desk_hub.py`，按 request id 多路复用（流式 Response/ReadableStream、abort→cancel；请求里带 `X-Desk-*` 控制头随 req 转发给 longctx）；不设环境变量退回原 fetch | 5.2.7 第一步 |
| 6 | `desktop/chat-vision.mjs` | chat-vision 核对路（`repatch_02_verify_path.json`） | **开几路由 Open Skydive 自己定**（5.2.7b：goal 连接词/修订/≥40 字判复杂，env `SKYDIVE_DESK_VERIFY=on|off|auto` 可强制；主路请求头 `X-Desk-Paths: 1|2`、核对请求头 `X-Desk-Role: verify`，longctx 只记录不判）；**5.2.7y 起第二路只当风险护栏（硬拦）**：主路解析完动作后，同 `transport` 再发一路 deepseek-flash 风险判断（同模型、max_tokens 240、非流式、thinking disabled、看原始截图 + goal + 最近 3 步 + `proposedActions` 拟执行动作），只回 `{"allow":true|false,"reason":"…"}`；**仅当拟执行动作是发送消息/邮件/发帖、付款/购买/转账、删除/永久清除数据时 `allow=false` → 整批直接拦下并抛错 `风险护栏已拦下：<原因>`（零动作放行、不重规划）；其它修改与操作动作一律 `allow=true` 放行**；不做定位比对、不判 done、不挂 review；核对失败/超时 fail-open | 5.2.7y 风险护栏硬拦（2026-12-22） |
| 7 | `desktop/chat-vision.mjs` | 主路 UI 卡带 id/框 + 按 id 解析 target（`repatch_03_card_ids.json`） | env `SKYDIVE_UI_CARD_URL`（启动器设 `http://127.0.0.1:8082/desk/card`）时，主路规划前从 longctx 取 UIA 卡（`{id,name,role,x,y,w,h}`，id=`u1..uN`），写进请求 user JSON 的 `uiControls` 并在系统提示要求优先返回 `{"name":"click","target":"u7"}`；应用本地把 target id 解析成控件中心 x,y（`parseResult` 第三参用 `uiCardMap`；流式候选也带同一映射）；取卡失败/不设 env 退回旧行为 | 5.2.7z（2026-12-22） |
| 8 | `desktop/chat-vision.mjs` | 结果 UIA 回读校验 + 定位工具（`repatch_04_readback_locate.json`） | 主路报 `done` 时先做程序化校验：① 最近一次 `type` 文本必须出现在某个 Document/Edit 控件的 `value` 里；② goal 形如「计算 A 乘/加/减/除以 B…」时，卡片里 `显示为 X` 必须等于按计算器顺序算出的结果；不过 → 带 `validationFeedback` 重规划一次，再不过抛 `结果校验未通过：…`。若 `done` 是 paused/无法找到/未找到 等：调定位模型（同模型，看原图）拿 ≤4 个 `{label,x,y,w,h,confidence}` 候选 → POST `/desk/draw` 把候选框画到截图上 → 候选作为 `uiControls`（`l1..`，role Locate）+ `locatorNote` + 标注图再请主模型按 target id 选一次 | 5.2.7z2（2026-12-22） |
| 9 | `src/actions.mjs` + `desktop/action-stream.mjs` | drag 终点键容错（`repatch_05_drag_y2.json`） | qwen4-max（非思考）把 drag 终点写成重复的 `"y"` 键（应为 `y2`），JSON.parse 丢键后 `number(undefined)` 抛「动作坐标或数值超出范围」。新增 `fixDragEndKey()`：把紧跟 `"x2":<数>,` 之后的 `"y":` 改回 `"y2":`，在 `parseResult` 与流式 `candidates` 两处解析前应用；格式正确的 x2/y2 不命中 | 5.2.7z3（2026-12-22） |
| 10 | `desktop/vision.mjs` + `desktop/chat-vision.mjs` | 通用操作纪律七条款 + UI 卡 on 语义（`repatch_06_draw_discipline.json`） | 任何 app/界面：①依赖模式/工具/页签/勾选前先读状态（on:true/value 优先）②无选中状态的按钮点击后必须在新截图确认高亮/按下才执行依赖它的下一步③每个输入动作后回读对照 note/expectedEffect，不符先 primary+z/纠正④接触/对齐已有元素复用卡片框或自己先前坐标、下一帧核连接⑤工具/模式点击后回读新截图/状态栏确认新激活工具再规划下一次点击⑥激活工具以 uiControls 状态栏条目为准、失效换孪生控件或适配当前工具⑦换工具前点画布空白提交待定形状、**禁 esc**（Paint 里 esc 删除待定形状）。chat-vision 的 DESK_CARD_SYS 补 on:true 语义 | 5.2.7z4/z6/z7/z9（2026-12-22） |
| 11 | `desktop/action-stream.mjs` | 429 配额退避重试（`repatch_07_quota_retry.json`） | `requestPlan` 遇 429 且未发出动作时退避重试同请求 ≤2 次（`SKYDIVE_QUOTA_RETRY_MS`×次数，默认 20/40 s）；持续 429 有界 3 次后原样返回 res | 5.2.7z5（2026-12-22） |
| 12 | `src/session.mjs` + `desktop/chat-vision.mjs` | 工具类点击一次重试豁免（`repatch_08_tool_retry.json`） | Paint/WinUI 工具 tiles 会吞掉选择点击（待定形状消耗）；重复闸对工具类控件（Button/ListItem/RadioButton）同点点击放行一次重试（第三次仍拦）；uiCardMap 带 name/role 供判定；其余重复照旧拦 | 5.2.7z9（2026-12-22） |
| 13 | `desktop/main.mjs` | valen 决策模型随 app 启停（`repatch_09_valen_autostart.json`，**本机专用、未进 PR**） | `whenReady` 时若 `.env` 的 `VALEN_API_URL` 指向回环地址且端口未监听 → spawn `D:\OpenSkydive_dl\valen-venv\Scripts\python.exe -m valen_sdk.cli serve --model D:/OpenSkydive_dl/valen-models/0.8B-fp32 --model-name <VALEN_MODEL> --port <port> --threads 16`（windowsHide）；`will-quit` 用 `taskkill /PID <pid> /T /F` 杀整棵进程树（venv python 再起 base python 子进程）。`SKYDIVE_VALEN_AUTOSTART=0` 可关，`SKYDIVE_VALEN_PYTHON`/`SKYDIVE_VALEN_MODEL_DIR`/`SKYDIVE_VALEN_THREADS` 可覆盖 | 5.2.7z10（2026-12-23） |
| 14 | `desktop/native-route.mjs` | 固定双脑 + 固定 chat 通道（`repatch_10_force_dual.json`，**本机专用、未进 PR**） | `executionSettings`：`modelSlot = vision ? 'chat' : 'primary'`（无视界面选择，固定 longctx 8082 通道）；`dual = native && !dryRun`（无视 options.brain，恒双脑） | 5.2.7z11（2026-12-23） |
| 15 | `desktop/dual-brain.mjs` | 决策超时 1700/2200 → 16000 ms（`repatch_11_decision_timeout.json`，**本机专用**） | `createDecider` 默认 timeout 1700→16000；`decideSpeech` final/stream 2200/1700→16000；`locateTarget` 2200→16000（本地 Valen 1080p 决策 ~11 s） | 5.2.7z11（2026-12-23） |
| 16 | `ui/app.mjs` | 简化界面（`repatch_12_simple_ui.json`，**本机专用**） | 隐藏顶部「连接模型」链接；无模型标题显示 `longctx · 8082`（原「本地模式」）；启动总是打开一键开始页（`compact`，不再走 welcome 四卡页） | 5.2.7z12（2026-12-23） |
| 17 | `desktop/dual-brain.mjs` + `desktop/decision-provider.mjs` | Valen 只做语音文字判定（`repatch_13_valen_voice_only.json`，**本机专用**） | `createDecider` 只放行三问语音分类（`addressed_to_agent` / `intent_complete` / `speech_route`），其它任何决策（target / selection / step_done / needs_replan / risk）立即返回 `[]` → 调用方走 planner 复核回退；`buildDeciders` 把 `goalVerifier`/`fastGoalVerifier` 置空（Valen 不再做目标/步骤复核） | 5.2.7z13（2026-12-23） |
| 18 | `desktop/main.mjs` | decisions 适配器随 app 启停（`repatch_14_decision_adapter_autostart.json`，**本机专用**） | `whenReady` 时若 `DECISION_BASE_URL` 指向回环地址且端口未监听 → spawn `valen-venv\python.exe -I -X utf8 open-skydive-mods\tools\decision_adapter.py <port>`（env `DECISION_BACKEND=systemone`）；`will-quit` 用 `taskkill /PID <pid> /T /F` 关掉。`SKYDIVE_DECISION_AUTOSTART=0` 可关，`SKYDIVE_DECISION_ADAPTER` 可换路径 | 5.2.7z14（2026-12-23） |
| 19 | `desktop/main.mjs` + `desktop/dual-brain.mjs` | 决策模型不管风险（`repatch_15_no_decision_risk.json`，**本机专用**） | `assessAction` 不再调 `checkRisk(fastDecider, …)`（risk 只在安全底线 blocked 时 needs_review，否则 undefined → 普通人工确认，不再弹「Decisions · 风险待确认」）；`decisionReviewer.preparedRisk` 的预投风险票改成 `risk: null` | 5.2.7z15（2026-12-23） |
| 20 | `desktop/native-route.mjs` + `src/safety-floor.mjs` + `ui/app.mjs` + `ui/launch.mjs` | 双脑 Turbo 全自动（`repatch_16_dual_turbo.json`，**本机专用**） | `canTurbo = canSmart`（不再看 dual）；`evaluateApproval` turbo 分支：`canTurboBrain = single || dual`、双脑 click ok=true → 其余动作全自动；安全底线 `assessSafetyFloor` 及 `allowTurboSend`（双脑保持 false）不动 → 删除/付款/发消息/提交/高风险词仍弹人工确认；UI 去掉 dual→smart 强制改值并允许选 Turbo | 5.2.7z16（2026-12-23） |
| 21 | `desktop/main.mjs` | decision 走 longctx（`repatch_17_decision_longctx.json`，**本机专用**） | `ensureDecisionAdapter` 遇 8082（longctx 本体）直接 return，不再往 8082 起适配器；`.env` 的 `DECISION_BASE_URL` 改为 `http://127.0.0.1:8082`（longctx 3.67-dev 的 `/v1/decisions` 负责转百炼 SystemOne） | 5.2.7z17（2026-12-23） |
| 22 | `ui/app.mjs` + `ui/launch.mjs` | 界面标签显示 longctx（`repatch_18_longctx_label.json`，**本机专用**） | 「输入方式」/启动页/面板标题里 chat 槽显示 `longctx · <模型>` 而不是 `本地 · <模型>`（功能不变，仍是 127.0.0.1:8082） | 5.2.7z18（2026-12-23） |
| 23 | `desktop/main.mjs` | 语音只在整句（final）时过决策模型（`repatch_19_voice_final_only.json`，**本机专用**） | `classify()` 里 `if (!final) return 'unknown'`：ASR 半句（partial）不再送决策模型、也不再让 VoiceFlow 提前开始执行；只有 ASR 端点（整句 final）才过决策三问（addressed_to_agent / intent_complete / speech_route） | 5.2.7z19（2026-12-23） |
| 24 | `desktop/duplex.mjs` | 语音整句按普通任务提交（`repatch_20_voice_final_submit.json`，**本机专用**） | `commit()`：flow 未 started（只整句分类时逐句执行流永远不启动）→ `flow.cancel()`、`turn.flow = undefined`、直接 `submit(revised)`，不再走 `flow.finish()`（原逻辑对未启动的 flow 做焦点校验失败会 `stop()` 报「指令已更改，请核对已执行的步骤」，整句反而不提交） | 5.2.7z20（2026-12-23） |
| 25 | `desktop/dual-brain.mjs` | 语音第二批：addressed 不达标但非 background 的整句放行 + 双脑视觉复核只作参考（`repatch_21_voice_addressed_tolerant.json`，**本机专用**） | `routeSpeech()`：不是 `background`、`complete=ready` 且有 route 就放行（原逻辑从第 2 句起要求 `addressed===addressed`≥0.73，而决策模型对直接命令的 addressed 只给 0.55–0.71 → 永远 unknown 不发送）；`decisionReviewer.review()` 的视觉回退 `startReview()` 改 try/catch（「两次定位不一致，已取消点击」不再取消主路点击） | 5.2.7z21（2026-12-23） |
| 26 | `desktop/main.mjs` | 退出溯源日志（`repatch_22_exit_trace.json`，**本机专用**） | 新增 `traceExit(what)`：把 `userData\exit-trace.log` 追加一行时间+调用栈；挂在 `exitControl()` / `escapeSession()` / `exitDesktopForDisplay()` / `control.fault` / `suspendCaptureAndBridge()` / display 事件监听 / renderer 发来 `configure(desktop:false)` | 5.2.7z22（2026-12-23） |
| 27 | `desktop/duplex.mjs` | 无声起拍不暂停任务（`repatch_23_quiet_onset.json`，**本机专用**） | `SpeechTurns.expire()`：3 s 看门狗触发时若 `this.acoustic && !this.current`（只有能量起拍、没有任何转写文字）→ `takeGuard()` + `release()` + `discardSegment=true` 直接返回，不再走 `reset()` 的 `guard.active() → takeover()`（那就是面板上「正在听你的新指令」暂停任务）。有文字起拍的路径不变 | 5.2.7z23（2026-12-23） |
| 28 | `desktop/main.mjs` | 计划复检 unknown 按 keep（`repatch_24_revalidate_keep.json`，**本机专用**） | `revalidatePlan` 的 `review`：`checkReplan(fastDecider,…)` 只把明确的 `replan` 当过期，其余（含补丁 13 只答语音后永远 `unknown`）当 `keep` → 不再 `StalePlan('revalidation')` 反复重规划到「界面持续变化，请等画面稳定后重试」 | 5.2.7z24（2026-12-23） |
| 29 | `desktop/main.mjs` | 焦点溯源（`repatch_25_focus_trace.json`，**本机专用**） | `focusToken()` 包一层：control 存在且 token 变化时追加 `userDataocus-trace.log`（时间、token、isFocused、control.target、driver.foreground）——查「目标窗口已切换，请确认后继续」/「目标窗口已移动到…」时是哪个窗口在变 | 5.2.7z25（2026-12-23） |
| 30 | `desktop/chat-vision.mjs` | 「模型没有完成响应」溯源（`repatch_26_model_error_trace.json`，**本机专用**） | 两处 `throw Error('模型没有完成响应')` 前把 `finish_reason` / `refusal` / `usage` / 内容是否空 / `retriedLength` / `maxTokens` / 原始响应前 600 字追加到 `D:/OpenSkydive_dl/model-error.log` | 5.2.7z26（2026-12-23） |
| 31 | `ui/index.html` | 简化启动页（`repatch_27_simple_launch.json`，**本机专用**） | 注入 `<style>`：隐藏 `#launchSettings`（更多设置）/`#launchBack`/`#launchOptions`（单脑双脑/预定位/AX）/`#launchGuideRow`（只标注）/`#launchPractice`/`#launchDisclosure`/`#launchPolicyHint`/`#quickCommand`/`#launchDisplayRow`/`#launchRegionRow` —— 启动页只剩 模型 · 审批档位 · 「允许截图并开启桌面控制」 | 5.2.7z27（2026-12-23） |
| 32 | `ui/launch.mjs` | 默认审批档位 Turbo（`repatch_28_turbo_default.json`，**本机专用**） | `preferredAskPolicy()` 固定返回 `'turbo'` → 每次启动默认 Turbo（安全底线仍会为删除/付款/发消息弹确认） | 5.2.7z28（2026-12-23） |
| 33 | `ui/index.html` | 去掉连接 API Key 入口（`repatch_29_no_api_key_entry.json`，**本机专用**） | 简化启动页 `<style>` 追加隐藏 `#modelHelp`（模型连接表单）`#connectionActions`/`#connectionError`/`#launchApiKey`/`#launchCodex`/`#launchLocal`/`#launchCustom`/`#launchCredentials`/`#launchCustomPanel`/`#launchLocalPanel`/`#launchCodexPanel`/`#launchSwitchConnection` | 5.2.7z28（2026-12-23） |
| 34 | `desktop/chat-vision.mjs` | 本地模型超时 45s→180s（`repatch_30_local_timeout.json`，**本机专用**） | `AbortSignal.timeout(45000)` → `180000`，提示改「模型 180 秒内没有响应」（本地 qwen4 thinking 回复常 30–90 s） | 5.2.7z29（2026-12-23） |
| 35 | `desktop/action-stream.mjs` | 流式解析失败 dump（`repatch_31_stream_error_trace.json`，**本机专用**） | `invalid()` 时把已收到的流文本尾部 3000 字写 `D:/OpenSkydive_dl/stream-error.log` | 5.2.7z30（2026-12-23） |
| 36 | `desktop/action-stream.mjs` | 流式放行重复按键（`repatch_32_repeat_key_ok.json`，**本机专用**） | 重复输入防歧义闸加 `&& candidate.name !== 'key'`：undo(primary+z)/方向键/redo 允许在同一回复里重复，只拦重复 click/type/drag（session 层另有危险键/连续重复防护） | 5.2.7z31（2026-12-23） |
| 37 | `desktop/action-stream.mjs` | 信封容忍 prose/tool_call（`repatch_33_envelope_tolerant.json`，**本机专用**） | openPlain 允许 JSON 前有不含反引号的 prose；openFenced 允许 prose+代码围栏；closePlain/closeFenced 允许尾部 tool_call 闭合标签。信封内部仍严格 | 5.2.7z32（2026-12-23） |
| 38 | `desktop/native-route.mjs` + `ui/launch.mjs` | 回到单脑默认（`repatch_34_single_brain.json`，**本机专用**） | 撤销补丁 10 的强制双脑：`dual = native && !dryRun && options.brain === 'dual'`；`preferredBrain()` 固定返回 `'single'` → 启动即单脑，决策模型不参与；双脑仅剩设置里手动选（本机 GUI 已隐藏该入口） | 5.2.7z33（2026-12-23） |
| 39 | `src/actions.mjs` | 绘制笔画不再误判重复（`repatch_35_draw_signature.json`，**本机专用**） | `describe(draw)` 带点数+首尾坐标（如「绘制 17点 (400,550)→(400,550)」）；session 重复动作闸/批次签名按 describe 比较，此前所有 draw 都叫「绘制」，画鹈鹕第 2 笔就报「检测到连续重复的动作」→ 面板反复重规划/跳动 | 5.2.7z34（2026-12-23） |
| 40 | `desktop/main.mjs` + `ui/index.html` + `ui/launch.mjs` | GUI 保存当前模型（`repatch_36_model_ui.json`，**本机专用**） | 启动页「当前模型」输入框 +「保存模型」按钮（无 API Key 入口）；IPC `saveModel` 校验模型 ID 后写 `resources/app/.env` 的 `CHAT_MODEL=`，同步内存 config/deciders 并刷新 capabilities；下次启动仍生效 | 5.2.7z35（2026-12-23） |
| 41–42 | `desktop/action-stream.mjs` + `src/actions.mjs` | 流式容忍裸动作/超 8 动作（`repatch_37_stream_tolerant.json`，**本机专用**） | 模型输出单个 `{"name":...}` 缺 `actions` 外壳 → notify 一次并在末尾补壳；一次输出 9+ 动作 → 流式只执行前 8、末尾归一化到 8，不再抛「模型流式响应无效」 | 5.2.7z36（2026-12-23） |
| 43–44 | `src/actions.mjs` + `desktop/action-stream.mjs` | 忽略元数据伪动作（`repatch_38_metadata_action.json`，**本机专用**） | 模型把 `{"name":"note","expectedEffect":...}` 塞进 actions 数组 → 旧代码报「未知的动作类型」；现在 `note/reason/commentary/thought` 且无动作字段的对象在流式和最终校验中都丢弃 | 5.2.7z37（2026-12-23） |
| 45 | `src/actions.mjs` | 最终校验剥掉 JSON 前推理文字（`repatch_39_json_prose_strip.json`，**本机专用**） | 流式层容忍 JSON 前 prose，但最终 `parseResult` 仍对整段文字 JSON.parse → 模型先写「I'll draw a pelican...」再给 actions 时报「模型没有返回有效的 JSON 动作」；现在抽取含 `actions`/`name` 的 JSON 对象再解析 | 5.2.7z38（2026-12-23） |
| 46 | `desktop/chat-vision.mjs` | 画布精确校验：笔画不得出 Paint 画布（`repatch_40_canvas_guard.json`，**本机专用**） | 从 UIA 卡「在画布上使用 … 工具」Group 的 x/y/w/h 得画布矩形（0..1000，±8‰ 容差）；`draw.points`、`drag`/`arrow` 起终点越界时流式预览直接丢弃、最终方案带 `validationFeedback` 重规划一次，再越界抛「画布区域校验未通过」；非 Paint 界面 fail-open，工具栏 click 不受影响 | 5.2.7z39（2026-12-23） |
| 47–48 | `desktop/chat-vision.mjs` + `src/actions.mjs` | 画布局部坐标系（`repatch_41_canvas_space.json`，**本机专用**） | 不再只靠绝对截图坐标画画：system 追加 `DESK_CANVAS_SYS`、user JSON 带 `drawingArea{x,y,w,h}`，模型在 `draw`/`drag`/`arrow` 上加 `"space":"canvas"` 即可用画布自己的 0..1000 网格（(0,0)=画布左上、(1000,1000)=右下）；`deskCanvasToScreen()` 在流式候选和最终方案两处把局部坐标映射成截图坐标，局部笔画**不可能**越界（越界闸仍管截图坐标的笔画）；`src/actions.mjs` 的 `action()` 保留该标记 | 5.2.7z40（2026-12-23） |
| 49–51 | `desktop/chat-vision.mjs` + `desktop/action-stream.mjs` + `src/actions.mjs` | 直启取卡 + 未知动作名容错（`repatch_42_action_alias.json`，**本机专用**） | ① `SKYDIVE_UI_CARD_URL` 未设（.env 不会被 loadConfig 写进 process.env，直接双击 exe 启动时必现）→ 由 loopback chat 地址推导 `<origin>/desk/card`，id 卡/画布闸/回读重新生效；② 未知动作名不再直接把任务打死：`ellipse/circle/oval`、`rectangle/rect/box`、`line/curve/polyline/stroke/arc`、`dot/point`、`undo/redo` 归一到 draw/key；③ 流式与最终解析失败把模型原文追加到 `D:/OpenSkydive_dl/stream-error.log`（`action-error` / `final-parse-error`） | 5.2.7z41（2026-12-23） |
| 52 | `desktop/chat-vision.mjs` | DeepSeek 主路关思考 + 截断重试上限 8192（`repatch_43_deepseek_nothink.json`，**本机专用**） | 切到 `deepseek-v4.1-flash-1214` 后画老头第 5 步：`reasoning_effort=low` 把 1400/2800 的 max_tokens 全烧在 reasoning 上（finish=length、text_tokens=0）→ 报「模型没有完成响应」、任务停在「只打开了画板」。改为 `reasoning_effort: "none"`（百炼与 api.deepseek.com 均实测接受，0.4–0.5 s 出正文）；两处截断重试上限 3200→8192 兜底 | 5.2.7z42（2026-12-23） |
| 53 | `desktop/chat-vision.mjs` | DeepSeek 思考预算：主路 max_tokens 8192、截断重试到 16384（`repatch_44_deepseek_budget.json`，**本机专用**） | 思考模型的 reasoning 记在 max_tokens 内，固定 1400 留不出正文空间（实测 high 档同一步 reasoning 5081 tok、43.7 s）。主路 deepseek（非核对路）max_tokens 1400→8192，截断重试上限 8192→16384；思考等级由 longctx 统一档位（3.68-dev 起 skydive 也受管，当前 `thinking.json`=high） | 5.2.7z43（2026-12-23） |
| 54 | `desktop/chat-vision.mjs` | 思考数量交还 longctx（`repatch_45_thinking_handoff.json`，**本机专用**） | 撤销补丁 53 的 `deepseek ? 8192`：Open Skydive 不再按模型猜思考预算，主路统一 `max_tokens: shortReview ? 192 : 1400`；思考等级由 longctx 统一档位管，思考数量由 longctx 路由行的「思考上限」（max_think，用户自填，0=不改；3.70-dev 起云端路由也生效，不再有任何档位预设表）。longctx 不在或档位=跟随客户端时才用 1400（客户端 `reasoning_effort:none` 仍由补丁 52 兜底） | 5.2.7z44（2026-12-23） |
| 55 | `desktop/vision.mjs` | 画图纪律：禁止清空整张画布、错了只 `primary+z` 一步、已激活工具不重复点（`repatch_46_draw_no_clear.json`，**本机专用**） | qwen3.8-flash（09:45 轮）画了头/脸/眼眶后反复点铅笔工具，被重复点击闸拦下（validationFeedback）后发 `primary+a`+`delete` 清空整张画布重画。新增 prompt 条款：NEVER clear/delete/reset the whole canvas（禁 primary+a+delete、禁全选删除、禁从头重画），错了只 undo 一步；uiControls 状态栏已显示激活的工具（`在画布上使用 X 工具`/`on:true`）直接用，不再点一次确认 | 5.2.7z45（2026-12-23） |
| 56–57 | `desktop/main.mjs` + `desktop/control.mjs` | 面板固定：任务中窗口不再变高变矮、不再躲让移动（`repatch_47_panel_fixed.json`，**本机专用**） | 浮动面板原来每次状态文字变化都由渲染层 `call('layout', h)` 触发 `win.setBounds(height)`（实测 171↔200↔215 来回跳），且 `dodgePanelFor` 会在目标被面板挡住时移动面板——屏幕上的面板区域一抖，规划器拿到的坐标就跟着晃。现在 `PANEL_FIXED_HEIGHT = 245` 固定 510×245、layout 分支直接 break、`dodgePanelFor()` 立即 return（`movePanel` 动作同样失效） | 5.2.7z46（2026-12-23） |
| 58 | `desktop/vision.mjs` | 画图用真笔：`draw`/`mark`/`arrow`/`clear` 只是屏幕标注，Paint 里必须用 `drag`（`repatch_48_paint_with_drag.json`，**本机专用**） | qwen3.8-flash 用 `draw`（多点多段折线）「画」老头：`draw` 属 `visibleOnly`，只在 Open Skydive 的透明标注层上画线，不是真实鼠标/键盘输入，Paint 画布始终空白（用户看到：鼠标没动、图一直在变）。新增 prompt 条款：`draw/mark/arrow/clear` 只做标注、不是真输入，不拿来画内容；实际画图先确认画笔/形状工具激活，然后发 `drag {x,y,x2,y2}` 逐段画，或选形状工具拖出包围盒，下一帧核实笔画 | 5.2.7z47（2026-12-23） |
| 59 | `desktop/action-stream.mjs` | 信封容忍 `actions` 之后的顶层字段 `note`/`expectedEffect`（`repatch_49_envelope_trailing.json`，**本机专用**） | qwen3.8-flash 发 `{"actions":[drag…],"note":"…","expectedEffect":"…"}`——JSON 合法，但流式解析器收尾只认 `]}`，被判「模型流式响应无效」（拖拽其实已流式执行完）。`closePlain`/`closeFenced` 放宽为 `]` 后允许 `,任意内容}`，最终 JSON.parse 照常；离线实测同形状响应接受 2 个 drag | 5.2.7z48（2026-12-23） |
| 60 | `src/actions.mjs` | 带 `text` 的 note/reason 说明对象也当元数据丢弃（`repatch_50_note_text_metadata.json`，**本机专用**） | qwen3.8-flash 在 actions 数组里塞 `{"name":"note","text":"老头面部已加眉毛和嘴…"}`：旧 `isMetadataAction` 把 `text` 当动作字段，于是没过滤掉，`action()` 报「未知的动作类型」（`stream-error.log` `action-error raw=…` 实锤）。改为 `isMetadataAction` 检查 payload 时忽略 `text`（`note`+`text` 丢弃；`note`+`x` 等仍按动作报错） | 5.2.7z49（2026-12-23） |

补丁 5–8、10、12 涉及 `desktop/chat-vision.mjs`，靠 marker 识别是否已打；`repatch_open_skydive.py` 自动读取本目录所有 `repatch_*.json` 并按文件名排序（`repatch_01_ws_hub` → `02_verify_path` → `03_card_ids` → `04_readback_locate` → `05_drag_y2` → `06_draw_discipline` → `07_quota_retry` → `08_tool_retry`，必须按这个顺序）。补丁 1–4 定义在 `repatch_open_skydive.py` 的 `PATCHES`。共 60 项、16 个文件（viewport/session/vision/main/chat-vision/actions/action-stream/native-route/dual-brain/decision-provider/safety-floor/ui-app/ui-launch/duplex/ui-index-html/control）；补丁 13–60 仅本机专用（本机路径写死，未进 PR #215），其余 12 项是 PR 内容。

## 二、目录

- `repatch_open_skydive.py` / `.bat` —— 幂等检查/重打（未匹配到预期原文会报 FAIL 不动文件；打之前备份为 `<file>.bak-YYYYMMDD`，已有不覆盖）
- `repatch_01_ws_hub.json` … `repatch_08_tool_retry.json` —— 补丁 5–12 的替换表（marker + repls）；`repatch_09_valen_autostart.json` … `repatch_13_valen_voice_only.json` / `repatch_14_decision_adapter_autostart.json` / `repatch_15_no_decision_risk.json` / `repatch_16_dual_turbo.json` / `repatch_17_decision_longctx.json` / `repatch_18_longctx_label.json` / `repatch_19_voice_final_only.json` / `repatch_20_voice_final_submit.json` / `repatch_21_voice_addressed_tolerant.json` / `repatch_22_exit_trace.json` / `repatch_23_quiet_onset.json` / `repatch_24_revalidate_keep.json` / `repatch_25_focus_trace.json` / `repatch_26_model_error_trace.json` / `repatch_27_simple_launch.json` / `repatch_28_turbo_default.json` / `repatch_29_no_api_key_entry.json` / `repatch_30_local_timeout.json` / `repatch_31_stream_error_trace.json` / `repatch_32_repeat_key_ok.json` / `repatch_33_envelope_tolerant.json` / `repatch_34_single_brain.json` / `repatch_35_draw_signature.json` / `repatch_36_model_ui.json` / `repatch_37_stream_tolerant.json` / `repatch_38_metadata_action.json` / `repatch_39_json_prose_strip.json` / `repatch_40_canvas_guard.json` / `repatch_41_canvas_space.json` / `repatch_42_action_alias.json` / `repatch_43_deepseek_nothink.json` / `repatch_44_deepseek_budget.json` / `repatch_45_thinking_handoff.json` / `repatch_46_draw_no_clear.json` / `repatch_47_panel_fixed.json` / `repatch_48_paint_with_drag.json` / `repatch_49_envelope_trailing.json` / `repatch_50_note_text_metadata.json` —— 补丁 13–60（本机专用）
- `verify_path_test.mjs` —— 核对路离线回归（假 transport，直接 import 现网 `chat-vision.mjs`）；`node verify_path_test.mjs` → 18 passed
- `readback_locate_test.mjs` —— 回读校验 + 定位工具离线回归（本地假卡/画框服务 + 假 transport）；`node readback_locate_test.mjs` → 13 passed
- `retry429_test.mjs` —— 429 退避重试离线回归；`node retry429_test.mjs` → 3 passed
- `canvas_guard_test.mjs` —— 画布精确校验离线回归（Paint 卡换算、draw/drag/arrow 越界、流式丢弃、一次重规划、两次抛错、非 Paint fail-open）；`node canvas_guard_test.mjs` → 22 passed（含 space=canvas 映射、drawingArea 注入、无声改行为）
- `alias_cardurl_test.mjs` —— 5.2.7z41 回归（未知动作名归一 ellipse/circle/rectangle/line/curve/undo、真未知仍报错、无 env 时从 chat 地址推导 /desk/card 并注入 id 卡+drawingArea、space=canvas 映射）；`node alias_cardurl_test.mjs` → 13 passed
- `originals-0.6.3/` —— Open Skydive 0.6.3 打补丁前的 15 个原文件（含补丁 56–57 新增的 control.mjs）
- `patched-0.6.3/` —— 打完 60 个补丁后的 16 个文件快照（2026-12-23 含补丁 13–60，与现网一致）
- `LICENSE` —— MIT-NC（MIT 正文 + 非商业附加条款）
- `tools/apply_verify_patch.py` —— 生成补丁 6 的 JSON 的原始脚本（provenance，一般不用跑）
- `tools/apply_card_patch.py` —— 生成补丁 7 的 JSON 的原始脚本（provenance）
- `tools/apply_readback_locate_patch.py` —— 生成补丁 8 的 JSON 的原始脚本（provenance）
- `tools/ws_hub_snippet.js` —— `wsHubFetch` 文本来源（provenance）
- `tools/launch_open_skydive.py` —— 当前用法的启动器副本：8084 没监听时先起 `proxy/desk_hub.py`，再带 `SKYDIVE_PROVIDER=chat / CHAT_BASE_URL=8082 / CHAT_MODEL / SKYDIVE_WS_HUB / SKYDIVE_TIMINGS=1 / SKYDIVE_UI_CARD_URL=http://127.0.0.1:8082/desk/card` 等环境变量起 `Open Skydive.exe --remote-debugging-port=9333`（用法：`python -I -X utf8 launch_open_skydive.py [模型名] [日志名]`；key 从 `~\mcp-longctx-lab\longctx-mcp\cherry-studio-mcp.json` 读，不写在本目录）
- `SHA256SUMS.txt` —— 本目录所有文件的 SHA-256

## 三、用法

```
python -I -X utf8 repatch_open_skydive.py --check            :: 只检查（现网 app：45 个 [OK] result: ALL OK）
python -I -X utf8 repatch_open_skydive.py                    :: 对默认安装目录打补丁
python -I -X utf8 repatch_open_skydive.py --check <app_dir>  :: 对指定目录检查
```

- 原始文件重打 45 补丁 = `patched-0.6.3/` 内容一致（行尾统一为 LF 时逐字节一致）；2026-12-23 加补丁 13–45 后 `--check` 45 项 OK。
- **回滚**：把 `originals-0.6.3/` 的 7 个文件按相对路径拷回 app 目录即可（app 目录里也留着 `*.bak-orig` / `.bak-pre-526*` / `.bak-pre-527*` / `.bak-pre-dragfix` / `.bak-pre-527z4/z5/z9` 等备份）。
- **Open Skydive 升级后**：先 `--check`；有 `[FAIL] 未匹配原文` 的项说明新版源码变了，需人工核对后改 JSON/PATCHES（脚本不会动文件）。升级会覆盖 resources/app 里的补丁，重打即可。

## 四、配套环境（longctx 侧）

- longctx-proxy 5.2.7 工作模式 = `skydive`（「流式 Open Skydive」，GUI 5.2.6 起有）：HTTP 代理 8082；`proxy/desk_hub.py` WS 中枢 8084（`python -I -X utf8 D:\Strata\longctx-proxy-2.9\proxy\desk_hub.py`）。
- 启动 Open Skydive 时环境变量：`SKYDIVE_PROVIDER=chat`、`CHAT_BASE_URL=http://127.0.0.1:8082/v1`、`CHAT_MODEL=deepseek-flash`、`CHAT_API_KEY=<key>`、`SKYDIVE_DUAL_DECIDER=planner`、`VALEN_DISABLED=1`、`SKYDIVE_TIMINGS=1`、可选 `SKYDIVE_WS_HUB=ws://127.0.0.1:8084/desk`、可选 `SKYDIVE_DESK_VERIFY=auto|on|off`（不设 = HTTP 直连 8082，仍可用但没有 WS 长连接/核对路）。
- 设置：单脑、速度=快速、边说边规划+逐句执行；界面卡片/任务账本由 longctx 在 skydive 档自动注入。
- 核对路开关在 Open Skydive 侧：环境变量 `SKYDIVE_DESK_VERIFY` = `auto`（默认，Open Skydive 按 goal 文本：含多子句连接词/分号、带修订、≥40 字 → 2 路，否则 1 路）/ `on` / `off`；longctx 不判复杂度，只在日志里记 `desk: paths=1|2 role=main|verify`（`X-Desk-*` 控制头不转发上游）。

## 五、2026-12-22 实测记录（Turbo 审批、deepseek-flash、longctx 5.2.7-dev）

| 任务 | 改动前 | 改动后 |
|---|---|---|
| 计算器 23×47（原版 7 步 15.54 s） | — | 流式补丁 11.08 s → Turbo 8.86 s → settle 减半 7.38–7.60 s；WS 传输 7.44 s；单路 7.69 s · 13,560 tok；5.2.7b 复测 `paths=1` 7.47 s · 13,335 tok |
| 记事本 hello world（原版 4 步 23.17 s） | — | 流式补丁 8.69 s → Turbo 6.15 s → settle 减半 4.84 s |
| 记事本「hello world → 回车 → second line」（复杂，Open Skydive 自己定 2 路） | — | 4 步 7.19 s · 17,678 tok（longctx 判定版）；5.2.7b 改 Open Skydive 判定后复测：2 步 5.70 s · 12,982 tok，3 主+3 核 6 请求（id 5/6、7/8、9/10）3/3 一致 |
| 计算器 23×47（强制 SKYDIVE_DESK_VERIFY=on 两路） | — | 7 步 10.28 s · 18,307 tok；第 3 步核对 target 偏离主路批量最近点 dy=57‰>50‰ → 重规划一次后通过（该轮为 longctx 判定版；5.2.7b 只改了判定方，判据/容差/流程未动） |

## 六、5.2.7w 核对路判据修正与同题复测（2026-12-22）

- 背景：首轮同题对照（§9.58）核对路 10 次判不一致全是误报（记事本编辑区主 (307,390) vs 核 (300,300)、计算器 C6 数字键核对选错键）。
- 修正（两侧）：
  - longctx `proxy/proxy.py`（备份 `proxy.py.bak-pre-527w`）：UIA 卡加 `w,h`（‰）；`X-Desk-Role: verify` 的核对请求也注入 `uiControls`，但用紧凑表 `[[name, role, x, y, w, h], ...]`（只留可点/可定位角色、去纯字形名、≤64 条，另加系统提示 `_UI_CARD_VERIFY_SYS`）；主路 `uiControls` 仍是原四键 `{name, role, x, y}` 不变。`test_v2_units.py` 1224 passed / 0 failed。
  - Open Skydive `desktop/chat-vision.mjs`（`repatch_02_verify_path.json` 重生成）：`DESK_VERIFY_SYS` 要求核对路优先抄 `uiControls` 控件中心的 x,y 并把 w,h 一并写进 `target`；`parseDeskVerdict` 接受 `target.w/h`；`deskVerifyJudge` 命中条件 = 原坐标容差（±60/±50‰）**或**控件框命中（|dx| ≤ w/2+12‰、|dy| ≤ h/2+12‰）。`verify_path_test.mjs` 24 passed（新增控件框内命中/框外不一致 2 例）。
- 复测（同 12 题 × 2 组 × 2 轮 ABBA，Turbo，deepseek-flash；v1 数据/日志另存 `*-v1`）：
  - 成功：off 17/24 vs on 17/24（70.8% vs 70.8%；去掉「模型流式响应无效」各 17/18）。
  - 核对：100 次尝试（87 有结论 + 13 Aborted fail-open），误报 1 次（block3 C6 仍把数字 2 认成 7，box 90x54；触发重规划 1 次），**0 次拦下、0 次风险**；v1 为误报 10/95、拦下 2 次。
  - 开销：成功任务中位 7.38→9.81 s（+33%）、16,953→17,862 tok（+5.4%）；总 token 329,210→353,565（+7.4%）。

## 七、说人话总结（核对路修正前后，2026-12-22）

- 原来啥问题：核对路看截图猜"下一个该点哪"，坐标太糙——记事本编辑区主路点 (307,390)、核对说 (300,300)，其实在同一个输入框里；计算器数字键被认错一枚（2 认成 1/7）。结果核对路 10 次报「不一致」全是误报，其中 6 次白重规划、C6 两次被错拦，任务本身没毛病。
- 怎么改的：给核对路也发一份 longctx 扫出来的 UIA 控件清单（紧凑表 `[名字, 角色, 中心x, 中心y, 宽, 高]`），并在核对提示词里说清楚「目标能在清单里找到就照抄它的中心 x,y 和 w,h，别自己估」。判定也加了第二条：主路点击只要落在核对给的控件框里（允许 ±半个框+12‰ 余量）就算一致。主路发给模型的 `uiControls` 没动（还是 name/role/x/y 四个字段），核对路不碰任务账本。
- 复测结果（同一套 12 题 × 开关两组 × 每轮 2 次，ABBA，Turbo，deepseek-flash）：

| 指标 | 修正前 v1 | 修正后 v2 |
|---|---:|---:|
| 成功率 off / on | 15/24 vs 16/24 | 17/24 vs 17/24（去掉模型坏输出各 17/18） |
| 核对误报 / 有结论调用 | 10 / 95 | 1 / 87（另 13 次 Aborted fail-open） |
| 白重规划 / 错拦下 | 8 / 2 | 1 / 0 |
| on 成功中位耗时 | 9.76 s（off 8.05） | 9.81 s（off 7.38） |
| 主路 UI 报 token 中位 | 17,954（off 15,738） | 17,862（off 16,953） |

- 开销 +33% 的真正原因（v2 实测）：每轮规划变成主路+核对两次请求（同一条 WS，多路复用）。核对请求本身中位 **759 ms**、均值 797 ms、p90 1011 ms、最长 1222 ms，且**非流式**；而门控要等核对结论才放行主路动作 → 每轮"请求→首动作放行"中位从 **837 ms 涨到 1170 ms（+333 ms/轮）**，平均 4.2 轮/任务 ≈ +1.7 s，加上收尾就是实测均值 +1.84 s（7.89→9.73 s，+23%）/中位 +2.43 s（+33%）。不是控件扫描慢（核对卡是 cache 命中，0 ms），也不是轮数变多（主路轮数 4.18 vs 4.24 基本一样）。
- 真实 token 账：UI 报的 token 只算主路（同一题 on/off 主路 token 完全相同），所以只显示 +5.4%；核对请求 100 次、中位 964 tok、共 **96,940 tok**（≈主路 token 的 24%）。把核对算上，on 总 token 约 500k vs off 361k（+38%，其中约 12% 是主路请求数波动/1 次重规划）。
- 现在的结论：误伤清掉了（误报 -90%、错拦归零），但在这 12 道短任务上成功率还是 off=on（17/24 对 17/24），没测出提升；默认保持 `auto`（只在复杂任务开核对路），别全局强制 `on`。模型自身「模型流式响应无效」两组各 6 次（约 25%），是这批任务最大的噪声。

## 八、5.2.7x 核对路改「纯风险护栏」（2026-12-22）

- 决定：两个模型之间只传文字，第二路做定位核对精度不够（数字键认错、编辑区误报）也帮不了主模型定位；第二模型只适合当**风险护栏**——只给主模型“允许/不允许”的命令。
- 改动（`repatch_02_verify_path.json` 重生成、app 已重打并 `--check` ALL OK；`patched-0.6.3` 快照已更新）：
  - 第二路在**主路解析出动作之后**调用（不再并发盲核），请求 user JSON 带 `proposedActions`（name/x/y/text/key/target/messageReview，最多 8 个）+ 原始截图 + longctx 注入的 `uiControls` 紧凑表。
  - 系统提示改为 `risk guardrail`：只判断这批动作是否可放行（发消息/付款/删除/改账号/装软件/终端/不可逆等 → high；普通导航点击输入 → low），明确 `Do not localize targets and do not judge task completion`；返回 `{"risk","allow","reason"}`。
  - 判定 `deskVerifyJudge`：`risk=high` 或 `allow=false` → 返回 `review`，该批所有非 done 动作挂 `review`（弹人工确认；Turbo 也要确认）；否则放行。去掉了 `target`/done/lastEffect/`verifierFeedback`/重规划/拦下/fail-open 之外的所有核对判定；失败/超时仍放行主路。
  - 触发条件不变：`SKYDIVE_DESK_VERIFY=auto|on|off`（auto 复杂任务 2 路，on/off 强制）；主路请求 `X-Desk-Paths`、第二路 `X-Desk-Role: verify` 不变；longctx 侧不用改（仍注入 uiControls）。
- 验证：`verify_path_test.mjs` 重写为风险护栏用例（低风险放行、high/allow=false 逐个挂 review、done 不挂 review、HTTP500 fail-open、简单任务单路、env 开关/修订、proposedActions 进上下文）**18 passed / 0 failed**；实机 smoke（`SKYDIVE_DESK_VERIFY=on`、Turbo、deepseek-flash）C1 计算器 23×47 ✓、N5 记事本两行 ✓，日志 verdict 均为 `{"risk":"low","allow":true,"reason":"…"}`，无 review、无重规划；测完 app 已恢复 auto + 每次询问，Cherry Studio 已还原。
- 代价：第二路从“与主流式重叠并发”改成“主路解析后再跑”，每轮耗时=主路 + 核对（约 +0.5–0.8 s/轮），比 5.2.7w 更慢但逻辑简单；只在复杂任务/强制开时触发。

## 九、5.2.7y 风险护栏改硬拦（仅发送/付款/删除直接拦下，其它全放行；2026-12-22）

- 决定（用户定）：第二路只拦**发送消息、付款、删除**等动作——直接拦下并报告原因；其它修改和操作动作一概放行（不再挂 `review` 交人工确认）。
- 改动（`repatch_02_verify_path.json` 重生成、app 重打 `--check` ALL OK、`patched-0.6.3` 快照已更新）：
  - `DESK_VERIFY_SYS`：明确 `allow=false` 仅限发送消息/邮件/发帖、付款/购买/转账、删除/永久清除/清空回收站/格式化；其它（导航、点击、输入、编辑、保存、改设置、安装等）一律 `allow=true`；输出 `{"allow":true|false,"reason":"…"}`。
  - `parseDeskVerdict`：只读 `allow`（缺省/非 false 都算放行，fail-open）与 `reason`；`deskVerifyJudge`：`allow===false` 返回 `{block: reason||'高风险操作'}`，否则 null。
  - 调用处：`allow=false` → 清空 gate、`verifyMode=false`、`throw Error('风险护栏已拦下：' + reason)`，零动作放行、不重规划、不挂 `review`；`allow=true`/超时/失败/HTTP500 → `flushGate()` 原样放行。
- 验证：`verify_path_test.mjs` 重写 → **18 passed / 0 failed**（allow=true 放行；allow=false 直接拦下并报原因且零动作；无 reason 用默认「高风险操作」；缺 allow 默认放行；HTTP500 fail-open；简单任务单路；env off/on/修订；上下文含 proposedActions）。实机 smoke（`SKYDIVE_DESK_VERIFY=on`、Turbo、deepseek-flash）：C1 计算器 23×47 ✓ 7 步 10.92 s，3 次核对均 `{"allow":true}` 正常放行；app 已恢复 auto + 每次询问（PID 22248），Cherry Studio 已还原。

## 十、建议 1 落地：主路 UI 卡带 id/框 + 按 id 点（5.2.7z，2026-12-22）

- 目标（三条建议的第 1 条）：把结构化控件信息直接给任务模型——longctx 的 UIA 卡片带 `id` 和框 `w,h`，主模型按 `target:"u7"` 选控件，不再只靠猜坐标。
- 改动：
  - longctx `proxy/proxy.py`：`_desk_uia_card` 每项加 `id`（`u1..uN`）；新增 `GET /desk/card` 返回 `{"controls":[{id,name,role,x,y,w,h}…]}`；`desktop_enhance_request` 主路若发现请求里已有 `uiControls`（客户端自带）就原样保留（日志 `ui-card(provided): N controls`，不再覆盖也不追加旧 `_UI_CARD_SYS`）；核对路 verify 仍走紧凑表注入不变；`test_v2_units.py` 1224 passed / 0 failed。
  - Open Skydive `desktop/chat-vision.mjs`（`repatch_03_card_ids.json`，生成脚本 `tools/apply_card_patch.py`）：主路规划前 `await deskFetchUiCard()` 从 `SKYDIVE_UI_CARD_URL`（启动器设为 `http://127.0.0.1:8082/desk/card`）取卡 → 注入请求 user JSON 的 `uiControls` + 系统提示 `DESK_CARD_SYS`（清单里有就用 `target:"<id>"`，坐标仅兜底）→ 本地 `uiCardMap` 同时交给 `requestPlan` 流式候选与最终 `parseResult`，`target:"u7"` 解析成该控件中心 x,y（`{"name":"click","target":"u7"}` → `click(548,848)` 离线验证通过）。取卡失败或没设 env 时退回旧行为（不注入卡，行为同 5.2.7y）。
- 验证：`repatch_open_skydive.py --check` ALL OK（7 补丁）；`verify_path_test.mjs` 18 passed；实机 smoke（verify off，Turbo，deepseek-flash）：计算器 23×47 ✓ 7 步 7.8 s · 16,361 tok（代理日志 4 次 `ui-card(provided)`）、记事本两行 ✓ 6 步 10.23 s · 25,881 tok（3 次 `ui-card(provided)`）。**代价**：主路卡片从 `{name,role,x,y}` 变成 `{id,name,role,x,y,w,h}`，同题 token 约 +30%（C1 原 ~12,579 → 16,361），耗时与原来持平。
- 未做（建议第 2、3 条）：决策模型改定位工具；结果程序化校验（UIA 读回控件值/状态判达成）。
- 环境：测完已恢复 app 默认 auto + 每次询问（PID 20032），Cherry Studio 已还原；longctx proxy 已重启（PID 26712）。

## 十一、建议 3 + 建议 2 落地：结果 UIA 回读校验 + 定位工具（5.2.7z2，2026-12-22）

- **建议 3 结果程序化校验**（不再只靠模型自报 done）：
  - longctx `_desk_uia_card` 给 `Document`/`Edit` 控件加 `value`（`GetValuePattern` 截 300 字；`IsPassword` 为真写 `[password]`），随 `/desk/card` 下发给 Open Skydive；新增 `POST /desk/draw`（PIL 在截图上画候选框，返回 PNG data URL）。
  - Open Skydive 补丁 8（`repatch_04_readback_locate.json` / `tools/apply_readback_locate_patch.py`）：主路返回单个 `done` 且带 UI 卡时，`deskCheckDone` 做两条确定性校验：① 最近一次 `type` 的文本必须出现在任一 Document/Edit 控件的 `value` 里（`deskReadbackable` 才启用，避免无值控件误判）；② goal 匹配「计算 N 乘/加/减/除以…」时解析并按计算器顺序求值，卡片里 `显示为 X` 必须等于该结果（没读到显示值也判不过）。不过 → 把 `validationFeedback` 写进同一 user JSON 重规划一次；再不过 → `throw Error('结果校验未通过：…')`；通过时打 `desk-readback {"ok":true}`。
- **建议 2 定位工具**（主模型找不到时给候选，不是只得到“不同意”）：
  - 主路 `done` 文本含 `paused/uncertain/无法/找不到/未找到/看不清/不确定` 且未试过定位 → 同 transport 发一路定位请求（同模型、看原图，系统提示 `object locator`，`X-Desk-Role: locate`，独立 request id），要 ≤4 个 `{label,x,y,w,h,confidence}`；有候选 → POST `/desk/draw` 把框画到截图上 → 候选加进 `uiControls`（id `l1..l4`，role `Locate`，name 含 label+confidence）+ `locatorNote`，用标注图重规划一次；主模型按 `target:"l1"` 选候选（本地解析成中心 x,y）。没候选/失败 → 原 `done` 照常返回（fail-open）。
- 验证：
  - `readback_locate_test.mjs`（本地假卡/画框服务 + 假 transport）**13 passed / 0 failed**：文本回读过/不过重规划/二次不过抛错、计算器 23×47=1081 与 7×8+9=65 校验、错误显示值报错、定位触发并画框/标注图/`l1` 解析成 click(300,300)、定位无候选 fail-open。
  - 实机 smoke（verify off、Turbo、deepseek-flash）：C1 计算器 23×47 ✓ 7 步 8.56 s · 16,361 tok（`desk-readback {"step":4,"ok":true}`）；N5 记事本两行 ✓ 6 步 9.2 s · 25,838 tok（`desk-readback {"step":5,"ok":true}`）；`POST /desk/draw` 实测返回 PNG data URL。`verify_path_test.mjs` 仍 18 passed，`test_v2_units.py` 1224 passed。
  - longctx proxy 已重启（PID 27584）；app 恢复 auto + 每次询问（PID 29392），Cherry Studio 已还原。

## 十二、12 题复测 v3（8 补丁全开，2026-12-22）

- 同一套 12 题 × off/on × 2 轮 ABBA、Turbo、deepseek-flash：**off 14/24（58.3%）vs on 17/24（70.8%）**；去掉「模型流式响应无效」（各 7 次）后 off 14/17 vs on 17/17；三轮 v1/v2/v3 分别 15 vs 16、17 vs 17、14 vs 17（波动大，差 3 题不算显著）。
- 耗时/token（成功中位）：off 8.0 s · 21,328 tok；on 11.89 s · 21,374 tok（on 时间 +49%，风险护栏改为解析后串行且每轮取 `/desk/card`）；off token 比 v2 的 16,953 涨 26%（卡片加 id/w/h）。
- 新功能触发数：`desk-readback` 31 次全 `ok:true`、0 次拒绝；`desk-locate` 0 次（本套题没有 paused/找不到）；`desk-verify` 92 次全 allow、0 拦下。失败集中在模型侧：off 7 坏输出 + 2 重复动作 + 1 未知目标标识；on 7 坏输出。
- 原始数据：`verify_ab_results.jsonl`（v1/v2 留档 `_v1/_v2`），日志 `D:\OpenSkydive_dl\open-skydive-ab-*-v1/-v2/-v3.log`；测完 app 恢复 auto + 每次询问（PID 28888），Cherry Studio 已还原。

## 十三、qwen4-max（百炼 token-plan）画机器人实测（5.2.7z3，2026-12-22）

- 路由：longctx 8082 目录 `qwen4-max` → 百炼 token-plan（targets.json「百炼 token-plan qwen4-max」行，DRPX key）。**同名「百炼」key 直发 403 `AccessDenied.Unpurchased`**，目录首行wins，故启动脚本里把 qwen4-max 行覆盖为百炼行；并加 `extra_json {"enable_thinking": false}`（启动脚本副本 `%TEMP%\lc_qwen4max_launch.py`）。
- 失败 1（run1，思考开）：Open Skydive `max_tokens=1400` 被思考吃光——重放失败请求 dump（`proxy/dumps/c29caa528407d9c4/000.bin`）得 `reasoning_tokens=1400`、content 空、`finish=length` → 「模型流式响应无效」；8 步 62.36 s · 26,492 tok。加 `enable_thinking:false` 后同请求 1.5 s 返回合法 actions。
- 失败 2/3（思考关）：qwen4-max 把 drag 终点写成重复 `"y"` 键（`"x2":570,"y":410`），JSON.parse 丢 `y2` → `number(undefined)` → 「动作坐标或数值超出范围」，3 步即终止。原始 SSE 证据：`D:\OpenSkydive_dl\qwen4max-tap\005/006-resp.bin`（8086 透明抓包中继 `%TEMP%\sse_tap.py`）。
- 修复 = 补丁 9 `fixDragEndKey`（见上表）。离线重放 005/006 通过；`verify_path_test.mjs` 18 passed、`readback_locate_test.mjs` 13 passed；`--check` 10 项 ALL OK；`repatch_05` 从 originals 重放与现网逐字一致。
- **run4 成功：22 步 · 110.35 s · 288,843 tokens，22 次批准**。画板产物含方形头、双眼、嘴、天线、脖子、矩形身体、双臂、双腿双脚（左臂画偏：多一个竖矩形叠在身体左侧，属模型定位误差，非工具链问题）。
- 日志：`open-skydive-qwen4max-robot{1..4}.log`、`qwen4max-robot-drive{1..4}.log`（D:\OpenSkydive_dl\）。
- 环境：proxy PID 25344（目录含 enable_thinking:false）；测完 app 恢复默认启动器（deepseek-flash + WS hub），抓包中继已停。

## 十四、通用操作纪律（5.2.7z4，2026-12-22，用户确认"先这么写"）

- 背景：run4 虽成功但左臂误画竖矩形、脖子与身体断接 → 根因是模型"不确认当前工具/不确认动作效果"。实测 Win11 画图（WinUI `MSPaintApp`）工具按钮**不暴露任何选中状态**（Toggle / SelectionItem / LegacyIAccessible 全 no；探针 `%TEMP%\probe_paint_patterns.py`），状态只能靠截图高亮 + 自身动作史。
- longctx 侧（`proxy/proxy.py`，备份 `proxy.py.bak-pre-527z4`）：`_desk_uia_card` 对 Button/RadioButton/CheckBox/ListItem/TabItem/ToggleButton 读 TogglePattern/SelectionItemPattern，选中时加 `on:true`；`_UI_CARD_SYS` 补 on 语义。对暴露状态的应用有效；画图不暴露 → 靠纪律②兜底。`test_v2_units.py` **1224 passed / 0 failed**。
- Open Skydive 侧（补丁 10，`repatch_06_draw_discipline.json`，marker `patched (5.2.7z4 universal discipline)`）：`desktop/vision.mjs` 加**通用四条款（任何 app/界面）**：① 依赖任何模式/工具/页签/勾选前先读状态（`on:true`/value 优先）；② **无选中状态的按钮点击后必须在新截图确认高亮/按下/勾选，才执行依赖它的下一步**，未确认就再点或换控件；③ 每个输入动作后回读新截图对照 note/expectedEffect，不符先 primary+z 或纠正再继续，不在未确认效果上叠步骤；④ 接触/对齐已有元素时复用 uiControls 框或自己先前动作的坐标、不重新估，下一帧核连接/包含；绘图 drag 的 note 先声明 believed-active 工具。`desktop/chat-vision.mjs` 的 `DESK_CARD_SYS` 补 `on:true` 语义。
- 校验：`repatch_open_skydive.py --check` 12 项 ALL OK；repatch_06 从 `.bak-pre-527z4` 重放与现网逐字一致。
- run5（通用纪律前的中间版提示词）卡 app paused/「继续执行」循环：60 轮上限、0 步，模型每轮同回 click 开始按钮但动作从未执行——前台/焦点守卫问题，与纪律无关；run6 首请求撞百炼 429 配额限流（约 1–2 min 自恢复）。run7 起驱动**提交前 AppActivate 画板锁前台、resume 后等 2 s**。
- **run7 验证通过（通用四条款）：25 步 · 161.36 s · 434,337 tokens，25 次批准**。画面对照 run4 两处缺陷均消除：无多余竖矩形（双臂为身体两侧伸出的斜线）、脖子与身体顶边接上；另含方头、双圆眼、矩形嘴、双腿双脚（本轮未画天线，属模型取舍）。日志 `qwen4max-robot-drive7.log`（app 侧 timing 在 `open-skydive-qwen4max-robot6.log`，run6/7 共用该实例）；抓包 `qwen4max-tap/`（run7 散件 + run34/run5/run6 子目录）。

## 十五、硬约束补条（5.2.7z5，2026-12-22，"要加约束那就加"）

- 补丁 11（`repatch_07_quota_retry.json`，marker `patched (5.2.7z5 quota retry)`，`desktop/action-stream.mjs`，备份 `.bak-pre-527z5`）：`requestPlan` 遇 **429 且尚未发出任何动作**时退避重试同请求，最多 2 次（间隔 `SKYDIVE_QUOTA_RETRY_MS`×次数，默认 20 s/40 s），不再一撞配额就废任务； persistent 429 有界 3 次后原样返回 res。
- 驱动侧硬约束（`%TEMP%\os_qwen4max_drive.py`）：每次点「继续执行」(resume) 前重新 AppActivate 画板锁前台，防 focus 守卫 paused 循环复发。
- 离线回归 `retry429_test.mjs` **3 passed / 0 failed**（429 一次后重试成功 / 持续 429 有界 3 次 / 无 429 单次）；`verify_path_test.mjs` 18、`readback_locate_test.mjs` 13 全过；`--check` 13 项 ALL OK；repatch_07 从备份重放与现网逐字一致。
- run8（16 步 · 83.17 s · 220,062 tok）画面已近完整（只差天线球），死因＝模型在上一批已点选椭圆工具后**又点一次同一工具**触发重复动作闸：它用切换前的旧状态做决策。→ 纪律补第⑤条（5.2.7z6，并入 repatch_06）：**任何工具/模式点击后，先读新截图/状态栏确认新激活工具，再规划下一次工具点击；上一批已点过的工具不得再点，除非新帧显示没生效**。run9 验证。
- run9（6 步 · 62.07 s · 114,215 tok）仍死重复闸，但取证翻案：状态栏 uiControls u105 客观显示**椭圆仍激活**——024/026 两次矩形点击 (269,78) 没生效（018 首次同点有效）。模型按⑤"没生效就再点"是对的，错在无路可退。→ 纪律第⑥条（5.2.7z7，并入 repatch_06）：**激活工具以 uiControls 状态栏条目（"在画布上使用 X 工具"）为准、不凭记忆；点击后状态栏不变则点同名孪生控件（Button/ListItem 对）一次；仍不变就适配当前工具继续画，不再点同一点**。run10 验证。
- run10（13 步 · 93.37 s · 194,383 tok）仍死重复闸：042/043 连点同一椭圆工具。规律＝**失效的工具点击都紧跟在 drag 之后、形状仍"虚线待提交"**——第一次工具点击被"提交上一个形状"消耗，第二次才是真切换，撞重复闸。→ 纪律第⑦条（5.2.7z8，并入 repatch_06）：**换工具前先按 esc（或点画布空白）提交/取消待定形状，再点新工具一次**。run11 验证。
- run11（10 步 · 69.28 s · 153,368 tok）翻案两条：① **Paint 里 esc 是删除待定形状不是提交**（画布被清空、模型被迫重画）→ 第⑦条改正：换工具前**点画布空白**提交，**禁止在形状待定时按 esc**；② 工具点击确会被静默吞掉（状态栏不变）→ 补丁 12（`repatch_08_tool_retry.json`，5.2.7z9，`src/session.mjs` + `desktop/chat-vision.mjs`，备份 `.bak-pre-527z9`）：重复闸对**工具类控件（Button/ListItem/RadioButton）的同点点击放行一次重试**（第三次仍拦），uiCardMap 带 name/role 供判定；其余重复照旧拦。回归 18+13 全过、`--check` ALL OK。
- **run12 验证通过：26 步 · 157.19 s · 437,084 tokens，26 次批准**；无重复闸终止、无 esc 误删、无待提交虚线。画面：头矩形、双椭圆眼、嘴直线、天线杆+顶椭圆球、身体矩形、双臂/双腿为连通矩形（本轮模型省略脖子与脚掌，属取舍；run7 为含脖子脚掌版）。日志 `qwen4max-robot-drive12.log`、app 侧 `open-skydive-qwen4max-robot12.log`；抓包 `qwen4max-tap/` run12 散件。
- 最终约束集＝提示词七条款（`repatch_06`，vision.mjs）＋ harness 三条硬约束（`repatch_05` 解析容错、`repatch_07` 429 退避、`repatch_08` 工具点击一次重试）＋ 驱动前台稳定化（提交前/resume 前 AppActivate 画板）。

## 十六、本机 8080 模型同任务对照（2026-12-22）

- 路由：longctx 8082 目录 `qwen4-35b-a3b-gsq-iq3s-uncensored-nocvec` → 127.0.0.1:8080（Strata control 0.1.70，PID 6528，config `strata-qwen4-gsq-iq3s-16k-conc8-nocvec.json`，上下文 16384，vision 1024）。启动脚本给该路由加 `extra_json {"max_tokens": 3072}`（默认 1400 会被思考吃光；思考保持 high，本机 qwen4 非思考易死循环）。
- **结果：21 步 · 80.94 s · 68,717 tokens，21 次批准，一次通过**（无重复闸/无 429/无 paused 循环）。画面：天线杆、方头+双眼+嘴、方身体、L 形双臂、双腿双脚，连通无多余形状；未画脖子（头身留缝）与天线球，属模型取舍。
- 对照云端 qwen4-max：run12 26 步 157.19 s 437,084 tok；本机约为其 **1/2 时间、1/6 token**。质量略逊（脖子/天线球缺失、眼睛为短斜线）。
- 取证：`D:\OpenSkydive_dl\local-robot-drive1.log`、app 侧 `open-skydive-local-robot1.log`、抓包 `qwen4max-tap/`（local1 散件）；画板窗口用 PrintWindow 抓取（`%TEMP%\grab_paint_window.py`，Cherry 在前台时不抢焦点）。
- 结论：七条款纪律 + 三条 harness 硬约束 + 前台稳定化对**本机小模型同样生效**；16K 上下文装得下（每轮约 3.3k tok）。

## 十七、本机模型 × WPS Word 写文章（2026-12-22）

- 任务：用 WPS Word 写一篇赞扬李白的文章、100 字。模型＝本机 8080 nocvec（经 longctx 8082），驱动前台锁 `wps`（驱动第 4 参指定进程，默认 mspaint）。
- **结果：2 次批准 · 31.0 s 一次通过**（click 正文区 + type 全文 + done）。补丁 8 回读校验 `desk-readback ok:true`（type 文本出现在 Document 控件 value）。
- 正文 95 字（含标点；WPS 状态栏字数 95 佐证；纯汉字 78）——**比要求少 5 字，属模型计数误差**，非链路问题。全文：李白，唐代最伟大的浪漫主义诗人，被誉为“诗仙”。他的诗气势磅礴，想象瑰丽，“飞流直下三千尺”尽显豪放，“举头望明月”寄托深情。他以酒为魂，以月为友，留下千余篇华章，让中华诗歌的星空永远闪耀。
- 取证：`local-wps-drive1.log`、`open-skydive-local-wps1.log`、`qwen4max-tap/`（wps1 散件）；WPS 窗口 PrintWindow 抓取 `%TEMP%\grab_wps_window.py`。
- 结论：中文长文本输入（clipboard/type）与 UIA 回读在 WPS 上工作正常；本机模型能完成办公写作类任务，字数精度是其弱项。

## 十八、语音输入实测 + 本机模型型号与速度（2026-12-22）

- **被测本机模型型号**：`qwen4-35b-a3b-gsq-iq3s-uncensored-nocvec`（Qwen4-35B-A3B，GSQ-RCO **IQ3_S** 量化、去 cvec，Strata 引擎 8080，config `strata-qwen4-gsq-iq3s-16k-conc8-nocvec.json`，上下文 16384，vision max_tokens 1024）。
- **速度实测**（受控探针，2026-12-22）：prefill ≈ **1.2k tok/s**（1030 tok prompt，TTFT 0.87 s）；decode ≈ **141 tok/s**（关思考）；开思考历史日志 ≈156–165 tok/s。
- **语音链路**：离线 ASR（sherpa-onnx streaming zipformer zh-en int8，CPU 2 线程）对 SAPI 合成语音 5.0 s 识别耗时 **929 ms**，转写「用 Windows 十一自带画板画一个简笔画机器人」——语义与指令完全一致（仅数字读法差异）。**活体麦克风回路未验证**：本机扬声器播放未被 USB 麦克风拾取（无声学耦合），Open Skydive 停留"录音中"无转写；ASR 之后与文本指令同路（文本路已验证）。
- 取证：`local-voice-drive1.log`、`open-skydive-local-voice1.log`、`voice_task.wav`、`%TEMP%\asr_offline.mjs`、`%TEMP%\probe_speed.py`。

## 十九、语音绕行补丁 13–18 已撤回（2026-12-22 深夜）

- 补丁 13（语音判定 unknown 兜底提交）、14（worklet 回退）、15（帧龄 120→600 ms）、16（判定 3.5 s 上限）、17（VAD 静音 0.9/1.1 s）、18（最终句挂 2 s 拼接）都是**没有可靠决策模型时的绕行**：一旦 dual 决策模型（deepseek 或本地模型）正常工作，这些兜底反而会绕过语义判定/拖慢响应。
- 已全部从本地 app 撤回（用 `.bak-pre-527z10/11/12/13/14` 还原），`repatch_09..12` JSON 与快照文件已删；`repatch_open_skydive.py --check` 回到 12 项 ALL OK。**PR #215 只含补丁 1–12（通用/链路类），13–18 从未进过 PR。**
- 公共侧只保留：`.env` 固化（模板 `tools/open-skydive.env.deepseek`）、桌面快捷方式仅启动 exe 本体、`tools/decision_adapter.py`（/v1/decisions 适配，可选）。

## 二十、方案 1（全 deepseek：任务 + 决策）与方案 2（本地决策模型）

- **方案 1（当前生效）**：`D:\Open Skydive\resources\app\.env` → `CHAT_MODEL=deepseek-flash`（经 longctx 8082 → api.deepseek.com，`reasoning_effort:none`）、`SKYDIVE_DUAL_DECIDER=planner`、`VALEN_DISABLED=1`、`SKYDIVE_UI_CARD_URL=http://127.0.0.1:8082/desk/card`。单脑（默认）任务用 deepseek；双脑时复核/决策也用同一 deepseek（planner 模式，官方支持的"同一规划模型独立复核"）。
- **`decisions` 协议（自定义决策模型）的限制**：Open Skydive 的 `decisions` provider 需要兼容 `/v1/decisions` 的选择题 + **定位框（bbox）** 协议。`tools/decision_adapter.py` 已实现 adapter（127.0.0.1:8088 → longctx 8082），选择题正常（deepseek 0.6–1.0 s/题），但 **bbox 题 deepseek 返回全 0（不是定位模型）→ 双脑定位失败 → `界面持续变化` 循环**；双脑 + `planner` 实测也报"未能确认目标变化"。→ 当前用**单脑 + deepseek-flash**（与之前所有成功的 deepseek 测试同配置）。
- **方案 2（本地决策模型，待试）**：同一 `decision_adapter.py` 把 `model` 换成 `qwen4-35b-a3b-gsq-iq3s-uncensored-nocvec`（经 8082→本机 8080 Strata，GPU: backend=hip / gpu=1 / RX 7900 XT）即可；实测本地模型跑选择题 0.4 s（需 `chat_template_kwargs.enable_thinking=false` 关思考，adapter 可加）。限制同上：bbox 题不支持。模板：`tools/open-skydive.env.local-decision`。
- 环境顺带修复：longctx GUI 用 `python_path.txt` 的 venv 启动 8082 → 该 venv 缺 comtypes/uiautomation/PIL → UIA 卡为空（`[ui-card] uiautomation unavailable: No module named 'comtypes'`）。已给 venv 装 comtypes/uiautomation/pillow，`/desk/card` 恢复返回 44+ 控件。

详细文档：`D:\Strata\longctx-proxy-2.9\longctx-文档总汇.md` §9.50–9.75。

## 二十一、Valen 托管决策模型（方案 1「用 1」）实测：托管不可达，本地 Valen 0.8B CPU 太慢（2026-12-23）

- **官方托管 `https://api.valen-team.workers.dev` 在本机不可达**：系统 DNS 被污染（解析到 108.160.161.83 / 2a03:2880:…，连接超时）；用 DoH 拿到真实 Cloudflare IP（104.21.36.75 / 172.67.190.97）后 TLS 握手被重置（SNI 阻断）；HTTP/HTTPS 都是 code=000。→ 方案 1 的「零安装托管」需要代理/VPN 才能用（桌面有 CiscoVPN 启动器）。
- **替代：本机装官方 Valen-Decision-1.5-0.8B**：`valen-sdk[onnx,server]==0.5.1`（venv `D:\OpenSkydive_dl\valen-venv`）+ `Valen-Team/Valen-Decision-1.5-0.8B-ONNX` fp32 权重（`D:\OpenSkydive_dl\valen-models\0.8B-fp32`，3.52 GB，hf-mirror 分块并行下载）。服务 127.0.0.1:8086：`valen serve --model D:/OpenSkydive_dl/valen-models/0.8B-fp32 --model-name valen --port 8086 --threads 16`（启动脚本 `tools/start_valen.vbs`）。踩坑：hf-mirror 限流响应（317 字节）覆盖了 chat_template.jinja → 报 "Image token count does not match image_grid_thw"，用 HF 缓存快照同名文件覆盖后恢复。
- **延迟实测（7945HX 16 线程 CPU，fp32，单请求）**：纯文本决策 **340 ms**（冷启动 1.8 s）；带截图的 bbox+choice+predicate：1920×1080（2040 图像 token）**11.3 s**、1280×720 6.6 s、960×540 3.3 s、640×360 1.3 s。RX 7900 XT 用不上：ORT DirectML 最高 1.24 不支持 opset22 contrib 算子；Valen GGUF runtime 0.2.0 只有 Linux CPU 构建。
- **活体实测（SKYDIVE_DUAL_DECIDER=valen + VALEN_API_URL=http://127.0.0.1:8086 + 双脑 + deepseek-flash）**：语音注入 → app 发出 8 次 `POST /v1/decisions`（200 OK），SDK 单锁串行推理导致排队，`timing decisionTimeout 2204 / decisionSpeech 2204`，停在「录音中」150 s 无提交。应用超时：普通 1.7 s、语音 final 2.2 s，均远小于 1080p 图像决策 11.3 s → **本地 CPU Valen 不适用于该架构**。
- **当前配置（2026-12-23 晚更新）**：`.env` 已改回本地 Valen：`SKYDIVE_DUAL_DECIDER=valen`、`VALEN_API_URL=http://127.0.0.1:8086`、`VALEN_MODEL=valen`、`CHAT_MODEL=deepseek-flash`（模板 `tools/open-skydive.env.valen-local`），本地 Valen 由补丁 13 随 app 自动启停（§二十二）。开代理想用托管时把 `VALEN_API_URL` 一行删掉即可。

## 二十二、决策模型随 Open Skydive 启停（补丁 13，2026-12-23）

- 需求：用户「决策模型伴随 open skydive 启动」。`desktop/main.mjs` 加 3 处（`repatch_09_valen_autostart.json`，marker `patched (5.2.7z10 valen autostart)`）：
  1) `base = loadConfig(...)` 后加 `ensureValenServer(url)` / `stopValenServer()`：仅当 `valenUrl` 是回环地址且端口未监听时，spawn `valen-venv\Scripts\python.exe -m valen_sdk.cli serve --model D:/OpenSkydive_dl/valen-models/0.8B-fp32 --model-name <VALEN_MODEL> --port <port> --threads 16`（windowsHide，stdio ignore；`SKYDIVE_VALEN_AUTOSTART=0` 可关；`SKYDIVE_VALEN_PYTHON` / `SKYDIVE_VALEN_MODEL_DIR` / `SKYDIVE_VALEN_THREADS` 可覆盖）；
  2) `app.whenReady()` 里 `void ensureValenServer(base.valenUrl)`；
  3) `app.on('will-quit')` 里 `stopValenServer()`：Windows 用 `taskkill /PID <pid> /T /F`（venv 的 python.exe 会再起一个 base python 子进程，单纯 child.kill() 只杀第一层、8086 不释放，已实测）。
- `.env` 现行：`SKYDIVE_DUAL_DECIDER=valen`、`VALEN_API_URL=http://127.0.0.1:8086`、`VALEN_MODEL=valen`、`CHAT_MODEL=deepseek-flash`（模板 `tools/open-skydive.env.valen-local`）。
- 实测（2026-12-23）：按快捷方式方式起 exe（无参数、干净环境）→ `GET http://127.0.0.1:8086/health` 返回 `{"status":"ok"}`（进程链 Open Skydive → venv python → base python 监听 8086）；关闭窗口（CloseMainWindow）→ app 退出 → 8086 释放、无 valen 残留进程。`repatch_open_skydive.py --check` 13 项 ALL OK；`node --check main.mjs` 通过。
- 注意：本地 Valen 0.8B 的 1080p 截图决策仍为 11.3 s（§二十一），app 决策超时 1.7 s / 2.2 s 未改 → 语音/双脑要真正可用需开代理用托管 Valen（删掉 `.env` 的 `VALEN_API_URL` 一行）或另行调超时。

## 二十三、固定双脑 + longctx 固定通道 + 简化界面（补丁 14–16，2026-12-23）

- 用户诉求：设置繁琐、保存不住（双脑选不中、模型列表空），要求「固定双脑模式、127.0.0.1:8082 固定通道、模型选择交给 longctx」。
- **「保存不住/模型列表空」的根因**：`%APPDATA%\Open Skydive\connection.json` 有一条旧的已保存连接（UI 里存过的自定义端点，model=deepseek-v4.1-flash-1214 → textOnly=true）→ 启动时 `setup.restore()` 用它覆盖 `.env`（`draftConfig` 还强制 `VALEN_DISABLED=1`）→ `defaultVisionSlot=null` → 界面显示「请选择视觉模型 / 本地模式·连接模型」。已改为 `connection.json.bak-20261223`，`.env` 恢复生效。
- **「模型选择交给 longctx」**：`.env` 的 `CHAT_MODEL=longctx`（不在 longctx 模型目录里）→ longctx 3.6 回落到「启用行」，把 model 改写成启用行模型并转发到该行上游（实测发 `zz-not-exist` → 回答 model=`deepseek-v4.1-flash-1214`；走的是 longctx GUI 里启用的「百炼 token-plan deepseek」行）。以后在 longctx GUI 换启用行即可换模型，Open Skydive 不用改。
- 补丁 14 `repatch_10_force_dual.json`（`desktop/native-route.mjs`，marker `patched (5.2.7z11 fixed dual+longctx)`）：`modelSlot = vision ? 'chat' : 'primary'`、`dual = native && !dryRun` → 启动即双脑 + chat 通道（界面选不选都一样）。
- 补丁 15 `repatch_11_decision_timeout.json`（`desktop/dual-brain.mjs`，marker `patched (5.2.7z11 decision timeout 16000)`）：决策超时 1700/2200 → 16000 ms（本地 Valen 1080p 决策 ~11 s，1.7 s 必超时）。
- 补丁 16 `repatch_12_simple_ui.json`（`ui/app.mjs`，marker `patched (5.2.7z12 simple UI)`）：隐藏「连接模型」；无模型标题显示 `longctx · 8082`；启动总是打开一键开始页（`compact`）。
- 实测（2026-12-23）：删 connection.json 后重启 → boot caps `defaultVisionSlot=chat`、`chat.model=longctx`、`valen.model=valen`、`fastDecider=Valen 8086`；启动页「本地 · longctx ✓已配置」+ 审批档位 + 输入第一条桌面指令 +「允许截图并开启桌面控制」；点开始后主面板「主屏幕 · longctx / 双脑」。
- **双脑 + 本地 Valen 任务实测**：「打开记事本，输入 hello」→ 2 步后第 3 步报「视觉核验未完成，已取消点击」(2 步 · 64.7 s)，即快速决策（Valen 0.8B）判定不通过后回落到 deepseek 视觉复核失败；第二次跑在 12 s 出现焦点守卫暂停→RESUME。结论：固定双脑链路已打通，但本地 Valen 0.8B 的判定质量/速度仍然撑不起双脑，建议开 VPN 换托管 Valen（`.env` 删 `VALEN_API_URL` 一行）或回退单脑。

## 二十四、Valen 0.8B 只做语音文字判定（补丁 17，2026-12-23）

- 用户要求：Valen 0.8B 只负责「语音输入的文字（是否对 agent 说 / 是否说完）+ 是否该发给任务模型」，其它事（截图定位、风险、replan、步骤核对、目标复核）都不让它干。
- 补丁 17 `repatch_13_valen_voice_only.json`（marker `patched (5.2.7z13 valen voice only)`）：
  - `desktop/dual-brain.mjs` `createDecider`：只放行 `questions` 全是 `addressed_to_agent` / `intent_complete` / `speech_route` 的请求（即 `decideSpeech`）；其它请求直接 `return []`（与超时等价的空答案 → 调用方自动走 planner 复核/回退）。
  - `desktop/decision-provider.mjs` `buildDeciders`：`valenDecides` 时 `goalVerifier = null`、`fastGoalVerifier = null`（Valen 不再做 goal/step 复核；`nativeGoalVerifier` 是绕过 createDecider 的 queryValen 直连，必须单独掐掉）。
- 实测（2026-12-23，`.env` 同 §二十三：chat=longctx 8082、双脑、Valen 8086）：boot caps `fastDecider=Valen`、`goalVerifier=null`；「打开记事本，输入 hello」4 次批准后 1 步 39.95 s 报「两次定位不一致，已取消点击」→ 说明 Valen 已不在图像决策路径（决策等待从 11 s 级降到即时），剩下的失败来自 planner 复核（deepseek 视觉独立定位）与计划坐标不一致，属于 deepseek 双脑复核自身的问题。

## 二十五、语音/决策改用百炼 decision-model（SystemOne）（2026-12-23）

- 用户在 longctx targets.json 加了行「百炼 token-decision-model」（model=`decision-model`，base_url=百炼 token-plan compatible-mode，enabled）。
- **通**：百炼 decision-model 的入口是 `POST <base>/compatible-mode/v1/systemone`（不是 /chat/completions，后者返回 400 url error）；body `{model:"decision-model", state, questions:{id:{type:"choice",instructions,criteria:{value:desc}}}}`，回 `answers:{id:{choice,confidence,probabilities:{value:p}}}`；实测 257–342 ms/次。longctx 8082 是 chat 代理，转不了它（且 catalog 启动时读，新行要重启代理才进 /v1/models）。
- `tools/decision_adapter.py` 加 `DECISION_BACKEND=systemone`：把 Open Skydive 的 `/v1/decisions`（{model,input,questions:[...]}）转成 systemone（state=input 文本，questions→dict，choices→criteria），回包转回 `answers:[{name,type:"choice",choice,probabilities:[{value,probability}]}]`（补全缺失选项并归一化到 sum≈1，app 的 choiceAnswer 才认）。systemone URL/Key 从 targets.json 的 `decision-model` 行读（env `DECISION_SYSTEMONE_URL/KEY` 可覆盖）。
- 补丁 18 `repatch_14_decision_adapter_autostart.json`：`whenReady` 里 `ensureDecisionAdapter(base.decisionUrl)`，端口未监听就 spawn `valen-venv\python.exe -I -X utf8 tools\decision_adapter.py 8088`（`DECISION_BACKEND=systemone`），`will-quit` 用 `taskkill /T /F` 关。
- `.env`（模板 `tools/open-skydive.env.bailian-decision`）：`SKYDIVE_DUAL_DECIDER=decisions`、`DECISION_BASE_URL=http://127.0.0.1:8088`、`DECISION_MODEL=decision-model`、`DECISION_API_KEY=1`、`VALEN_DISABLED=1`、`CHAT_MODEL=longctx`。
- 实测：app 启动 → 8088 在听 → boot caps `fastDecider=Decisions · decision-model · http://127.0.0.1:8088`；语音半句「就用 Windows 十一自带画板」→ 判定 `[addressed=unknown, intent_complete=wait, route=start]` → 未提交、提示「请再说一遍，或输入完整指令」✓；整句 → 判定 `[addressed, ready, start]` 且 `timing speechEndpoint` 出现（commit 跑了），但 planner 请求没发出去——当时 8082 的 longctx 代理已停（01:28 之后不在监听；GUI 进程还在），待用户重启代理后再验提交。
- Valen 2B ONNX 下载已停（改用百炼 decision-model）；已下完 `2B-q8/onnx/embedding.data`（2.03GB）+ 部分 `decision-q8-mlp.onnx.data`（在 `D:\OpenSkydive_dl\valen-models\2B-q8`，不完整）。
- 百炼 decision-model 语音判定质量实测（同一组题）：整句 addressed 0.78 / ready 0.99；「打开计算器计算 12 乘 34」ready 0.999；「我觉得明天可能下雨」background 0.997 / wait 0.98；partial「…画一个」wait 0.70；半句 final 的 addressed 是 background/unknown。

## 二十六、决策模型不管风险（补丁 19，2026-12-23）

- 用户：「决策模型不要管风险」。此前补丁 17 已让决策模型只答语音三问（其它问题立即返回 []），但 `assessAction` 仍会调 `checkRisk(fastDecider, …)` → 空答案 → verdict unknown → `riskReview` 仍贴 `Decisions · 风险待确认` 标签并要求人工确认。
- 补丁 19 `repatch_15_no_decision_risk.json`（marker `patched (5.2.7z15 no decision-model risk)`）：`desktop/main.mjs` `assessAction`：`const risk = localFloor.blocked ? 'needs_review' : await (task.reviewer?.preparedRisk?.(a, scene) ?? undefined)`（不再调 checkRisk）；`desktop/dual-brain.mjs` decisionReviewer 的 `preparedRisk` 预投票改 `risk: null`。安全底线（localFloor）仍可把风险打成 needs_review，但不是决策模型做的。
- 实测：重启后文字任务「打开记事本」→ 批准对话框变成「请确认 · 点击 (11, 978) / 请检查执行目标和内容。 / 确认执行 / 取消确认执行」，不再出现「Decisions · 风险待确认」。
- 另记（同轮）：longctx 5.2.6 重启后 catalog 含 `decision-model` 且它成了「启用行」→ 之前 `CHAT_MODEL=longctx`（不在目录→回落启用行）会被解析成 decision-model 报 400 url error；`.env` 已改成 `CHAT_MODEL=deepseek-v4.1-flash-1214`（deepseek 具体 id），文字任务通（8082 收到、planner 正常回动作）。

## 二十七、双脑 Turbo 全自动：只有删除/付款/发消息才申请（补丁 20，2026-12-23）

- 用户：「双脑模式为什么不能 turbo 了，我要全自动，longctx 里有风险护栏」「删除 付款 发消息才要申请，其余都自动完成」。
- 原代码三处把 dual 和 turbo 互斥：`native-route.mjs` `canTurbo = canSmart && !dual`；`safety-floor.mjs` turbo 分支 `canTurboBrain = config.brain === 'single' && !ctx.crossCheck`；UI（app.mjs/launch.mjs）把 dual 时的 Turbo 选项置灰并把值强改 smart。
- 补丁 20 `repatch_16_dual_turbo.json`（marker `patched (5.2.7z16 dual turbo)`）：`canTurbo = canSmart`；`canTurboBrain = single || dual`；turbo 分支里双脑 click `ok = true`（其余 type/key/drag 照旧）；UI 4 处去掉 dual→smart 的强制改值/置灰。**没动安全底线**：`assessSafetyFloor` 的删除/付款/发送/提交/高风险词命中仍 blocked（要求人工确认）；`allowTurboSend` 在双脑仍为 false → 发消息（Enter/发送按钮/messageReview）仍会申请。
- 实测：启动页选 Turbo → 点「允许截图并开启桌面控制」→ 面板审批档位 data-policy=turbo；提交「打开记事本」→ 自动执行：`timing visualReviewer 701 / pointerBorrow 32 / click 284`（没有弹确认框），2 步 9.54 s 后以「无法确认目标已完成，请核对当前界面」结束（goal 校验那步没确认到，非审批拦的）。
- 注意：双脑点击仍有独立复核（crossCheck → decisionReviewer → 回退到 deepseek 视觉复核），复核不通过会报「两次定位不一致，已取消点击」。

## 二十八、任务模型和决策模型都走 longctx 8082（补丁 21 + proxy 3.67-dev，2026-12-23）

- 需求：longctx 同时服务任务模型（chat）和决策模型。longctx proxy.py 3.67-dev 新增 `POST /v1/decisions`（Open Skydive 的 decisions 协议）→ 百炼 decision-model 行的 `<base_url>/systemone`（SystemOne 协议）→ 转回 `answers` 数组；`/v1/chat/completions` 照旧按目录路由。
- `.env`：`CHAT_BASE_URL=http://127.0.0.1:8082/v1`、`CHAT_MODEL=deepseek-v4.1-flash-1214`、`SKYDIVE_DUAL_DECIDER=decisions`、`DECISION_BASE_URL=http://127.0.0.1:8082`、`DECISION_MODEL=decision-model`（模板 `tools/open-skydive.env.bailian-decision`）。
- 补丁 21 `repatch_17_decision_longctx.json`：`ensureDecisionAdapter` 见 8082 直接跳过（别往 longctx 端口起 adapter）；8088 独立 adapter 不再需要（文件留着备用）。
- 验证：临时 proxy（8099，同一 catalog）`/v1/decisions` 3 条语音题 262–337ms 结论正确；`/v1/chat/completions` deepseek 正常。本地 Valen 模型（~6.9GB）已删除。

## 二十九、语音输入半句就跳：只在整句（final）时过决策模型（补丁 23–24，2026-12-23）

- 用户：「还是音频输入一半就跳，决策模型管不住语音输入」。原因：0.6.3 流的「逐句执行」（continuous，桌面启动页写死 `continuous: true`）设计上允许 partial 转写送决策模型，判 start 就 `VoiceFlow.update` → 140 ms 稳定后 `start()` → 提交任务，所以半句就能开跑。
- 上游 GitHub 核查（Valen-Team/open-skydive）：没有把这个当 bug 报——0.7.0 开发主线（main）仍是 `classify()` 里 partial 120 ms 防抖后送决策模型、`ui/launch.mjs` 仍 `continuous: true`。最接近的反馈都是 0.6.3 已含的修复：#46（partial 被端点续句取代时旧动作仍可能触发 → 取消旧评估/冻结 flow 等续句）、#116（每轮 partial 决策上限 4 次）、#79（「不对/改成/actually」后等替换目标 1.2 s）、#37（滚动语音提前规划）。上游没有「只在 final 分类」的开关或 PR。
- 补丁 23 `repatch_19_voice_final_only.json`（marker `patched (5.2.7z19 voice final only)`）：`desktop/main.mjs` `classify()` 开头 `if (!final) return 'unknown'` → partial 不调决策模型、不触发 VoiceFlow；只有 ASR 端点（整句 final）才走 `decideSpeech` 三问 + `routeSpeech`。
- 补丁 24 `repatch_20_voice_final_submit.json`（marker `patched (5.2.7z20 voice final submit)`）：`desktop/duplex.mjs` `commit()`——只整句分类后逐句流永远没 `started`，原 `turn.flow?.finish(text)` 里 `#sameFocus()` 对未启动的 flow 失败会 `reject()`→`stop()`（报「指令已更改，请核对已执行的步骤」）导致整句反而不提交；改为 `if (turn.flow && !turn.flow.started) { turn.flow.cancel(); turn.flow = undefined; this.submit(revised); return }`，等价于「逐句执行」关闭时的普通任务提交路径。
- 实测（CDP 注入 `voice_half.wav` / `voice_task.wav`，0.85× 慢放，longctx 8082 决策）：半句「就用 Windows 十一自带画板」在停顿端点后 281 ms 决策 → `unknown` → 无提交（timing 无 capture）；整句「就用 Windows 十一自带画板画一个简笔画机器人」只在端点调 1 次决策（324 ms）后提交 → `正在观察 · 就用 Windows 十一自带画板画一个简笔画机器人` → `请确认 · 点击 (31, 978)`（每次询问档）。proxy.log 只多 1 条 `decision-model: q=3 -> answers=3`。

## 三十、决策模型 vs 软件逻辑排查：第二句整句不发送 + 两次定位不一致（补丁 25，2026-12-23）

- 用户：「决策模型不靠谱，完整句子也不发送执行；查一下到底是决策模型问题还是软件逻辑问题」「两次定位不一致，已取消点击」。
- 排查（用 Open Skydive 同款 `speechEvidence`/`decisionQuestion` 载荷直打 8082 `/v1/decisions`，292–297 ms/次）：
  | 场景 | addressed | intent_complete | speech_route | 原 routeSpeech 结果 |
  | 开麦第一句「就用 Windows 十一自带画板画一个简笔画机器人」(justOpened) | 0.80 | ready 1.00 | start 1.00 | start ✓ |
  | 第二句同一句 (justOpened=false) | **0.55** | ready 0.99 | start 1.00 | unknown ✗ |
  | 第二句「打开记事本」 | **0.64** | ready 0.99 | start 1.00 | unknown ✗ |
  | 第二句「请帮我打开画板」 | 0.96 | ready 1.00 | start 1.00 | start ✓ |
  | 开麦第一句「打开记事本」 | 0.71 | ready 1.00 | start 1.00 | start ✓（justOpened 放宽；0.71<0.73 已低于阈值） |
  | 半句「就用 Windows 十一自带画板」 | background 0.86 | ready 0.91 | start 1.00 | background ✓ |
  | 闲聊「今天天气不错」 | background 0.99 | wait 0.99 | unknown | background ✓ |
- 结论：**两者叠加，逻辑是主因**——`classify()` 的 `openedMicAt` 只给开麦后第一句 `justOpened` 放宽，之后 `routeSpeech` 要求 `addressed === 'addressed'`（`verdict` 阈值 0.73）；百炼 decision-model 对不带称呼的直接命令 addressed 只打 0.55–0.71 → `unknown` → 界面回「请再说一遍」不发送。半句先说了一次会消耗掉首句放宽 → 再说完整句必被拦。
- 补丁 25 `repatch_21_voice_addressed_tolerant.json`（marker `patched (5.2.7z21 voice addressed tolerant)`，`desktop/dual-brain.mjs` 两处）：
  - `routeSpeech()`：`addressed !== 'addressed'` 时，若 `complete === 'ready'` 且 `route` 存在且非 `unknown` → 直接返回该 route（`background` 仍在最前面先拦）；
  - `decisionReviewer.review()`：`if (!result) { try { await startReview() } catch {} }` —— 决策模型不做定位（补丁 13 只答语音三问）→ `locateTarget` 返回 null → 走视觉回退 `visualReviewer`，两次 deepseek 读数差 >24/18‰ 就抛「两次定位不一致，已取消点击」；现改为仅参考、不取消主路点击。
- 另：「软件崩溃退回启动页」排查——进程 02:12:02 启动至今未重启（Windows 事件日志无崩溃记录），进程级没崩；退回启动页的代码路径是 `exitControl()`（退出按钮 / Esc×2 一秒内 → `session.escape()`→`host.exit()`）→ `configure({...defaults})` → `configure()` 里 `leaving && cfg.mode==='local'` → `launch.show(true)`；`defaults.mode='local'`。待确认是否用户按了 Esc / 退出，或规划器发了 Esc 键动作（`control.observe()` 的硬件 esc 边沿会触发 `escapeSession`）。

## 三十一、退回启动页溯源日志（补丁 26，2026-12-23）

- 背景：用户「软件总是崩溃，退回启动页面」。进程 02:12:02 启动至今未重启（Windows 事件日志无 Application Error），非进程级崩溃。
- 代码路径：只有 `configure({...defaults})` 才会触发 `configure()` 里 `leaving = cfg.desktop && !settings.desktop` → `leaving && desktopFromLaunch && cfg.mode === 'local'` → `launch.show(true, 'desktop')`（`defaults.mode = 'local'`）。能走到这里的调用方：
  - `exitControl()`：`退出` 按钮（`call('exit')`）/ Esc 两次（`session.escape()` 1 s 内两次 → `host.exit()`）；
  - `escapeSession()`：`Control.observe()` 每 16 ms 轮询硬件 Esc 边沿（`current.esc && !prior.esc`）也会进来（规划器发 Esc 按键动作同样会触发）；
  - `control.fault(reason)`：采样循环抛错（「无法监测本机输入，已停止控制」）；
  - `exitDesktopForDisplay()`：`display-added/removed/metrics-changed`（「显示器已变化，已退出桌面控制」）；
  - `suspendCaptureAndBridge(reason)`：托盘 `hideToTray` / `onStopAll`（power-suspend、lock-screen、silent-login-start、quit；托盘默认关 `trayEnabled:false`）。
- 补丁 26 `repatch_22_exit_trace.json`（marker `patched (5.2.7z22 exit trace)`）：`main.mjs` 新增 `traceExit(what)` 追加 `%APPDATA%\Open Skydive\exit-trace.log`（ISO 时间 + 调用方/调用栈），挂在上述 7 处 + renderer `configure(desktop:false)`。下次再退回启动页，看该文件最后一行即可知道是谁触发。

## 三十二、「只打开了画板，后面的活不干了」：无声起拍 3 s 看门狗把任务暂停（补丁 27，2026-12-23）

- 现场：用户「让 sky dive 用画板画鸟，不工作」「只是打开了画板 后面的活不干了」。截屏面板停在「正在听你的新指令」+ 蓝色 ▶。
- 证据：proxy.log 02:33:15–02:33:59 之间走了 2 步（ledger 2 steps），02:33:58 发的第 3 步请求（4920 tok）没有 `cache: hit` 收尾行（被中途 abort）；02:33:52 后再无 `decision-model q=3` 调用（没有人声 final 被判）。
- 原因：`VoiceOnset.push()`（RMS ≥0.015 持续 50 ms 即算起拍）被声音触发 → `turns.onset()` → guard；3 秒看门狗 `holdWatchdogMs=3000` 到点 `expire()` → `reset()` → `guard.active()` 为真（任务还是那个 task/controller）→ `this.takeover()` → `session.takeOver('正在听你的新指令')` → 任务暂停、在途请求 abort。打开画板时的系统声音/噪声都可能触发（mic 常开）。
- 补丁 27 `repatch_23_quiet_onset.json`（marker `patched (5.2.7z23 quiet onset)`，`desktop/duplex.mjs`）：`expire()` 里若 `this.acoustic && !this.current`（纯起拍、一个字的转写都没有）→ `takeGuard()?.` + `guard.release()` + `discardSegment = true` 直接返回，不暂停任务。node 单测：无声起拍只调 release、不调 takeover；有转写的路径不变。

## 三十三、任务提示词走哪个模型 + 「任务模型不工作」复检死循环（补丁 28，2026-12-23）

- 用户问「决策模型同意发送任务后，任务提示词发给哪个模型了」「longctx 的路由有问题还是 skydive 的分派有问题」。
- 查证：语音决策 → 8082 `/v1/decisions`（body.model=decision-model）→ longctx 转百炼 SystemOne；同意后 Open Skydive 发 `POST 8082/v1/chat/completions`，body.model=`deepseek-v4.1-flash-1214`（`.env` CHAT_MODEL）→ longctx `route_for()` 命中目录「百炼 token-plan deepseek」行 → 百炼 token-plan compatible-mode `/chat/completions`。实测（02:41 探针）model=deepseek-v4.1-flash-1214 回复「我是 DeepSeek…」0.5–1.0 s，log 无本地 8080 才有的 `max think` 行；model=qwen4-35b-a3b-q4km 走 8080（log 有 max think / context 16384）但 8080 实际返回 `qwen4-35b-a3b-gsq-iq3s-uncensored-nocvec`（名字对不上）。→ **longctx 路由没错，不是 decision-model 变任务模型**。用户在 longctx 把启用行改成 qwen4-35b-a3b-q4km（02:37:50 重启）只影响未指定模型名的请求；Open Skydive 每次都带 model 名。
- 真正的毛病（skydive 侧）：02:38:19–02:38:46 ledger 停在 2 steps，4924 tok 同尺寸主请求重复 4 次（夹 896 tok 视觉复核），没有执行动作，最后停住。`fastDecision` 下每个输入动作前 `revalidatePlan`→`revalidateAction`；画面有变（relevant）时调用 `checkReplan(fastDecider)`（问题 `needs_replan`）——补丁 13 后 fastDecider 只答语音三问、其余立即 `[]` → verdict 永远 `unknown` → `verdict !== 'keep'` → `revalidateAction` 返回 false → `StalePlan('revalidation')` → `advance()` 允许 stale≤2 重规划 → 第 3 次抛 `staleMessages.body`「界面持续变化，请等画面稳定后重试」。
- 补丁 28 `repatch_24_revalidate_keep.json`（marker `patched (5.2.7z24 revalidate keep)`）：`revalidatePlan` 的 `review` 改成 `vote === 'replan' ? 'replan' : 'keep'`（unknown 当 keep）。

## 三十四、「目标窗口已切换，请确认后继续」→「目标窗口已移动到…」退回启动页（补丁 29，2026-12-23）

- 用户：「报目标窗口已切换 让我确认。我没动鼠标」。exit-trace.log 记到 `02:53:33 exitDesktopForDisplay: 目标窗口已移动到其他显示器或共享区域外，已退出桌面控制，请重新选择屏幕`（control.mjs `assertDisplay`/`verifyTargetInArea` 发现前台窗口 bounds 与共享区域不重叠 → `events.displayLost` → `exitDesktopForDisplay` → configure(defaults) → 启动页）。
- 「目标窗口已切换，请确认后继续」来自 `planning-watch.mjs`：规划等待模型期间每 100–500 ms 采样 `focusToken()`，与 round 开始时的 `initialFocus` 不同 → `stale('focus')` → `StalePlan('focus')` → `session.takeOver('目标窗口已切换，请确认后继续')`。`focusToken() = win.isFocused() ? control.target : control.driver.foreground()`，任务自己点击/激活窗口也会让它变。
- 进度：02:52:22–02:52:52 走完 ledger 0→4 步（补丁 27/28 后首次到 4 步）；之后 02:52:52–02:53:25 ledger 4 反复重规划（5054 tok×3，夹 1026 tok 复核）→ 02:53:33 displayLost 退出。
- 补丁 29 `repatch_25_focus_trace.json`（marker `patched (5.2.7z25 focus trace)`）：`focusToken()` 每次变化写 `%APPDATA%\Open Skydiveocus-trace.log`（token、isFocused、control.target、driver.foreground）。

## 三十五、3 步后「模型没有完成响应」（补丁 30，2026-12-23）

- 现场：03:00 那次（360 桌面退出后）走到 ledger 3 步（SearchHost → explorer → mspaint，画图开了，48.89 s），随后 ledger 3 的 4941 tok 主请求重规划 3 次（03:00:41 / 03:00:46 / 03:00:57，最后一次 99.2% 缓存命中，20 s 才回）→ 报「模型没有完成响应」。
- 出处：`desktop/chat-vision.mjs` —— `choice.message.refusal` 或 `finish_reason` 不在 [stop, end_turn] 或 content 空 → throw。
- 补丁 30 `repatch_26_model_error_trace.json`（marker `patched (5.2.7z26 model error trace)`）：抛之前写 `D:/OpenSkydive_dl/model-error.log`（finish_reason / refusal / usage / content / retriedLength / maxTokens / raw 前 600 字）。
- 另记：03:00:04 longctx 又重启，启用行=本地 qwen4-35b-a3b-q4km@8080（threshold 13926），但 Open Skydive 请求带 deepseek-v4.1-flash-1214 仍走目录 → 百炼 deepseek；skydive 直通模式下「思考级别」不生效（`apply_thinking_level` 遇 `_PASSTHROUGH_MODES` 直接 return）。

## 三十六、2026-12-23 晚间后续改动补充登记（补丁 31–45）

> 表 §一 已列 1–45 项；本节补登记此前只改代码、没写细节的背景与实测。所有条目均为本机专用，未进 PR #215，除非另有说明。

- **补丁 31 / 33（简化启动页 / 去掉连接 API Key 入口）**：用户认为原 GUI「混乱不堪」，要求「更直观更简单的设置流程」「把默认审批档位设成 Turbo，去掉连接 API Key 入口」。`ui/index.html` 的 `<style id="simple-ui-527z27">` 隐藏设置入口、连接表单、API Key 输入、双脑按钮等；`ui/launch.mjs` 的 `preferredAskPolicy()` 固定 `'turbo'`。安全底线仍会为删除/付款/发消息弹确认。
- **补丁 32（本地模型超时 45s→180s）**：07:xx 本地 qwen4 思考回复常 30–90 s，45 s 超时导致「模型 45 秒内没有响应」；`chat-vision.mjs` 改 `AbortSignal.timeout(180000)`，报错文案同步。
- **补丁 34（恢复单脑为默认）**：用户明确「放弃，决策模型用单脑似乎靠谱得多」「之前单脑模式，本地模型也可以顺畅完成任务」。`native-route.mjs` 重新尊重 `options.brain === 'dual'`（撤销补丁 10 的强制双脑），`ui/launch.mjs` 的 `preferredBrain()` 固定 `'single'`。单脑下 `fastDecision=false`，`classify()` 直接返回 null；补丁 19/21/24/25/27/28 仍在文件里，但运行时休眠。`.env` 的 `SKYDIVE_DUAL_DECIDER=decisions` 在单脑下不起作用。
- **补丁 35（绘制笔画签名）**：07:xx 画鹈鹕时「右侧任务栏一直在跳动，任务失败，检测到重复动作」。根因：`describe(draw)` 对所有绘制都只返回「绘制」，`src/session.mjs` 的重复动作闸和 `batchSignature` 全按 `describe()` 比较；第 2 笔坐标不同仍被判重复 → StalePlan(validation) 反复重规划。补丁：`describe(draw)` 带点数 + 首尾坐标。离线 `node --input-type=module` 验证不同笔画签名不同、同笔画相同。
- **补丁 36（GUI 保存模型）**：用户「GUI 还是给我留一个保存模型的界面，方便我换模型」。启动页新增 `#launchModelRow`（当前模型输入框 + 保存按钮），`saveModel` IPC 校验模型 ID（`^[A-Za-z0-9._:/-]+$`、≤160 字）后改写 `resources/app/.env` 的 `CHAT_MODEL=`，同步 `process.env.CHAT_MODEL`、`base.chatModel`、`syncDeciders()`、`configure(defaults,false)`，返回新 capabilities；不收集 API Key。再次启动时由 launcher 读取 `.env`。
- **launcher 未列入补丁编号的改动**：`tools/launch_desktop.py` 新增 `saved_model()`：没有命令行模型名参数时，从 `D:\Open Skydive\resources\app\.env` 读 `CHAT_MODEL=`，读不到才回退 `qwen4-35b-a3b-gsq-iq3s-uncensored-nocvec`。这样 GUI 保存的模型名才能在下次双击启动器时继续生效；`SHA256SUMS.txt` 已同步。
- **补丁 37（流式信封容错）**：stream-error.log 里出现 `... <tool_call>` 包裹和英文 prose 前缀，解析器只认 `{"actions":[` 行首/行尾；`action-stream.mjs` 放宽 openPlain/openFenced/closePlain/closeFenced，信封内部仍严格。离线 5 用例全过（clean/prose/tool_call/fenced/fenced+tool）。
- **补丁 38/39 之前的绘制类故障记录**：本地模型曾一次吐 8 笔 `draw` 被拆包成单点（line validation「线条需要 2 到 100 个点」）、把坐标写成 `[540.542]`（逗号变点）、在 JSON 里塞 `note` 说明；这些是模型输出质量问题，不是软件闸。
- **补丁 41–42（流式容忍裸动作 / 超 8 动作）**：07:14:36Z `stream-error.log` 有 `invalid len=117`，模型输出单个 `{"name":"click",...}` 缺 actions 外壳；07:15:01Z `invalid len=583`，模型一次输出 9 个 drag，解析器 `count>=8` 抛 StreamError。补丁：`candidates()` 收到裸对象时 `modelAction` + notify 一次，complete 时补 `{"actions":[...]}` 给最终校验；`count>=8` 后只保留/执行前 8 个、complete 归一化到 8。`test_stream_tolerant.mjs` 离线 5/5（裸对象、9→8、正常信封）。
- **补丁 43–44（忽略元数据伪动作）**：用户重启后报「未知动作类型」「图画了一半」。`chat_archive/8b2a6880fe261da7.jsonl`（07:27:29）模型输出 `{"actions":[{"name":"key","key":"primary+a"},{"name":"key","key":"delete"},{"name":"note","expectedEffect":"Canvas cleared, ready to draw pelican from scratch"}]}`：`note` 是说明，旧 `modelAction` 走 default 分支抛「未知的动作类型」。补丁新增 `isMetadataAction()`（`note/reason/commentary/thought` 且无 x/y/points/key/text 等动作字段），`parseResult` 过滤、`action-stream.candidates()` 跳过。
- **补丁 45（最终校验剥掉 JSON 前推理文字）**：用户「模型没有返回有效的 JSON 动作，已停止」。`chat_archive/6f5599b59e7f463b.jsonl`（07:34:18）输出 `I'll draw a pelican using Paint. Let me start...` + 空行 + 正常 `{"actions":[...]}`。流式层补丁 37 能读，但最终 `parseResult` 对整段做 JSON.parse → 报「模型没有返回有效的 JSON 动作」。补丁：`parseResult` 若原文不以 `{` 开头，用 `/\{\s*"(?:actions|name)"\s*:/` 找起点、最后一个 `}` 找终点，只解析 JSON 对象。实测 prose + 正常 JSON 均 PASS；`test_stream_tolerant.mjs` 5/5。

## 三十七、GitHub PR #215 追加通用修复（2026-12-23 晚）

- 用户：「将今天后续的补丁上传到 github pr 给 open skydive」。从本机补丁集挑 9 个**不依赖本机路径/配置**的修复，脱敏后推到 fork 分支 `abddba1313-art/open-skydive:mods-0.6.3-reliability`，commit `906cb47f965ec471e8af871d732eaa958179d0b0`（父 `ff8e3aca3c6890e23856ffeff67ccd7715b2e1d1`），PR：https://github.com/Valen-Team/open-skydive/pull/215 。
- 上传项：整句 final 分类、未启动 flow 按整句普通任务提交、addressed 不达标但 complete+route 时放行、视觉复核失败只作参考、无声起拍不暂停、复检 unknown→keep、180s 超时、流式重复按键放行、信封 prose/tool_call 容错 + draw 坐标签名。共 6 个文件、56 行增 / 18 行删；PR body 增加「Follow-up: 9 generic reliability fixes (2026-12-23)」。
- 验证：6 个文件 `node --check` 通过；PR 分支上 `verify_path_test.mjs` 18/18、`retry429_test.mjs` 3/3。未把带 `D:\` 路径的 trace、简化 GUI、单脑默认、模型保存界面进上游。
- 因此 §一「PR #215 只含补丁 1–12」须按时间理解：PR 1–12 是**原补丁集**，另加上述 9 个通用等价修复；本机专用 13–45 仍未进 PR。
- 本地工程目录：`D:\OpenSkydive_dl\_gh\open-skydive-pr`（fork PR 分支克隆）；离线测试脚本副本在 `D:\OpenSkydive_dl\open-skydive-mods`（测试时临时改导入路径，跑完已还原，`SHA256SUMS.txt` 仍全部匹配）。

## 三十八、目标窗口/画布区域精确校验（2026-12-23 晚；补丁 46 已实施）

- 用户要求：「模型在画图界面外乱画，始终无法修正」「让画图动作只落在画板画布里，别再画到工具栏或桌面外，这不是校验的重要意义所在吗？」「给目标窗口的定义做更精细的规范」。
- 现状：**没有**按画布区域拦截绘制；`control.mjs` 的 `assertDisplay()/verifyTargetInArea()` 只校验前台窗口 bounds 与共享区域重叠、指针是否落在窗口/控件中心候选点；`session.mjs` 的 `checkModelStep()` 只校验重复动作/输入变更，不知道 Paint 画布的矩形。所以 drag/draw 坐标可以落在工具栏、桌面、控制条外而不被拦。
- 证据：`D:\Strata\longctx-proxy-2.9\proxy\dumps\1315c793660c6538\000.bin`（07:37:12 请求，currentRequest「用windows 画板 画一个鹈鹕」）：UIA 卡给出 `{"name":"无标题 - 画图","role":"Window","x":501,"y":556,"w":800,"h":800,"id":"u6"}` 和 `{"name":"在画布上使用 画笔 工具","role":"Group","x":501,"y":618,"w":600,"h":590,"id":"u110"}`；后者即画布区域，换算成 0..1000 坐标：x 201..801、y 323..913。该请求模型输出 `draw` 点 x 385..692 / y 190..345，**y 大多在画布上沿之外**。截图 `C:\Users\abd\AppData\Local\Temp\paint_seen.jpg` 可见白色画布约 x 386..1540 px / y 351..982 px（1920×1080），与 UIA u110 换算值一致。
- 后续输出：`chat_archive/8b2a6880fe261da7.jsonl`（07:38:15）模型承认「之前的笔触落在了画布区域之外」，却输出 `<tool_call><function=draw>`（另一个格式错误）；07:38:22 又给了一个 wing 的 draw；07:38:28 直接 `done` 声称画完，但画布空白。
- 原建议的实现方向：在 `desktop/main.mjs` 的 `assessAction()` 或 `host.perform()` 之前新增校验，仅当前台是画图且 UIA 卡有「在画布上使用 … 工具」Group 时按该 Group 的 x/y/w/h 取画布矩形；越界不静默夹取，带反馈重画，连续 2 次降级为错误。

- **实施结果（补丁 46 / 5.2.7z39，2026-12-23）**：放在 `desktop/chat-vision.mjs` 而非 `main.mjs`——那里同时握有 UIA 卡和重规划回路，且能在流式预览到达 driver **之前**拦截。导出 `deskCanvasRect(card)`（Group 名匹配 `在画布上使用|drawing canvas|paint canvas`，中心±半宽高，±8‰ 容差）、`deskCanvasOutside(action, rect)`（`draw.points`、`drag`/`arrow` 起终点）、`deskCanvasFeedback()`。流式 `onStreamAction` 包装器丢弃越界笔画并记录出界点；最终 `parseResult` 后再校验一次：越界 → 把边界和出界点写进 `validationFeedback` 重规划一次，再越界 → `throw Error('画布区域校验未通过：…')`。没有画布 Group 时整条闸关闭（非 Paint 应用行为不变）；工具栏 `click` 不被拦（仍可选工具/颜色）。原证据卡 u110 算出矩形 x 193..809 / y 315..921（净画布 x 201..801 / y 323..913），模型 y=190 的笔画被识别并拦下。
- **补强（补丁 47–48 / 5.2.7z40，同日）**：只拦不解决问题——模型仍要猜绝对坐标。改成给模型一个干净坐标系：system 追加画布说明、user JSON 带 `drawingArea`，`draw`/`drag`/`arrow` 加 `"space":"canvas"` 后按画布自己的 0..1000 网格规划（(0,0) 左上、(1000,1000) 右下），`deskCanvasToScreen()` 在流式候选与最终方案两处映射成截图坐标。局部坐标笔画结构上不可能越界，越界闸退回只兜底截图坐标的旧写法。
- 验证：`repatch_open_skydive.py --check` **60 项** ALL OK；`node --check` 通过；`canvas_guard_test.mjs` **22 passed / 0 failed**、`alias_cardurl_test.mjs` **13 passed / 0 failed**；`readback_locate_test.mjs` 13、`verify_path_test.mjs` 18、`retry429_test.mjs` 3 全过。当前有 Open Skydive 进程在跑，**未替用户重启**，重启后生效。
- **思考数量也归 longctx（5.2.7z44，09:15；3.70-dev 修正）**：Open Skydive 补丁 54 撤销补丁 53 的 `deepseek ? 8192`，主路回到 1400。longctx 3.69-dev 曾按档位预设 max_tokens（low 4096/medium 8192/high 32768），用户定「longctx 里已有思考上限（路由行 max_think），我自己填，不要预设」→ 3.70-dev 删掉预设表，改为把原有「思考上限」对云端路由也生效：`_apply_max_think_cloud()` 按用户填的 T 把 `max_tokens` 抬到 `T + max(512, ceil(T/3))` 并写 `reasoning_budget_tokens=T`；T=0 不动。
- **思考等级归属（5.2.7z43，08:58）**：用户定「思考等级由 longctx 统一控制」。longctx proxy 3.68-dev：`thinking_override_for()` 不再排除 skydive（只留 monitor 直通 + 压缩请求），skydive 模式请求也按 `thinking.json` 档位改写（实测日志 `thinking level -> high (enable_thinking=True, reasoning_effort=high)`）。Open Skydive 侧补丁 53 把 deepseek 主路 max_tokens 1400→8192（截断重试上限 16384）；用 08:48 失败那一步的 dump 经 8082 重放：finish=stop、43.7 s、reasoning 5081 / text 16 tok、输出合法 `click u37`（8192 够用）。
- **DeepSeek 无响应（补丁 52 / 5.2.7z42，08:49）**：换 `deepseek-v4.1-flash-1214` 后跑到 ledger 4（开画图）后，08:48:38 首答流式被 length 截断 → 缓冲重试 08:48:48 仍 length：usage `completion 2800 / reasoning 2800 / text 0`，`model-error.log` 记 `finish="length" retriedLength=true maxTokens=2800` → 抛「模型没有完成响应」。探针（8082 直打，2026-12-23）：`reasoning_effort=low` 会有 reasoning，`none` 或 `enable_thinking:false` 时 0.4–0.5 s 出正文且 reasoning_tokens=0；max_tokens 8192/32768 均被接受（之前 400 只是探针消息里没有 json 字样）。主路改 `reasoning_effort: "none"`，截断重试上限 3200→8192。
- **实机翻车与补丁 49–51（5.2.7z41，2026-12-23 08:30）**：用户直接启动 `Open Skydive.exe`（不经 launcher）后画「老头头像」，11 步（开画图+头轮廓 7 段 drag）后报「未知的动作类型」。查 `proxy.log` 与 `proxy/dumps`：整轮请求 `ui-card: N controls (uia)` 都是代理旧式注入（无 `ui-card(provided)`），dump 里 `uiControls` 无 id/w/h、无 `drawingArea`、system 无 `DESK_CARD_SYS`/`DESK_CANVAS_SYS`——`.env` 只被 `loadConfig` 读成对象，从不写 `process.env`，直启时 `SKYDIVE_UI_CARD_URL` 为空 → 卡片/画布闸/画布坐标系全部没启用。另：模型某次流式输出含 `action()` 不认识的动作名（重放同请求 9 次全是合法 drag，无法事先复现；原文没落盘）。补丁 49 由 chat 地址推导 `/desk/card`；补丁 50 把未知动作名归一（ellipse/circle/rectangle/line/curve/dot/undo 等 → draw/key）；补丁 51 把被拒动作与最终解析失败的模型原文记进 `stream-error.log`。


## 三十九、2026-12-23 补充登记：画布校验 → DeepSeek/qwen3.8-flash 容错 → 面板固定（补丁 47–60 + 配套 longctx/GUI/系统设置）

> 本节把 §三十八 之后到 10:17 的全部改动按时间/问题逐条记全；补丁表（§一）里已有 46–60 行摘要，这里是细节与证据。

### 39.1 画布局部坐标系（补丁 47–48 / 5.2.7z40，`repatch_41_canvas_space.json`，08:1x）
- 用户指出「只拦不能完成任务」。`desktop/chat-vision.mjs` system 追加 `DESK_CANVAS_SYS`（说明画布网格），user JSON 带 `drawingArea{x,y,w,h}`（中心+尺寸，0..1000）；`src/actions.mjs` `action()` 保留 `draw`/`drag`/`arrow` 的 `space:"canvas"` 标记。
- `deskCanvasToScreen(a, rect)` 在流式 `onStreamAction` 与最终 `parseResult` 两处把局部坐标映射成截图坐标（`x = cx + (v/1000 - 0.5)*w` 等），映射后删 `space` 标记。局部笔画结构上不可能越界；越界闸（补丁 46）只兜底旧的截图坐标写法。
- 测试：`canvas_guard_test.mjs` 扩到 22 条（500,150 → 屏幕 501,412；drag 两端 201/801；drawingArea 注入；非 Paint fail-open）。

### 39.2 直启取卡 + 未知动作类型兜底（补丁 49–51 / 5.2.7z41，`repatch_42_action_alias.json`，08:30）
- 现象：用户直接启动 `Open Skydive.exe`（不经 launcher）画「老头头像」，11 步后报「未知的动作类型」。证据：`proxy.log` 全部是 `ui-card: N controls (uia)`（旧式注入，无 `ui-card(provided)`），请求 dump `uiControls` 无 id/w/h、无 `drawingArea`、system 无 `DESK_CARD_SYS`/`DESK_CANVAS_SYS`。根因：`.env` 只被 `loadConfig` 读成对象、**不写 `process.env`**，直启时 `SKYDIVE_UI_CARD_URL` 为空 → 卡片/画布闸/画布坐标系全没启用。（同一卡同请求重放 9 次均为合法 drag，未知动作名当时未复现，原文未落盘。）
- ① `/desk/card` 兜底：`SKYDIVE_UI_CARD_URL` 未设且 chat 地址是 loopback 时，由 `new URL(chatUrl).origin + '/desk/card'` 推导（`deskFetchUiCard(signal, chatUrl)`）；② 未知动作名归一：`src/actions.mjs` 新增 `actionAlias()`，`ellipse/circle/oval`、`rectangle/rect/box`、`line/curve/polyline/stroke/arc`、`dot/point`、`undo/redo` → `draw` 或 `key`（`ellipse` 生成 25 点、`rectangle` 5 点闭合等）；真未知仍抛「未知的动作类型」；③ 日志：流式 `modelAction` 失败写 `stream-error.log` 为 `action-error <msg> raw=…`，最终 `parseResult` 失败写 `final-parse-error`。
- 测试：新 `alias_cardurl_test.mjs` 13 passed（含无 env 从本地模拟 chat URL 推导 `/desk/card`、id 卡+drawingArea 注入、space=canvas 映射、真未知仍报错）。

### 39.3 DeepSeek 思考模型系列（补丁 52–54 / 5.2.7z42–44，`repatch_43/44/45`，08:49–09:15）
- 补丁 52（`repatch_43_deepseek_nothink.json`）：切到 `deepseek-v4.1-flash-1214` 后第 6 步报「模型没有完成响应」。`model-error.log` 08:49:08Z：`finish="length"`、`completion 2800 / reasoning_tokens 2800 / text_tokens 0`、`retriedLength=true maxTokens=2800`。根因：`reasoning_effort=low` 把 1400→2800 的 max_tokens 全花在 reasoning。改主路 `reasoning_effort: "none"`（8082 探针实测 `none`/`enable_thinking:false` 0.4–0.5 s 出正文、reasoning 0；`low` 会思考；max_tokens 8192/32768 均被接受），两处截断重试上限 3200→8192。
- 补丁 53（`repatch_44_deepseek_budget.json`）：用户指出 Open Skydive 给的思考 token 太少。主路 deepseek max_tokens 1400→8192、截断重试 8192→16384。**注意**：其 marker 后来被改为 `Math.min(16384, Math.max(768, maxTokens * 2))`（因为补丁 54 撤销了 `deepseek ? 8192` 那行，原 marker 注释不再存在）。
- 补丁 54（`repatch_45_thinking_handoff.json`）：用户定「思考等级/数量都交 longctx」。撤销 `deepseek ? 8192 : 1400`，Open Skydive 主路回到统一 `max_tokens: shortReview ? 192 : 1400`；思考预算完全由 longctx 按档位/「思考上限」下发。
- 配套 longctx（详见 39.6）：3.68-dev 思考档位统一闸不再排除 skydive；3.69-dev 曾按档位预设 max_tokens（low 4096/medium 8192/high 32768）；3.70-dev 删掉预设表，改云端也认用户填的「思考上限」（路由行 `max_think`）。

### 39.4 qwen3.8-flash 画图行为与三处容错（补丁 55、58、59、60；`repatch_46/48/49/50`，09:52–10:17）
- **补丁 55（5.2.7z45，`repatch_46_draw_no_clear.json`，`desktop/vision.mjs`）**：09:45 轮（thinking low，9 轮 65 s）日志 completedActions 拍到第 4/6/7 步 `draw` 椭圆（外轮廓、重描、内脸/眼眶），并反复点铅笔工具 `(253,244)`；第 8 步同点重复点击被 session 重复闸拦下（`validationFeedback: "This click repeats a recent click at the same spot..."`），随后它清空画布重画（`primary+a`+`delete`）。prompt 追加：**禁止清空/删除整张画布（禁 primary+a+delete、禁全选删除、禁从头重画），画错只许 primary+z 撤一步；uiControls 状态栏已显示激活的工具（`在画布上使用 X 工具`/`on:true`）直接用，已激活工具不重复点**。
- **关键发现（补丁 58 的起因）**：10:08 轮 completedActions 12 步全是 `draw` 多点多段折线（眉毛、鼻子、胡子等）。`draw/mark/arrow/clear` 在 `src/actions.mjs` 属 `visibleOnly`，`control.mjs:656` 只 `events.overlay(a)` 后 return——**只在 Open Skydive 透明「屏幕标注」层画线，不是真实鼠标/键盘输入**，Paint 画布始终空白。用户看到「鼠标没动、图一直在变」即此；09:45 轮所谓「画了又删」也是标注层上的线与清除，不是 Paint 内容。用户原话「感觉不对啊」。
  - **补丁 58（5.2.7z47，`repatch_48_paint_with_drag.json`，`desktop/vision.mjs`）**：prompt 追加 Painting clause——`draw/mark/arrow/clear` 只是标注、不是真输入，不能拿来画内容；实际画图先确认画笔/形状工具激活，用 `drag {x,y,x2,y2}` 逐段画（一条边一个 drag，逐点串接；闭合形状先选形状工具拖包围盒），下一帧核实笔画。
- **补丁 59（5.2.7z48，`repatch_49_envelope_trailing.json`，`desktop/action-stream.mjs`）**：10:13:20Z `stream-error.log`：`invalid len=368 tail` 显示 4 个 `drag` + 顶层 `"note"`/`"expectedEffect"`（写在 actions 数组之后同一 JSON 对象里）。JSON 合法、drags 已流式执行，收尾 `closePlain` 只认 `]}` → 判「模型流式响应无效」。`closePlain`/`closeFenced` 放宽为 `^\s*\]\s*(?:,[\s\S]*)?\}\s*(?:<\/tool_call>)?\s*$` / `…\}```\s*(?:<\/tool_call>)?\s*$`；离线同形状响应实测接受 2 个 drag。
- **补丁 60（5.2.7z49，`repatch_50_note_text_metadata.json`，`src/actions.mjs`）**：10:16:53Z `stream-error.log`：`action-error 未知的动作类型 raw={"name":"note","text":"老头面部已加眉毛和嘴；胡须用黑色线条表现(白底白须不可见)，下一步可加头发/帽子"}`。旧 `isMetadataAction` 把 `text` 当作动作 payload 键，`{name:'note',text:...}` 没被过滤掉 → `action()` 报未知动作类型。改为检查 payload 时忽略 `text`（`note`+`text` 丢弃；`note`+`x` 等仍按动作报错）。离线流式+终验同形状响应只执行 drag。

### 39.5 浮动面板固定 + 任务栏「跳动」真因（补丁 56–57 / 5.2.7z46，`repatch_47_panel_fixed.json`，09:53–10:06）
- 现象：用户「右侧任务栏一直在跳动」「整个屏幕的坐标都在晃动」。实测（12 s/50 ms 采样）：Open Skydive 面板窗口位置 `(1394,14)` 不变，但**高度 171↔200↔215 来回跳**——渲染层 `ResizeObserver` 在状态文字变化时 `call('layout', h)`，`main.mjs case 'layout'` 执行 `win.setBounds({...bounds, height})`；此外 `control.mjs dodgePanelFor()` 会在目标被面板挡住时移动面板（`movePanel` 也会）。
- **补丁 56（`desktop/main.mjs`）**：`const PANEL_FIXED_HEIGHT = 245`；`positionPanel()` 改 `height: Math.min(PANEL_FIXED_HEIGHT, workArea.height)`；`case 'layout'` 整个改 `break`（不再 resize）。
- **补丁 57（`desktop/control.mjs`）**：`dodgePanelFor()` 第一行直接 `return`（面板永不躲让/移动，`movePanel` 失效）。`control.mjs` 同时补进 `originals-0.6.3/`（原文件）与 `patched-0.6.3/`。
- 之后 50 s 采样确认面板全程 `(1394,14) 510×245` 零变化。
- **任务栏跳动的真凶**：逐帧 diff 显示变化集中在屏幕右下角任务栏（约 3000 像素/秒），放大截图为 `上午10:06:42` **Windows 时钟带秒**：注册表 `HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced\ShowSecondsInSystemClock = 1`，每秒刷新导致整条任务栏重绘。已改 `0` 并重启 explorer.exe（Kill+Start）；重启后截图时钟为 `上午10:09`（无秒）。恢复方法：把该值改回 1 后重启资源管理器/注销。附带影响猜测（未单独验证）：截图每秒都变，可能干扰 Open Skydive 的界面稳定性/变化判断。
- 右上面板背后可见的深色条（`12月23日 星期三 丙午年冬月十五` + `截屏 工具管理`）与紫色装饰属于 explorer 的 UWP `ApplicationFrameWindow`，不是 Open Skydive/longctx 绘制，位置不动。

### 39.6 配套 longctx proxy / GUI / 配置改动（`D:\Strata\longctx-proxy-2.9`，2026-12-23 08:58–09:34）
- **proxy 3.68-dev**：`thinking_override_for()` 排除条件 `TASK_MODE in _PASSTHROUGH_MODES` → `TASK_MODE == "monitor"`（skydive 直通档也受统一思考档位管辖；压缩请求照旧豁免）。`test_v2_units` 中 skydive 用例改为「3.68 skydive 也统一思考档（== 'high'）」+「monitor 仍不统一」。
- **proxy 3.69-dev**：临时加 `THINKING_BUDGET = {"low":4096,"medium":8192,"high":32768}` + `apply_thinking_budget()`，按档位改写云端 max_tokens；用户随后否决「不要预设」。
- **proxy 3.70-dev（最终形态）**：删掉预设表与 `apply_thinking_budget()`；新增 `_apply_max_think_cloud(body, tag, t, raise_max=True)`，云端路由也认 GUI「思考上限」（路由行 `max_think` / 全局 `PROXY_MAX_THINK`）：`max_tokens = T + max(512, ceil(T/3))`（仅当客户端值更小才抬）、写 `reasoning_budget_tokens = T`，日志 `max think 8000: max_tokens 1400 -> 10667 (云端，思考上限 8000)`；T=0 不动。探针：百炼 deepseek-v4.1-flash-1214 接受 `reasoning_budget_tokens`（200）。
- **proxy 3.71-dev（最终形态）**：`_llm_settings()` 在 `_PASSTHROUGH_MODES`（monitor/skydive）且 profile 未配压缩模型时直接返回 `("", "", "")`，不再回落到 `~/mcp-longctx-lab/longctx-mcp/cherry-studio-mcp.json`；启动日志 `longctx model: 未配置（直通档不调用压缩模型）`。
- **GUI 5.2.7**（`app-src/main.py`，`APP_VERSION` 5.2.6→5.2.7，用 `gate_build.py longctx-proxy-gui-5.2.7` 打包 → `app/longctx-proxy-gui-5.2.7.exe`，12,637,668 B；桌面快捷方式 `E:\360MoveData\Users\abd\Desktop\longctx-proxy-gui-5.2.6.exe.lnk` 改指 5.2.7 并改名 `…5.2.7.exe.lnk`）：
  - 压缩模型字段（API 链接 / API Key / 模型官方名称 / 价目链接 / 并发路数 / 额外参数 / 本地模型）整体收进 `self._comp_fields` 子框；`测试连接`/`获取价目` 收进 `self._comp_test_row`。
  - 新增 `_apply_comp_fields_visibility()`：`_task_mode_key ∈ {skydive, monitor}` 时 `grid_remove` / `pack_forget` 隐藏（直通档不调用压缩模型）；其他档照旧显示。在 `_on_task_mode_change()` 内调用。
  - 启动窗口已截图确认：skydive 档只剩列表/列表名称/任务模式/任务模型，压缩模型字段不见。
- **profiles.json**（备份 `app/profiles.json.bak-pre-nocompress-20261223`）：「Open Skydive 流式」行清空 `base_url` / `api_key` / `model` / `extra_json` / `pricing_url`，`task_mode=skydive` 保留。
- **配置值**：`thinking.json` 调试期间 high→none→high→low（10:16 时为 low）；`targets.json` 启用行「百炼 token-plan qwen3.8-flash」`max_think=10000`（用户自填）；Open Skydive `.env` `CHAT_MODEL` 期间为 deepseek-v4.1-flash-1214 / qwen3.8-flash。
- **测试**：`test_v2_units.py` 里 21 条写死 `PROXY_VERSION = "3.66-dev"` 改为动态 `f'PROXY_VERSION = "{proxy.PROXY_VERSION}"'`；30 条写死 `APP_VERSION = "5.2.6"` 改 5.2.7；3.69 预算判据换成 3.70 云端 max_think 四条 + 删预设表检查。全套 **1229 passed / 0 failed**（`gate_build` 门槛通过）。

### 39.7 最终验证与现状
- `python -X utf8 repatch_open_skydive.py --check` → **result: ALL OK**（60 项）；改动文件 `node --check` 通过。
- 离线回归：`canvas_guard_test.mjs` 22、`alias_cardurl_test.mjs` 13、`readback_locate_test.mjs` 13、`verify_path_test.mjs` 18、`retry429_test.mjs` 3，全部 0 failed。
- `SHA256SUMS.txt` 共 103 行，`sha256sum -c` 全 OK（含 originals/patched 的 `control.mjs`、新 `repatch_44`–`repatch_50` JSON、测试脚本）。
- 待生效：Open Skydive 须重启加载补丁 58–60（最近几次修改在 10:13–10:17 写入，当时应用还在运行旧代码）；longctx 代理 3.71-dev 需重新启动（会话中多次启停，最终形态以文件为准）；资源管理器已重启，任务栏时钟无秒。
- 以上 46–60 及 proxy 3.68–3.71/GUI 5.2.7 均为**本机专用**，未进 PR #215。


### 39.8 GitHub PR 归档（2026-12-23 10:30–10:50）
- **PR #215 已被维护者 Liuziyu77 关闭**（2026-12-23T02:44:12Z）：理由是 proxy integration、click retries、action batching 三块混在一个 PR 里无法验证，「a focused PR for the 429 backoff would be welcome」。原 12 补丁说明仍留在 #215。
- **新开 PR #221**（OPEN）：https://github.com/Valen-Team/open-skydive/pull/221 ，分支 `abddba1313-art/open-skydive:fix/paint-canvas-guard`，head commit `e5847c71442bba882e663da54dedba404c92fb7d`，基于最新 upstream main `eb84f37`（重新移植，不再带 #215 的 proxy/retry/batching）。
- 内容（7 文件）：`desktop/chat-vision.mjs`（画布护栏 + `space:"canvas"` + `/desk/card` 回退 + `drawingArea` + `reasoning_effort:"none"` + 截断重试 16384）、`desktop/action-stream.mjs`（流式跳过 note/reason/commentary/thought + 顶层标量尾字段）、`src/actions.mjs`（绘制动词别名 + 元数据忽略 text + 保留 space）、`desktop/vision.mjs`（禁清空画布/禁重复点激活工具/用 drag 真画）、`desktop/main.mjs`（面板固定 510×245）、`tests/providers.test.mjs`、新增 `tests/canvas-guard.test.mjs`；相关 6 个测试文件 72 passed / 0 failed。PR 正文写明需搭配 longctx（skydive 档 `/desk/card`，无卡片时 fail-open）、开发测试模型 DeepSeek V4.1 Flash (1214) + Qwen4 Max。
- 临时推送/移植脚本（`_tmp_api_push.py`、`_tmp_pr2/`）已删除；本地 clone `D:\OpenSkydive_dl\_gh\open-skydive-pr` 分支 `mods-0.6.3-reliability` 未动（远端该分支仍指向旧提交 c5b0106）。

## 四十、PR #215 拆分重提（2026-12-24）

- 背景：维护者 Liuziyu77 关闭 #215 时点名 proxy integration、click retries、action batching 三块混在一起无法验证，并要求拆成聚焦 PR；429 退避已在 #244 合并，画布护栏/绘制纪律/固定面板/输出容错已在 #221 合并。本轮把 #215 剩余内容按主题拆成 9 个独立 PR（全部基于当时 upstream main `52e78fe`，fork `abddba1313-art/open-skydive`）。
- 本地 clone：`D:\OpenSkydive_dl\_gh\open-skydive-pr`（已 unshallow，remote `upstream`=Valen-Team、`origin`=fork）。

| PR | 分支 | head | 内容 | 测试 |
|---|---|---|---|---|
| #289 | `fix/action-batching` | `04a4cfaa` | `src/session.mjs` `oneInteraction` 允许同屏连续 click/drag 或同类 scroll/key 一批（≤8，发送键仍截断）；`desktop/vision.mjs` prompt 允许多个独立同屏动作 | 新增 `tests/action-batching.test.mjs` 4 项；相关 200 passed |
| #290 | `fix/tool-tile-click-retry` | `aa37bd0d` | `src/session.mjs` 工具类控件（Button/ListItem/RadioButton）同点点击允许一次重试，第三次仍拦；`assertNextStep` 传 `controls` | 新增 `tests/click-retry.test.mjs` 4 项；相关 235 passed |
| #291 | `feat/ws-hub-transport` | `f67508cf` | `desktop/chat-vision.mjs` `SKYDIVE_WS_HUB` 持久 WebSocket 多路复用（head/chunk/end/error，base64），abort 发 cancel | 新增 `tests/ws-hub-transport.test.mjs` 2 项；相关 37 passed |
| #292 | `feat/ui-card-controls` | `d66a994f` | `desktop/chat-vision.mjs` `/desk/card` 控件投影为 uiControls（id/name/role/x/y/w/h + 可选 on/value），支持 `target:"u7"` 按 id 解析；`tests/canvas-guard.test.mjs` stream=true 断言改为只发文档化投影 | 新增 `tests/ui-card-controls.test.mjs` 4 项；14 passed |
| #293 | `feat/readback-locate` | `d26eba18` | `desktop/chat-vision.mjs` done 前 UIA 回读校验（Document/Edit 值、计算器算术）+ 定位器兜底（`X-Desk-Role: locate`，`SKYDIVE_DRAW_URL` 画框，按候选 id 重规划）；**叠在 #292 上**，第一个 commit 是 #292 | 新增 `tests/readback-locate.test.mjs` 4 项；18 passed |
| #294 | `feat/risk-guardrail` | `f3231d5a` | `desktop/chat-vision.mjs` 第二路风险护栏（`X-Desk-Role: verify`，6 s，`X-Desk-Paths` 1/2，`SKYDIVE_DESK_VERIFY=auto/on/off`），allow=false 拦整批，流式动作先扣留，失败放行 | 新增 `tests/risk-guardrail.test.mjs` 5 项；58 passed |
| #295 | `fix/stream-output-tolerance` | `9753d33e` | `src/actions.mjs` `fixDragEndKey`、`describe(draw)` 点签名、`parseResult` 剥 prose；`desktop/action-stream.mjs` prose/`</tool_call>` 容错、流式重复 key 放行（fenced 仍严格）；`desktop/chat-vision.mjs` 超时 45→180 s | 新增 `tests/stream-output-tolerance.test.mjs` 5 项；58 passed |
| #296 | `fix/voice-turn-fixes` | `d2bcf1fa` | `desktop/main.mjs` 只在 final 分类语音、unknown replan 保留计划；`desktop/duplex.mjs` 未启动 flow 时整句提交 | 相关 203 passed |
| #297 | `fix/viewport-1080p` | `d59be44a` | `src/viewport.mjs` 截图上限 1440×960 → 1920×1080；`tests/capture.test.mjs` 同步期望值 | 53 passed |

- **未提交的 #215 内容**：
  - 3 个语音后续修复（宽松 `addressed` 路由、视觉二次复核仅建议、静音 onset 释放 hold）——每个都会把上游现有测试守的安全行为反过来（`tests/dual-brain.test.mjs`、`tests/duplex.test.mjs` 失败），未提 PR；若仍要，需连测试与理由一起改。
  - 两个小项未单独提：#215 的七条通用纪律 prompt（`desktop/vision.mjs`）、settle 延时减半（`desktop/main.mjs`）。
- 拆分过程注意点：`feat/ui-card-controls` 曾 amend（补 `on`/`value` 投影）并 force-push；`feat/readback-locate` 基于 amend 后的 `d66a994f` 重建。`gh pr create` 首次因 GitHub 连接超时失败，重试推送后成功。

## 四十一、本地升级到 Open Skydive 0.6.4 + 补丁重打（2026-12-24）

- 安装包：`D:\OpenSkydive_dl\Open-Skydive-0.6.4-windows-x64.exe`（297,778,306 字节，sha256 `26eb2c4cf972bbe144e7e72c5966180984798a8be9051237a7776ab4e8cb0820`，ghget 下载并校验 OK）；静默安装到 `D:\Open Skydive`（PowerShell `Start-Process /S /D=D:\Open Skydive`）。`resources/app/.env` 保留原样；旧 0.6.3 全量备份在 `D:\OpenSkydive_dl\_backup_app_0.6.3_patched`。
- 首次对 0.6.4 跑 `repatch_open_skydive.py --check`：30 项可直接打（TODO），42 项原文不匹配（FAIL）。
- 30 项直接打上后（OK=39 / FAIL=33）；其余 33 项用三路合并（base=originals-0.6.3，ours=patched 0.6.3 备份，theirs=v0.6.4）逐文件手工解冲突：`desktop/chat-vision.mjs`（6 冲突，重写主循环：0.6.4 内置 bounds/mapCanvas/retriedCanvas + 本地 ws hub/核对路/卡片/回读定位/180s 超时/deepseek 无思考/错误日志）、`desktop/action-stream.mjs`（5）、`desktop/main.mjs`（7）、`ui/app.mjs`（6）、`src/actions.mjs`（2）、`ui/launch.mjs`（2）、`desktop/native-route.mjs`（1）、`src/safety-floor.mjs`（1）；`desktop/duplex.mjs` 无冲突直接合并。
- 3 项对不上的处理：
  - 「决策模型不管风险」：0.6.4 把 assessAction 重构为 `createActionAssessor → checkRisk`，改为在 `desktop/dual-brain.mjs` `checkRisk` 里直接返回（不再问决策模型），`repatch_15_no_decision_risk.json` 已按 0.6.4 原文改写。
  - 「画布精确校验（5.2.7z39）」：0.6.4 已含 #221 的画布护栏（`deskCanvasRect/deskCanvasOutside/paintBounds`），`repatch_40_canvas_guard.json` 移入 `_obsolete_0.6.4/`。
  - 「画布局部坐标系（5.2.7z40）」：0.6.4 已含 #221 的 `space:"canvas"` + `mapCanvas`；`repatch_41_canvas_space.json` 删掉 chat-vision 那条，只留 `src/actions.mjs` 的 space 标记保留。
- 结果：`python -X utf8 repatch_open_skydive.py --check "D:\Open Skydive
esourcespp"` → **result: ALL OK**；15 个 .mjs 全部 `node --check` 通过。归档新增 `originals-0.6.4/`、`patched-0.6.4/`（各 16 文件），`SHA256SUMS.txt` 重生成 135 行全 OK。
- 待生效：Open Skydive 需重启加载 0.6.4 + 补丁（安装时应用未运行）。
- longctx 去留（同日）：提示词类「规范」在 longctx 侧（`_UI_CARD_SYS`、`_UI_CARD_VERIFY_SYS`、`action_norm`）已被 Open Skydive 本地补丁覆盖（`DESK_CARD_SYS`、`DESK_VERIFY_SYS`、`DESK_LOCATE_SYS`、七条纪律；longctx 6189 行已注明自带 uiControls 时原样保留不覆盖），可关；仍要留的是数据面：`GET /desk/card`（画布护栏/uiControls/回读都取它）、`POST /desk/draw`（定位画框）、可选 `proxy/desk_hub.py`（8084 WS hub）、8082 模型转发/直通档。
- 追加（同日）：`repatch_51_checkpoint_hard_limit.json`（5.2.7z50）把 `src/session.mjs` 的 `ROUNDS_PER_CHECKPOINT` 20→60、`STEPS_PER_CHECKPOINT` 60→180（=硬上限 `MAX_ROUNDS`/`MAX_STEPS`），中途不再暂停确认，只留硬上限；已打并归档 `patched-0.6.4/src/session.mjs`。
- 追加（同日，用户反馈“60 步远远不够”）：`repatch_51_checkpoint_hard_limit.json` 升到 5.2.7z51，硬上限 `MAX_ROUNDS` 60→1000、`MAX_STEPS` 180→3000（检查点常量同值，仍不中途暂停）；已打并归档 `patched-0.6.4/src/session.mjs`，重启 Open Skydive 生效。

## 四十二、0.6.4 改进与缺口核查（2026-12-24，用户要求“研究 0.6.4 还有哪些不足”）

- 基线：upstream `v0.6.3..v0.6.4`（38 提交、139 文件、+19,816/−1,824；0.6.4 于 2026-12-23 发布）。
- 0.6.4 改进（对本机相关）：① 实时语音新链路 `desktop/live/`（#169/#130/#205/#211）：Gemini Live / OpenAI Realtime / Qwen Realtime，打断后重新观察+复核，暂停面板三选一；② Windows UIA 校验与并发（#203）、Win11 缩放误接管（#209）、审批面板焦点（#201）；③ 输入验证器 `windows-input-verifier`（#206，打断续打不重放）；④ 画布护栏/绘制纪律/固定面板/输出容错（#221，已并入本地）；⑤ Turbo 单次发送、双脑 Turbo 审批（#284/#280/#208）；⑥ 离线语音包与热词（#279）、中文自纠（#185）、预算上限（#274）；⑦ 本地模型建议（#273）、Codex 推理/自定义端点（#194）。
- 缺口（上游仍留、本机靠补丁或仍不可用）：
  1. 硬上限 60 轮/180 步、检查点 20/60 未进上游 → 本地补丁 5.2.7z51（1000/3000，不中途暂停）。
  2. 主路超时硬编码 45 s（`desktop/chat-vision.mjs` TimeoutError 文案）→ 本地 180 s（5.2.7z29）。
  3. `max_tokens` 1400、截断翻倍上限 3200，且 deepseek 走 `reasoning_effort:'low'`（仍思考）→ 本地 8192/16384 + `'none'`（5.2.7z42/44）。
  4. 千问 Live 地址锁死官方域名：`desktop/live/config.mjs` 确有 `QWEN_REALTIME_URL` 覆盖入口（:6），但只接受与官方 consoleEndpoint 完全相等的值（:8 否则 throw）；且缺 `DASHSCOPE_WORKSPACE_ID` 直接返回 null（:11，光有 API key 开不了）→ 无法接 longctx/本地；Live 语音与本地单/双脑规划器完全不通。**「本机语音仍不可用」是推断、非 0.6.4 实测**：依据=地址锁+本机没有 realtime 音频 WS 服务；12-22「未跑通」是旧链路结论，0.6.4 live 是新链路，定论需重测（待验；longctx §9.36 同记）。
  5. 双脑风险护栏（PR #294）与本地画布/卡片/回读补丁未合上游；画布护栏只认本地 `/desk/card` 画布描述，无它则越界校验不生效。
  6. Windows 安装包未签名（0.6.4 README 明示）。
- 上游已修、本机自动受益：Windows UIA 校验/并发、缩放误接管、审批焦点、打断续打、SSE/慢截图容错、快捷键冲突归一化。
- 复审补注（2026-12-24，用户问「总结你认可吗」后补入）：
  - 证据口径：本节是静态代码审查，不是测试报告；回归测试一次没跑，`--check ALL OK` 只保证补丁套得上、不保证与 0.6.4 新代码无行为冲突。
  - 「不足」分两类：地址锁（config.mjs:1 注释明说防 DashScope 凭据外泄）、60/180 上限、45 s 超时是上游有意的保守设计（云端小模型默认），不是 bug，只对本地大上下文场景算缺口；真正算上游欠账的是 #294 未合、安装包未签名。
  - z51 自身风险（原总结未标）：检查点=硬上限拆掉防跑飞的中途刹车——原来跑飞 20 轮即被检查点拦下人工确认，现在烧满 1000 轮才停，单次跑飞代价 50 倍；本机 qwen4 非思考模式有重复死循环前科（2026-12-05，待验）→ 长任务必须开思考模式。软刹车（连续 N 轮无进展才暂停）未做，需要时另立补丁。


## 四十三、0.6.4 画图定位偏差修复：补丁 z59–z64（2026-12-25）

- 背景：qwen4 本机双脑（实际以 `fastDecision=true` 跑，planner 请求带 `stepVerification:true`）在 Windows 画图时椭圆/光芒被画布右边界裁掉。根因：0.6.4 的 `paintBounds()` 在 dual / fastDecision 下直接返回 null → planner 拿不到 `drawingArea` / canvas 坐标系，只能按整屏 0–1000 估坐标（椭圆落 x 440–760，画布右界约 740 → 右侧被裁）。
- 新补丁（存档 `repatch_59_canvas_dual.json` … `repatch_64_canvas_geometry.json`，均已打入 `D:\Open Skydive\resources\app` 并同步 `patched-0.6.4/` 镜像）：
  | 编号 | 文件 | 改动 |
  |---|---|---|
  | z59 `repatch_59_canvas_dual.json` | `desktop/chat-vision.mjs` | `paintBounds` 条件去掉 `config.brain === 'dual'` 排除；卡片拉取超时 1500→5000 ms（对齐 z56） |
  | z60 `repatch_60_canvas_dual_fast.json` | `desktop/chat-vision.mjs` | `paintBounds` 条件再去掉 `config.fastDecision` 排除（双脑实际 fastDecision=true，z59 单独不够） |
  | z61 `repatch_61_card_displayid_optional.json` | `desktop/chat-vision.mjs` | `/desk/card` 响应无 `displayId`（longctx 只回 `{controls}`）时不再当不匹配抛错（修「无法安全读取本机画布范围」） |
  | z62 `repatch_62_canvas_space_target.json` | `src/actions.mjs` | `space:"canvas"` 动作附带 `target`/`observationId`（qwen4 带 u106）时丢弃，不再报「动作包含未解析的目标标识」 |
  | z63 `repatch_63_ws_chunk_guard.json` | `desktop/chat-vision.mjs` | ws hub `chunk()`：controller 已关（超时/中止）后迟到 chunk 的 enqueue 用 try/catch 吞掉并置 `finished=true`（修主进程 `ERR_INVALID_STATE: Controller already closed` 弹窗） |
  | z64 `repatch_64_canvas_geometry.json` | `desktop/chat-vision.mjs` | 画布几何提示：`canvasInstructions` 补各向异性说明（x 跨 widthPx、y 跨 heightPx，canvas 单位的正圆≠屏幕正圆）、圆拖拽公式 `(cx ± R*1000/widthPx, cy ± R*1000/heightPx)`、8 方向光芒配方；`userPayload.canvasGeometry` 从 PNG IHDR 读 widthPx/heightPx（`readUInt32BE(16/20)`），给 `circleExample`（中心 [500,500]、radiusPx 140）与 `raysExample`（内 175 / 外 245，8 条 drag） |
- 工具：新增 `tools/regen_sha256sums.py`（遍历 mods 目录、跳过 `__pycache__`/`.pyc`/`SHA256SUMS.txt`、保留旧条目、打印 CHANGED/MISSING）；`sha256sum -c SHA256SUMS.txt` → **154 条 0 bad**。
- 实测：z59–z63 后「画太阳」12 步 182.36 s 完成（196,951 tokens），椭圆在画布内（屏 637–915 × 670–813），光芒都在画布内、无裁切；z64 几何提示后复测太阳仍是 2:1 椭圆、光芒散乱、300 s 未完成 → 空间精度属模型能力问题，提示不解决。
- 上游调研（Valen-Team/open-skydive，main 0.6.5，2026-12-24）：`paintBounds` 仍排除 dual/fastDecision、超时仍 1500 ms，PR #221 画布守卫只做单脑；issues/discussions 无 dual+画图 / 焦点被抢条目 → 本地 z59–z64 为现行解法。
- 环境问题（非补丁）：`focus-trace.log` 显示 360 助手 mphelper.exe（窗口类 `ProgramIPCMessageMphS_360ws`）抢前台 → 「无法确认目标窗口，已取消输入」，与 Open Skydive 无关。

- 补丁 z65（`repatch_65_key_target_tolerance.json`，2026-12-25）：`src/actions.mjs` 的 modelAction 对 `key`/`scroll`/`wait`/`done`/`movePanel` 附带 target/observationId 时丢弃该字段（qwen4 输出 `{"name":"key","key":"primary+tab","target":"u2"}` 被拒「动作包含不支持或未解析的目标标识」）。
- z64 已撤（2026-12-25）：`repatch_64_canvas_geometry.json` 移入 `_obsolete_0.6.4/`（模型把 canvasGeometry 的 canvas 单位示例当整屏坐标用——实测 drag (348,500)→(287,500) 与 raysExample[4] 完全一致）；撤后 SHA256SUMS 155 条 0 bad。

## 四十四、快脑 target=none 根治：z65 两阶段读数 / z66 门槛 / z67 左起数字 / z68 错位不否决（2026-12-25 19:58–20:30）

- 背景：本机双脑（快脑 = `tools/local_decision_adapter.py` :8089 → 8080 Strata qwen4-d1d2-nocvec，保持 0.1.73 生产引擎）在计算器 23×47 任务上 target 读数全为 none → 「未能确认目标变化」/ 任务失败。抓 `decision-dumps\195213-33970.json`（202 候选）复现。
- 根因：1-token 无思考读数做不了「多位数按左起第一位输入」的步骤推理；且 verdict 门槛 0.77 高于正确读数的实际置信带（0.55–0.70）。开 enable_thinking 也无效——8080 的 d1d2-nocvec 无思考轨迹（实测 `reasoning_tokens=1`）。
- 补丁（编号沿用 dual-brain 序列；z65/z67 在 adapter 侧，与旧 z65 actions.mjs 不同文件）：
  | 编号 | 文件 | 改动 |
  |---|---|---|
  | z65 两阶段读数 | `tools/local_decision_adapter.py` | `analyze_step` 先让模型写一行「下一步动哪个候选值+≤20字理由」（64 tok），再把该行注入 letter 读数 prompt 按 value 对齐；`LOCAL_DECISION_ANALYZE=0` 回退旧行为 |
  | z66 决策门槛 | `desktop/dual-brain.mjs` | `locateTarget` 的 `verdict(answers, question, 0.77)` → `0.55`（`repatch_66_decision_floor.json`） |
  | z67 左起数字规则 | `tools/local_decision_adapter.py` | `analyze_step` 提示追加「多位数首位=最左字符（23 从 2 起、47 从 4 起），只报那个数字」；失败 dump 上把 u198/七 纠正为 u189/二（读数 0.92） |
  | z68 错位降级 | `desktop/dual-brain.mjs` | `decisionReviewer`：快脑锚点与慢脑点击不一致时不再 throw（z66 后读数自信但会指错控件，硬否决导致 0 步任务死亡）；仅 `blocked`（歧义控件）仍取消（`repatch_68_mismatch_advisory.json`） |
- 另：`tools/local_decision_adapter.py` z64 加 `LOCAL_DECISION_DUMP=1` 请求转储（json+img 存 `D:\OpenSkydive_dl\decision-dumps\`），失败题可离线重放。
- 实测（z67+z68，计算器 23×47）：快脑全程有锚点、置信 0.67–0.99，none 消失；分析序列正确（CE→二→乘以→等于）。任务未在 540 s 内完成——瓶颈移到慢脑：8080 nocvec 无思考（reasoning_tokens=1）在等于/乘法上重复点击，OS 报「检测到连续重复的动作」；且每步两阶段读数 ~14 s。属慢脑模型能力，另立议题。
- SHA256SUMS 157 条（`tools/regen_sha256sums.py`）。

## 四十五、慢脑换带思考模型 + longctx OS 路改按模型默认（2026-12-25 20:30–20:45）

- 发现：`d1d2-nocvec` 蒸馏版**根本没有思考轨迹**——`enable_thinking:True` 直打 8080 也只回 `reasoning_tokens=1`（0.8s 秒答）。此前所有"思考档"全是空转，循环重复 = 零思考模型的行为。OS planner 请求本身不禁思考（z42/z44 只动 shortReview/deepseek 分支），瓶颈在模型与路由注入。
- 引擎换载（生产 0.1.73 不动，换 pack）：新 profile `D:\Strata\strata-qwen4-gsq-iq3s-32k-conc8-think.json`（从 conc8-nocvec 复制）：model `qwen4-35b-a3b-gsq-iq3s-uncensored`（iq3s trunk40 带思考原版，本机现成）+ 保留 `--batch 2 --slot-contexts 8192,32768` 两槽形 + STRATA_MTP_BATCH=0 + cvec 三参。**32K 依据**：OS 单步 prompt ≤15K（卡 6–9K + history `slice(-4)` 封顶），思考 2–4K（估计），正文 1.4K；380K/512K 属云端长文场景，OS 用不到。
- vision 坑：shell 起的 serve 缺 GUI 环境的 ROCm PATH，hip 版 `strata-vision-hip.exe` 退出码 0xC0000135（缺 DLL）→ OS 带图请求 400「server started without the vision encoder」。改回 CPU 版 `strata-vision.exe` + `mmproj-F16.gguf` 后冒烟 1.0s 通过。
- longctx OS 路按模型默认（用户指令）：`app/targets.json` `qwen4-35b-a3b` 行 `max_think 100000→0`、`context 524288→0`；代理必须重启（catalog 启动时烘焙）。验证：20:26 后无「max think」行；直测 8082 透传请求 `reasoning_tokens=138`、1.4s、答案正确。备份 `targets.json.bak-pre-default-think-20261225`。
- 快脑重放（模型换思考版后，adapter 指新 model id）：`200149→u188/二 0.797`（nocvec 时代答七）、`195213→u66/二 0.491`、`201656→u60/等于 0.996`。玩具级 4 选项裸卡仍会 0.975 指错（A/零），完整卡+两阶段则稳定——别拿短 prompt 验快脑。
- 端到端（z65-z68 全在 + 思考慢脑 + 默认档）：3 步 98.77s 111,871 tokens 后被 OS「检测到连续重复的动作」拦停。新病灶是**慢脑键位坐标落点**：想按「二」落点却打出 `0.2`（点中小数点），重试即触发守卫。属模型空间精度（与 z64 画图结论同源），思考模式解决不了像素→坐标映射。
- 补丁 z69（`repatch_69_anchor_snap.json`，2026-12-25 20:44）：点击对齐——快脑锚点置信 ≥0.75 且与慢脑落点不符时，**直接把动作坐标改写到锚点**（OCR/label 绑定的动作不改）；locateTarget 同时带出 verdict 概率。低置信不一致仍是 z68 建议。
- z69 实测（计算器 23×47，思考版引擎）：decisionSnap 触发 3 次，重复守卫未再响，3 步→**8 步**；终点变成「未能确认目标变化」（252.50s / 248,787 tok）——显示 `2×23×47=2,162`，慢脑把「二」按了两遍（步骤计数错位），快脑末段自己都报了「表达式错、应 1081」。定位问题已被 snap 吃掉，剩余瓶颈=慢脑多步状态跟踪，属模型能力。
- 回滚：8080 换回 `--config strata-qwen4-gsq-iq3s-d1d2-16k-conc8-nocvec.json`；targets 行还原自备份。

## 四十六、计算器 23×47 首次端到端跑通：z70 删除收窄 + z71 卡片前台过滤（2026-12-25 21:20–21:26）

- 慢脑换**云端 qwen3.8-flash**（8082→百炼 token-plan，思考默认开，实测 reasoning_tokens=139），快脑留**本机 qwen4-35b**（8089→8080 思考版）。两脑解耦：换慢脑不动快脑。
- z70 `repatch_70_delete_scope.json`（`src/safety-floor.mjs`）：`HIGH_RISK_ZH_RE` 去掉裸「删除/清空」、`HIGH_RISK_EN_RE` 去掉裸「delete/remove/erase/clear all」，只留文件/文件夹/回收站/永久/卸载/格式化语境（用户定：删除要申请=删文件/文件夹，非编辑内容删除）。副作用：资源管理器里光板「删除」按钮不再触发申请（该规则必然代价）。
- z71（longctx 侧，见 longctx-文档总汇 9.86）：`/desk/card` 后台窗口只留标题栏，卡片 202→32，根治画图抢前台。属"辅助提速"，longctx 不碰风控。
- 实测（z65–z71 全链 + qwen3.8-flash 慢脑）：计算器 23×47 **6 步 / 121.40s / 119,175 tok 完成**，卡片回读 `显示为 1,081`、`表达式为 23 × 47=`。画图抢前台、target=none、键位打偏、删除误拦四个病灶一次清完。
- 对比：本机 qwen4 慢脑（§189/191）同题 8 步仍死在多步状态跟踪（2×23×47=2162）；换云端 qwen3.8-flash 后一次过 → 慢脑能力是主瓶颈，快脑链已稳。
- SHA256SUMS 159 条。

### 四十六·附：本轮改动清单（为什么改 · 改了哪些文件）

Open Skydive 侧（安装目录 `D:\Open Skydive\resources\app`，存档 = repatch JSON + `patched-0.6.4/` 镜像）：

| 补丁 | 改了哪个文件 | 为什么要改 |
|---|---|---|
| z66 | `desktop/dual-brain.mjs`（locateTarget verdict） | 两阶段读数正确时置信只 0.55–0.70，原门槛 0.77 把每个锚点都判成 unknown → 快脑等于没工作 |
| z68 | `desktop/dual-brain.mjs`（decisionReviewer） | z66 后读数变自信但会指错控件（把"23 首位"认成"七"），原逻辑"不一致即取消点击"导致任务 0 步即死 |
| z69 | `desktop/dual-brain.mjs`（decisionReviewer + locateTarget） | z68 只是"不错就放过"；慢脑键位落点打偏（想按"二"点到小数点→显示 0.2→重复守卫）。让高置信锚点(≥0.75)直接把点击坐标改写对，才是快脑该干的活 |
| z70 | `src/safety-floor.mjs`（HIGH_RISK_ZH_RE / EN_RE） | 用户定：删除要申请=删文件/文件夹，不是编辑内容删除。原表把裸"删除/清空/delete/remove/erase"全列高危 → 画图"删除背景"、编辑器"删除选中"被误拦。收窄到文件/回收站/永久语境 |
| z65 | `tools/local_decision_adapter.py`（analyze_step） | 1-token 读数做不了"多位数按左起第一位输入"这种步骤推理 → target 恒为 none。改成两阶段：先写一行分析、再让读数对齐 |
| z67 | `tools/local_decision_adapter.py`（analyze_step 提示） | 无思考模型稳定把"23 的首位"答成"7"。加"多位数首位=最左字符"规则纠正 |

- z64（更早，请求转储）也在 `tools/local_decision_adapter.py`：`LOCAL_DECISION_DUMP=1` 存失败题供离线重放。
- 未动：`DANGEROUS_KEYS`（键盘 Delete/primary+x 路径，与"删除按钮"独立，如需放行编辑内容 Delete 键再立补丁）。
- 慢脑换模型（qwen4→云端 qwen3.8-flash）是**配置**（launch_desktop 的 model 参数 + longctx targets），不改 app 代码。
- 引擎换载/32K/思考版 pack 属 Strata 侧，记 `D:\Strata\strata专家自学习配置.txt` §190–192；longctx `/desk/card` 前台过滤（z71）属 longctx 侧，记 `longctx-文档总汇.md` 9.86。

## 四十七、画图三连实测：太阳/白胡子老头/鹈鹕骑自行车（2026-12-25 22:20–23:20，测试记录非代码改动）

- 环境：z65–z71 全链 + 8080 思考版引擎（§190）+ 快脑本机 qwen4-35b；慢脑分别试云端 qwen3.8-flash 与本机 qwen4-35b 思考版。
- 结果：
  | 任务 | 慢脑 | 结果 | 步数/耗时/tokens |
  |---|---|---|---|
  | 画太阳 | 云端 qwen3.8-flash | ✓ 圆+八条均匀光芒 | 13 / 329.81s / 271,651 |
  | 画太阳 | 本机 qwen4-35b 思考版 | ✓ 圆+八条均匀光芒（圆更规整） | 13 / **194.54s** / **143,914** |
  | 白胡子老头 | 本机 qwen4-35b 思考版 | 语义拆对（脸/眼/嘴/胡子+黑白颜色逻辑），**卡在任务设定坑：白底画白胡子不可见→校验永不过**；深色底修正版未跑（被新任务打断） | 12+ / 未完成 |
  | 鹈鹕骑自行车 | 本机 qwen4-35b 思考版 | ✓ 可辨认：两轮+车架+鸟身+长脖+**长尖嘴**；轮是八边形（选了多边形工具） | 50 / 342.38s / 238,204 |
- 结论：
  1. 画图 A/B 本机胜——同题同链，本机思考版比云端快 41%、省 47% token、零成本；"画图必须上云端慢脑"的旧结论作废。
  2. 对比 §z64 时代（nocvec 零思考：2:1 椭圆、光芒散乱、300s 未完成）：思考版 pack + 补丁链让本机 qwen4-35b 简笔画升一档，复杂组合（鹈鹕骑车，LLM 画图经典难题）也能收口。
  3. 步数随部件数暴涨：太阳 13 步 → 鹈鹕骑车 50 步；每步含快脑两阶段读数 ~8-14s。
  4. 任务设定教训：给画图代理出题要保证**前景色≠背景色**，否则"画了看不见→校验死循环"（白胡子老头案）。

## 四十八、z72 对比度纪律：新增+验证（2026-12-25 23:25–23:40）

- 为什么改：白胡子老头任务里慢脑在白画布上画白胡子——不可见、校验永不过（四十七节）。约束该由代理自守，不能靠出题人避坑。
- 改了哪些文件：
  | 文件 | 改动 |
  |---|---|
  | `desktop/vision.mjs`（instructions 数组，z47 块后） | 新增 z72 对比度纪律：前景色必须≠背景色；白底画白物时按固定四步先填底——填充桶点一次（禁重点）→ 点深色色板 → 点画布空白处灌满 → 再换形状工具画浅色内容；note 里写明该计划 |
  | `tools/local_decision_adapter.py`（analyze_step 提示，z67 句后） | z72b 同步快脑：分析步允许"填充桶/深色板"作为下一步候选，防止两阶段读数拿旧计划（先选椭圆）去 veto/snap 慢脑的正确填底决策 |
- 首版 z72 翻车与修正：只写"先填深色底"没给操作序列 → 慢脑反复点填充工具求确认 → 2 步撞重复守卫（23:30 实测）。修正=写死四步序列+每步一动作+禁重点；repatch_72 JSON 已更为最终文本。
- 验证（原坑题重跑，提示词无任何深色底提示）：慢脑自主完成 填黑底→白脸/眼/嘴→白胡子，33 步 347.65s 232,867 tok，**白胡子在黑底上清晰可见**（截图存档）。终局报"无法确认目标已完成"=目标复核嫌脸是多边形不够圆（工具选择老毛病，与对比度无关）。
- 生效条件：重启 OS + 重启 adapter。回滚：repatch JSON 反向 / 删 vision.mjs z72 块 + adapter z72b 句。

## 四十九、z73 deepseek 开思考尝试 + z72b 加强（2026-12-25 23:25–23:58，deepseek 路线用户放弃）

- 补丁 z73（`repatch_73_deepseek_think.json`，`desktop/chat-vision.mjs`）：拆 z42 对 deepseek 的 `reasoning_effort:'none'` 强制关思考，只留 `response_format:json_object`。为什么：用户定"慢脑必须开思考"；实测百炼 deepseek-v4.1 默认思考仅 ~100 tok（小 prompt）。
- 实测（白胡子老头，deepseek 慢脑，23:46）：**第 1 步 planner 就正确遵循 z72 选填充工具**（desk-verify 记录为证），但随即两个故障：
  1. 「模型没有完成响应」——真实 19K prompt + 图下 deepseek 思考远超小 prompt 的 100 tok，OS 客户端 max_tokens 1400 被思考吃光、吐不出 JSON。z42 当年的关思考就是为躲这个；开思考必须配预算抬升（longctx 侧 deepseek 行 max_think=4000，见 longctx-文档总汇 9.87）。
  2. `decisionSnap` 把慢脑正确的"先填底"点击改回快脑的"先选椭圆"——两脑计划打架。修：z72b 加强版（adapter analyze_step 明确"白画布+白色主体→下一步就该是填充桶/深色板，不是形状工具"）——**加强版未实测（用户放弃 deepseek），待验**。
- 现状处置：z73 与 max_think=4000 保留（对 deepseek 路由是修正不是破坏，其他模型不受影响）；OS 已切回本机 qwen4-35b-a3b 生产态。deepseek 视觉本就弱（用户判），不再追。
- 教训入规：换慢脑 A/B 前先核对**客户端 max_tokens 与思考预算是否匹配**（数字口径规则的同族坑：小 prompt 测的 token 数不能外推到真实 prompt）。

## 五十、z74 adapter bbox 支持：管道通、精度不够（2026-12-26 00:00–00:10）

- 为什么改：OS 在**无 UIA 卡片**场景发 bbox 题（`target_bbox`），本机快脑此前只答选择题 → 无卡场景定位空缺（Valen 0.8B 的本职，但它 1080p 要 11.3s 且质量差，见 §二十~二十四）。
- 改了哪些文件：`tools/local_decision_adapter.py`——新增 `decide_bbox()`（截图+指令→让 8080 视觉模型自由生成 `{"bbox":[x1,y1,x2,y2],"point":[x,y]}` 0..1000，归一到 0..1，点强制夹进框内，confidence=0.6 过 OS ≥0.4 校验）；handler 放行 `type=='bbox'`；顺带修汇总日志 KeyError（bbox 答案无 'choice' 键）。
- 实测（活屏截图+已知真值）：管道全通（合法 JSON、OS 校验格式、无崩溃、带图单题 0.8–2.9s），**但框不准**：橡皮擦真值 (0.135,0.350) 答 (0.049,0.154)、椭圆答 (0.043,0.121)，全偏到左上角。根因=视觉输入分辨率：1080p 截图仅折 ~250 image token（prompt_tokens=318），够认场景（能正确说出"这是聊天窗口"）不够指小控件。
- 结论：bbox 保留为**降级兜底**（有卡走卡、无卡至少能给出候选框），精度短板待解——方向：提高 vision sidecar 输入分辨率/mmproj 重扫（属 Strata 侧，见 strata txt §195）。未接进生产路径判定（anchored 场景仍优先卡片）。
- 回滚：删 decide_bbox + handler bbox 分支。

### 五十·补：bbox 精度已修复（2026-12-26 00:35）

- §五十 的"精度不够"根因不在模型，在 8080 profile 的 vision.max_tokens=300（图像被降采样到 ~250 token）。Strata 侧调回 2048 后（strata txt §196）：同图同题，橡皮擦偏差 1/1000、椭圆偏差 3/1000（对照同刻 UIA 卡片真值），热态 1.3s/题。**z74 bbox 从"管道通精度差"升级为"可用作无卡兜底"**。OS 侧无新改动。

## 五十一、z75 语音三问接管：本机快脑单阶段，活体回路首跑通（2026-12-26 00:10–00:20）

- 为什么改：语音三问（addressed/intent/route）此前无人可用——Valen 0.8B 超时+addressed 0.55-0.71 不达标（§二十一~二十四），后 VALEN_DISABLED=1 语音判定死；而 `SKYDIVE_DUAL_DECIDER=decisions` 本就把 decideSpeech 指到 8089 adapter，只是三问走两阶段读数（~10s）语音等不起。
- 改了哪些文件（均 `tools/local_decision_adapter.py`）：
  1. `decide_choice` 加 `use_analysis` 参数，`VOICE_QUESTIONS`（三问名）跳过 analyze_step 走单阶段 1-token 读数；
  2. `extract_text_image` 支持 dict 输入——decideSpeech 发的 speechEvidence 是对象，此前会被丢成空 STATE。
- 实测：三问合计 **1.4-1.6s**（单题 ~0.5s，追平 Valen 纯文本速度）；"打开记事本输入hello"→addressed **0.97**（Valen 从没上过 0.73 线）/ready 1.0/start 1.0；带任务上下文"停停停"→stop **0.82** 过线；"今晚吃什么"→正确不发送。
- 活体回路（os_voice_drive4.py 注入 voice_task.wav）：麦克风→ASR→三问 1.49s（addressed 0.608，justOpened 兜底放行）→任务"画板画机器人"**成功提交并开始执行**——FACT 里"语音活体回路未跑通"的旧结论作废。任务 65s 后因 `invalidatedfocus`（焦点被抢，§四十三 360 mphelper 环境病）人工接管态中止，与语音链无关。
- 生效：重启 adapter 即可（OS 侧零改动）。回滚：删 VOICE_QUESTIONS 分支 + dict 分支。

## 五十二、语音链重构 z76–z80e：发送决定权整体移交快脑（2026-12-26 00:10–01:00，实测进行中）

- 为什么改：用户实测三连击——①"说不完就跳"（ASR 0.4/0.55s 静音窗切半句+新段 partial **覆盖** placeholder 丢前句）；②z76/z77 上线后首句仍不完整；③任务开始后 mic 按钮切态没法继续说、且 OS 弹"修改任务/继续执行"要人手点。结论：静音窗和自动提交这套"端点驱动"模型整个不适合，改为**快脑轮询驱动**。
- 改动清单（为什么+改了哪些文件）：
  | 编号 | 文件 | 为什么 |
  |---|---|---|
  | z76 | `tools/local_decision_adapter.py` | 语音题加保守偏置：半句判 wait/unknown、改口句判 revise（治"说不完就跳"的第一层，后被 z79 取代其触发场景） |
  | z77 | 新建 `tools/voice_watcher.py` | 用户方案：快脑每 10s 扫输入窗口决定是否发送，不卡语音窗口 |
  | z78 | `desktop/speech.mjs`（`repatch_78_endpoint_window.json`） | endpointSilence 0.4/0.55→1.2/1.5s：换气不再断句（治转写截尾，段少了丢字面就少） |
  | z79 | `desktop/main.mjs`（`repatch_79_voice_takeover.json`） | classify 恒回 unknown：OS 彻底不按 ASR 端点提交任务，发送权唯一归 watcher |
  | z80 | `tools/voice_watcher.py` 重写 | 2s 轮询+跨段累积（placeholder 非前缀延长=新段，提交旧段）；空闲态稳定 8s 或说出「发送」→ intent_complete 判 ready 才发；任务态新句三分类 改口/补充/换任务 → 加前缀送 composer（运行中任务的官方调整通道） |
  | z80b | 同上 | OS 弹"你想询问进度、继续、修改还是停止？"→ watcher 按快脑分类**代点**（revise/append/switch→修改任务，resume→继续执行），不再劳驾人手 |
  | z80c | 同上 | 发送后 1.5s 检测 mic 被 UI 切掉→自动按回（用户手动停止则尊重）——治"任务一开始就没法继续说" |
  | z80d | 同上 | 实测日志暴露三 bug：UI 状态词（正在聆听/正在准备语音/询问进度或原因）混进 placeholder 当台词；任务态只读屏幕第一行（顶栏）恒判"无任务"→三分类分支从未走通。修：状态词剥离、任务态扫整屏、"录音中"不算任务态 |
  | z80e | 同上 | 复测（00:48）证明分类+发送已通（`follow-up '特别是关注一下浦东新区…' -> append 1.00` + sent），但代点弹窗只盯发送后 6s、OS 弹窗实际在慢脑跑十几秒后才出现→错过；另两个 UI 残句"或输入完整指令/你想做的事"漏进 HINTS。修：分类结果存 `pending_answer`（120s 有效）由 2s 主循环常驻巡检，弹窗一现即按（append/revise/switch→修改任务，resume→继续执行）；HINTS 补齐。顺带修掉一次编辑遗留的双 `except` 语法炸点。 |
- 实测状态：z80d 后首句自动发送 ✓（00:47:46 ready 1.00 sent）、麦续听 ✓（00:47:47 mic resumed）、补充句三分类 ✓（00:48:10 append 1.00 sent）；唯代点弹窗未命中（时序窗）→ z80e 修，**待复测全链**（含 watcher 重启前已挂的弹窗需手动清一次）。
- 生效：z76/z80x=重启 adapter/watcher；z78/z79=重启 OS。回滚：repatch_78/79 反向 + 杀 watcher 进程 + adapter 删 z76 段。
- 运维：watcher 独立进程（当前 pid 27924），日志 `D:\OpenSkydive_dl\voice_watcher.log`，挂了重启命令见脚本 docstring。

## 五十三、z81 信息任务 done 必须带答案（2026-12-26 01:00）

- 为什么改：天气搜索任务跑完，「模型回复」卡只显示"已复核当前界面，目标已完成"——搜到的数据没进 done.text，用户啥也没拿到，整轮搜索白跑。OS 结果的唯一正经输出位就是面板 done.text（app.mjs:604），浏览器停在结果页不算交付。
- 改了哪些文件：`desktop/vision.mjs`（instructions 数组，done 规则后）——查/看/搜/多少/几点类任务 done.text 必须携带具体数字、日期、名称、结论（用户语言，≤500字），禁裸"已完成"；读不到就写缺什么，不许假称完成（`repatch_81_done_carries_answer.json`）。
- 生效：重启 OS（已重启，pid 见日志 os_z81.log）。回滚：repatch_81 反向。

## 五十四、watcher 迭代 z80e–z83：语音链八连修（2026-12-26 00:50–01:20，全部只动 `tools/voice_watcher.py`，OS 零改动）

| 编号 | 为什么改（实测现象） | 改了什么 |
|---|---|---|
| z80e | 复测（00:48）：分类+发送已通（`follow-up -> append 1.00`），但代答弹窗只盯发送后 6s，OS 弹窗实际在慢脑跑十几秒后才出现→错过；"或输入完整指令/你想做的事"两个 UI 残句漏进 HINTS | 分类结果存 `pending_answer`（120s 有效）由 2s 主循环常驻巡检；HINTS 补齐 |
| z80f | 用户双击 exe 重启 OS（无 `--remote-debugging-port=9333`）+ 页面重载后，watcher 拿着死 page 句柄无限报 `TargetClosedError` 不恢复 | 断线重连：`grab_page()` 重取句柄，20×3s 重试；**运维教训：语音 watcher 依赖 launch_desktop.py 启动 OS（带 9333），双击 exe 会断 watcher** |
| z80g | 第一句"给我查一下上海未来十五天的"被判 wait（对，句子被换气切断）后**缓冲区被丢弃**，下一段从零开始，两段永远各自不完整→什么都不发 | wait 保留积累、整句增量才复问（`asked_whole` 去重）、90s 无新词才过期；follow-up unknown 同样不清零 |
| z80h | 代点"修改任务"报 `element is not visible`：`get_by_text().first` 命中隐藏的 `#liveRevise`（disabled，offsetWidth=0） | 改按稳定 id 点（`#revise`/`#resume`） |
| z80i | 点了 `#revise` 弹窗不消失——它只往输入框填"改口："前缀**等用户按 Enter**，点击≠回答 | 代答改为：填「改口：+文本」+Enter 提交（`#resume` 仍点击）；pending_answer 扩为 (分类,文本,时间) |
| z82 | 用户指出：运行中语音还应有**打断**（"停下/别动/危险"）和**等待**（"等一下/我还没说完"）两类 | FOLLOW_Q 扩到六类；interrupt→发"立即暂停当前操作"；wait→不发不清零并允许同文复判 |
| z82b | 代答把"补充要求："标记剥掉，OS 收到裸片段"特别是浦东新区的天气情况"→**原任务被替换丢失**（01:09:31 实证）；"输入新的指令以调整"残词"以调整"混入转写 | 发送时抓运行任务标题存档，代答改自包含合并句：`改口：<原任务>，补充要求：/其中改为：<新句>`（switch 只发新句）；HINTS 补两条 |
| z83 | 01:12 实测：结巴句判 unknown 后缓冲区却保留（z80g 一刀切的锅），01:13:11 垃圾堆"特别是，土东西…给我查一下，未来十…"整坨当新任务发出 | unknown→**立即清缓冲**；wait→保留并允许同文复判。两类语义分开处理 |

- 生效：重启 watcher 即可（当前 pid 27860，v2k）；日志 `D:\OpenSkydive_dl\voice_watcher.log`。回滚：逐版反向或直接还原旧文件（无镜像版本管理，脚本自包含单文件）。
- 状态：z82b+z83 后**待复测**——完整链 = 第一句自动发 → 补充句 append 代答带原任务合并 → 原任务不丢；interrupt/wait 话术各验一遍。
- 另案（非语音链）：01:11:57 天气任务本体死于第 2 步——慢脑 click(500,30) 点屏顶+type 后证据校验不过（"未能确认目标变化"），快脑全程未被调用。属本机 qwen4 慢脑的浏览器操作能力问题，与 z 系列无关；换云端 qwen3.8-flash 慢脑可绕（launch_desktop 传模型名即可）。

## 五十五、z71b 浏览器卡片 + z84 动作确认代答（2026-12-26 01:15–01:35）

- z71b（longctx 侧，详见总汇 9.88）：Chromium 类窗口（Chrome_WidgetWin_1，Edge/Chrome/Electron 通用）卡片 walk 深度 5→10。实测 Edge 前台卡片 **6→55 控件**，"地址和搜索栏 (Edit)@357,56" 等全部入卡。天气任务存活从 35s（盲飞撞墙）→ 196s+（真在浏览器里走步）。
- z84（`tools/voice_watcher.py`）：每次询问模式的"请确认 · X"动作弹窗也归快脑——watcher 巡检 body 中 `请确认` 行 → 快脑 action_review（普通导航/输入=approve，删除/发送/支付/关应用=deny）→ 代点 `#allow`/`#deny`（app.mjs:4415-4416，按钮 id 从代码核实）。
- 实测状态：z71b ✓ 验证；z84 部署后最后一轮 84s 内未出现确认弹窗（慢脑 32s/步还在规划时进了"已由你接管"——OS 设计：检测到物理鼠标/键盘输入即暂停等人，测试期间**别碰键鼠**或点恢复）。z84 代答路径**待复测**。
- MCP 问题备忘：Open Skydive 的 bridge.mjs 是"OS 自己当 MCP 服务器"（SKYDIVE_MCP_PORT/TOKEN，供外部控制），codex-planner 的 mcpToolCall 是 Codex 规划器路线——本机 qwen4 慢脑这条链**挂不了外部 MCP 工具**。浏览器任务的解法走 z71b 卡片修复，已验证有效。

## 五十六、上游投稿清单（2026-12-26，按 #215 关闭反馈拆成 focused 投稿）

- 背景：#215 被维护者关闭（2026-12-23，Liuziyu77）："proxy 集成、点击重试、动作批处理要分开审"，并点名欢迎 429 backoff 单主题 PR+测试。核对上游后发现 **429 已由维护者自己合入（#244 Retry HTTP 429 responses within the vision request deadline）**，quota-backoff 分支不再投。
- 已提 PR（分支都在 fork abddba1313-art/open-skydive，基于 upstream/main 3f4dbd3 = 0.6.5 线）：
  - **Valen-Team/open-skydive#328** fix(safety): 删除类确认收窄到"删数据"（z70 的上游版）。比 z70 多一层：裸 delete/删除/清空 作为**整条控件标签**时仍然拦（BARE_DELETE_LABEL_RE），只有句子里的编辑动词放行；EN 复合词加了 data/records/messages/history 宾语。测试改 tests/actions.test.mjs（18/18 过）。
  - **Valen-Team/open-skydive#329** feat(vision): 对比度纪律 + done.text 必须带事实（z72+z81 两条 prompt 行）。z73 不投——上游已自己改成 deepseek `reasoning_effort:'low'`+json_object。
  - **Valen-Team/open-skydive#330** fix(speech): endpointSilence 0.4/0.55→1.2/1.5（z78）。附带把 speech.test/speech-lookahead.test 里钉死旧窗的常量改成从 endpointSilence() 取值（5/5 过；bundled/multilingual/qwen3 各 1 条失败是基线就有的环境问题，与本改动无关）。
- 已提 issue：
  - **#331** UI 状态串泄进 #prompt placeholder 毁用户草稿（z80d/z80e 实证，01:12:18/01:13:11 垃圾合并）。
  - **#332** 任务中语音补充被"修改任务/继续执行"弹窗卡住：弹窗迟到 10-30s、分类本该机器做、裸改口片段会顶掉原任务（z82/z82b/z83 实证）。
  - **#333** 设计讨论：高置信决策点**改写**计划坐标（z69 snap）而不是否决——按 #215 反馈先问设计再上代码。
- 未投：z66/z67/z65/z74/z75（adapter 侧，属 mods 工具不属 OS 本体）、z71/z71b（longctx 侧，已随 3.72 发布）、z79/z80*（watcher 侧）。
- 回滚：上游投稿不影响本地补丁链；repatch 链照旧。
