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

## 一、12 个补丁（改什么、为什么；7 个文件）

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

补丁 5–8、10、12 涉及 `desktop/chat-vision.mjs`，靠 marker 识别是否已打；`repatch_open_skydive.py` 自动读取本目录所有 `repatch_*.json` 并按文件名排序（`repatch_01_ws_hub` → `02_verify_path` → `03_card_ids` → `04_readback_locate` → `05_drag_y2` → `06_draw_discipline` → `07_quota_retry` → `08_tool_retry`，必须按这个顺序）。补丁 1–4 定义在 `repatch_open_skydive.py` 的 `PATCHES`。共 12 项、7 个文件（viewport/session/vision/main/chat-vision/actions/action-stream）。

## 二、目录

- `repatch_open_skydive.py` / `.bat` —— 幂等检查/重打（未匹配到预期原文会报 FAIL 不动文件；打之前备份为 `<file>.bak-YYYYMMDD`，已有不覆盖）
- `repatch_01_ws_hub.json` … `repatch_08_tool_retry.json` —— 补丁 5–12 的替换表（marker + repls）
- `verify_path_test.mjs` —— 核对路离线回归（假 transport，直接 import 现网 `chat-vision.mjs`）；`node verify_path_test.mjs` → 18 passed
- `readback_locate_test.mjs` —— 回读校验 + 定位工具离线回归（本地假卡/画框服务 + 假 transport）；`node readback_locate_test.mjs` → 13 passed
- `retry429_test.mjs` —— 429 退避重试离线回归；`node retry429_test.mjs` → 3 passed
- `originals-0.6.3/` —— Open Skydive 0.6.3 打补丁前的 7 个原文件
- `patched-0.6.3/` —— 打完 12 个补丁后的 7 个文件快照（2026-12-22，与现网一致）
- `LICENSE` —— MIT-NC（MIT 正文 + 非商业附加条款）
- `tools/apply_verify_patch.py` —— 生成补丁 6 的 JSON 的原始脚本（provenance，一般不用跑）
- `tools/apply_card_patch.py` —— 生成补丁 7 的 JSON 的原始脚本（provenance）
- `tools/apply_readback_locate_patch.py` —— 生成补丁 8 的 JSON 的原始脚本（provenance）
- `tools/ws_hub_snippet.js` —— `wsHubFetch` 文本来源（provenance）
- `tools/launch_open_skydive.py` —— 当前用法的启动器副本：8084 没监听时先起 `proxy/desk_hub.py`，再带 `SKYDIVE_PROVIDER=chat / CHAT_BASE_URL=8082 / CHAT_MODEL / SKYDIVE_WS_HUB / SKYDIVE_TIMINGS=1 / SKYDIVE_UI_CARD_URL=http://127.0.0.1:8082/desk/card` 等环境变量起 `Open Skydive.exe --remote-debugging-port=9333`（用法：`python -I -X utf8 launch_open_skydive.py [模型名] [日志名]`；key 从 `~\mcp-longctx-lab\longctx-mcp\cherry-studio-mcp.json` 读，不写在本目录）
- `SHA256SUMS.txt` —— 本目录所有文件的 SHA-256

## 三、用法

```
python -I -X utf8 repatch_open_skydive.py --check            :: 只检查（现网 app：12 个 [OK] result: ALL OK）
python -I -X utf8 repatch_open_skydive.py                    :: 对默认安装目录打补丁
python -I -X utf8 repatch_open_skydive.py --check <app_dir>  :: 对指定目录检查
```

- 原始 7 文件重打 12 补丁 = `patched-0.6.3/` 内容一致（行尾统一为 LF 时逐字节一致；2026-12-22 已验证）。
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

- 路由：longctx 8082 目录 `qwen4-max` → 百炼 token-plan（targets.json「百炼 token-plan qwen4-max」行，DRPX key）。**同名「花蕾」key 直发 403 `AccessDenied.Unpurchased`**，目录首行wins，故启动脚本里把 qwen4-max 行覆盖为百炼行；并加 `extra_json {"enable_thinking": false}`（启动脚本副本 `%TEMP%\lc_qwen4max_launch.py`）。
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

## 十九、语音兜底补丁 13 + .env 固化 + 快捷方式只启动本体（2026-12-22 晚）

- **补丁 13（`repatch_09_voice_fallback.json`，5.2.7z10，`desktop/main.mjs`）**：fast 档语音先过判定模型（fastDecider=主模型），本地/弱模型判不出 `complete:'ready'` → routeSpeech 回 `unknown` → 只提示"请再说一遍"、**永不提交**。兜底：`route==='unknown' && final && !unfinished && !cancelled && !awaitingReplacement` → 直接 `'command'` 提交；partials 保持 debounce。**用户真实麦克风实测语音输入成功**。
- **`.env` 固化**：app 持久配置 = `resources/app/.env`（`loadConfig`：env 覆盖 .env）。桌面快捷方式按用户要求只启动 exe 本体、不带环境变量 →  previously 链路断。已写 `D:\Open Skydive\resources\app\.env`（chat/8082/nocvec/UI 卡地址；不含 WS hub 以免 hub 未起时失败），模板 `tools/open-skydive.env.template`。**升级 app 会覆盖 .env，需重放模板**。
- 桌面快捷方式 `Open Skydive.lnk` → 仅 `D:\Open Skydive\Open Skydive.exe`。
- 注入式语音测试的坑（harness 侧，非 app bug）：WebAudio 节点须挂 window 引用否则被回收 → track ended → `media.mjs track.onended → mic false` 静默关麦；合成流须 16 kHz 且 WAV 后接静音循环才能触发 VAD endpoint。
- 停机交接：8082/8084/9333/8086 曾全停交用户手动；用户自启 8080(24892)+8082(29228)；8082→8080 探针 OK。

## 二十、语音稳健性补丁 14/15/16（5.2.7z11/z12，2026-12-22 晚）

- **补丁 14（`repatch_10_mic_frame.json`，`ui/media.mjs`）**：`audioWorklet.addModule` 失败会直接断麦 → try/catch 回退 `ScriptProcessorNode(4096)`，麦克风管线不再因 worklet 加载失败而死。
- **补丁 15（同 JSON，`desktop/visual-stream.mjs`）**：截图帧龄上限 120 ms→600 ms、read 重试 2→4 次；治"屏幕帧已过期，请重新下令"（提交瞬间前台闪变即拒动作）。输入后屏障（`after=`）不变，不会拿输入前旧帧。
- **补丁 16（`repatch_11_verdict_timeout.json`，`desktop/main.mjs`）**：语音判定模型往返加 3.5 s 上限（Promise.race），超时/抛错回 null → 走补丁 13 的完整最终语句兜底；治本地模型思考 10–20 s 导致判定 abort→"指令不完整"丢指令。
- 回归 18+13+3 全过；repatch 重放与现网逐字一致；`--check` ALL OK。
- **任务中插话（barge-in）现状**：能打断任务但是否接管提交尚未验证成功；复测受背景任务过快结束/模型瞬断干扰。速度=适中（fastDecision 关）时语音不走判定模型、直接提交，是插话的推荐配置；fast 档依赖补丁 16 兜底。验证日志 `local-barge-drive1..5.log`。

## 二十一、补丁 17：治"话说一半就执行"（5.2.7z13，2026-12-22 深夜）

- 根因：VAD/endpoint 静音阈值太短（minSilence 0.45/0.6 s、endpointSilence 0.4/0.55 s），说话稍一停顿就切出"半句 final"；补丁 13 兜底把半句当完整指令提交执行。设置里边说边规划/逐句执行均关，排除该特性。
- 修法（`repatch_12_endpoint_patience.json`）：① `desktop/speech.mjs` 静音阈值放宽到 0.9/1.1 s（VAD 与 endpoint 同步）；② `desktop/duplex.mjs` **endpoint 最终句一律先挂 2 s**（5.2.7z14，取代 z13 的动词闸门——动词闸门挡不住含动词的半句）：期间继续说话则 prefix 拼接续句，静默满 2 s 才提交整句；停止/暂停类本地控制仍立即执行。
- 回归 18+13+3 全过；repatch 重放与现网逐字一致；`--check` ALL OK；快照 speech/duplex 同步。
- 代价：指令在说完后约 2 s 才提交（换取不切半句）；连续语速不受影响。

详细文档：`D:\Strata\longctx-proxy-2.9\longctx-文档总汇.md` §9.50–9.74。
