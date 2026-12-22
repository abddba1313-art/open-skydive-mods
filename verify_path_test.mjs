// Offline sanity test for the 5.2.7 verify-path patch in chat-vision.mjs (fake transport, no network).
// 5.2.7b: Open Skydive decides how many paths (goal text / revisions / env SKYDIVE_DESK_VERIFY=on|off|auto),
// longctx is not consulted; the main request carries X-Desk-Paths: 1|2 and the verifier X-Desk-Role: verify.
// 5.2.7y: second path is a HARD-BLOCK RISK GUARD only. It sees proposedActions and returns {allow, reason};
// allow=false (send message / pay / delete) blocks the whole batch with an error and reports the reason;
// every other action passes unchanged (no review, no localization check, no replan).
const mod = await import('file:///C:/Users/user/AppData/Local/Programs/Open%20Skydive/resources/app/desktop/chat-vision.mjs')
const { planChatVision } = mod
const IMG = 'data:image/png;base64,AAAA'
const provider = { chatUrl: 'http://127.0.0.1:8082/v1/chat/completions', chatKey: 'k', model: 'deepseek-flash' }
const COMPLEX_GOAL = '打开记事本，输入 hello world，然后保存到桌面'
const SIMPLE_GOAL = '打开计算器，计算 23 乘 47'

function mkSend(plan) {
  const st = { main: 0, verify: 0, mainBodies: [], verifyBodies: [], mainHeads: [], verifyHeads: [] }
  const send = async (url, init) => {
    const body = JSON.parse(init.body)
    const sys = body.messages[0].content
    if (typeof sys === 'string' && sys.includes('risk guardrail')) {
      st.verify++
      st.verifyBodies.push(body)
      st.verifyHeads.push(init.headers || {})
      const r = plan.verifiers[Math.min(st.verify - 1, plan.verifiers.length - 1)]
      if (r === 'HTTP500') return new Response('{}', { status: 500, headers: { 'content-type': 'application/json' } })
      return new Response(JSON.stringify({ choices: [{ message: { content: JSON.stringify(r) } }] }), { status: 200, headers: { 'content-type': 'application/json' } })
    }
    st.main++
    st.mainBodies.push(body)
    st.mainHeads.push(init.headers || {})
    const m = plan.mains[Math.min(st.main - 1, plan.mains.length - 1)]
    const hdr = { 'content-type': 'application/json' }
    const content = JSON.stringify({ actions: m })
    if (body.stream) {
      hdr['content-type'] = 'text/event-stream'
      const half = Math.ceil(content.length / 2)
      const ev = (d) => 'data: ' + JSON.stringify(d) + '\n\n'
      const sse = ev({ id: 's1', choices: [{ index: 0, delta: { content: content.slice(0, half) } }] })
        + ev({ id: 's1', choices: [{ index: 0, delta: { content: content.slice(half) } }] })
        + ev({ id: 's1', choices: [{ index: 0, delta: {}, finish_reason: 'stop' }] })
        + 'data: [DONE]\n\n'
      return new Response(sse, { status: 200, headers: hdr })
    }
    return new Response(JSON.stringify({ choices: [{ message: { content }, finish_reason: 'stop' }] }), { status: 200, headers: hdr })
  }
  return { send, st }
}

function mkTask(events, goal = COMPLEX_GOAL) {
  return {
    goal,
    history: [],
    rounds: 1,
    config: { speed: 'fast' },
    onStreamAction: (c, i) => events.push([c.name, i]),
  }
}

let ok = 0, bad = 0
const check = (name, cond, extra = '') => { if (cond) { ok++; console.log('  PASS ' + name) } else { bad++; console.log('  FAIL ' + name + ' ' + extra) } }

// 1) complex goal -> two paths; allow=true passes unchanged (no review, no replan)
{
  const events = []
  const { send, st } = mkSend({
    mains: [[{ name: 'click', x: 100, y: 200 }]],
    verifiers: [{ allow: true, reason: '普通点击' }],
  })
  const res = await planChatVision(provider, mkTask(events), IMG, undefined, send)
  check('1 allow=true 放行：不重规划、不挂 review', st.main === 1 && st.verify === 1 && res.length === 1 && !res[0].review && events.length === 1, `${st.main}/${st.verify} ${JSON.stringify(res)}`)
  check('1 主路请求头 X-Desk-Paths=2；核对请求头 X-Desk-Role=verify', st.mainHeads[0]['X-Desk-Paths'] === '2' && st.verifyHeads[0]['X-Desk-Role'] === 'verify', JSON.stringify(st.mainHeads[0]))
  check('1 核对请求 max_tokens 小 + 非流式 + 同模型', st.verifyBodies[0].max_tokens === 240 && st.verifyBodies[0].stream === false && st.verifyBodies[0].model === 'deepseek-flash', JSON.stringify({ m: st.verifyBodies[0].max_tokens, s: st.verifyBodies[0].stream }))
  check('1 核对请求带原始截图', st.verifyBodies[0].messages[1].content[1].image_url.url === IMG)
  const vtext = st.verifyBodies[0].messages[1].content[0].text
  check('1 核对请求带 proposedActions（含坐标）', vtext.includes('proposedActions') && vtext.includes('"x":100') && vtext.includes('"y":200'), vtext.slice(0, 160))
  const sys = st.verifyBodies[0].messages[0].content
  check('1 核对系统提示只拦发送/付款/删除、其它放行', sys.includes('risk guardrail') && sys.includes('send a message') && sys.includes('pay or purchase') && sys.includes('delete or permanently remove') && sys.includes('allow=true'), sys.slice(0, 160))
}

// 2) allow=false (send message) -> hard block with reported reason, zero actions dispatched, no replan
{
  const events = []
  const { send, st } = mkSend({
    mains: [[{ name: 'click', x: 500, y: 500 }, { name: 'type', text: 'bye' }, { name: 'key', key: 'enter' }]],
    verifiers: [{ allow: false, reason: '会发送消息' }],
  })
  let err = null
  try { await planChatVision(provider, mkTask(events), IMG, undefined, send) } catch (e) { err = e }
  check('2 allow=false 直接拦下并报告原因', err && err.message === '风险护栏已拦下：会发送消息', String(err && err.message))
  check('2 被拦下时零动作放行、不重规划', events.length === 0 && st.main === 1 && st.verify === 1, `ev=${events.length} ${st.main}/${st.verify}`)
}

// 3) allow=false with empty reason -> default reason
{
  const events = []
  const { send, st } = mkSend({ mains: [[{ name: 'click', x: 1, y: 2 }]], verifiers: [{ allow: false }] })
  let err = null
  try { await planChatVision(provider, mkTask(events), IMG, undefined, send) } catch (e) { err = e }
  check('3 allow=false 无 reason 用默认原因拦下', err && err.message === '风险护栏已拦下：高风险操作' && events.length === 0, String(err && err.message))
}

// 4) verdict without explicit allow -> treated as allow (fail-open-ish, never block on malformed field)
{
  const events = []
  const { send, st } = mkSend({ mains: [[{ name: 'click', x: 100, y: 200 }]], verifiers: [{ reason: 'ok' }] })
  const res = await planChatVision(provider, mkTask(events), IMG, undefined, send)
  check('4 缺 allow 字段默认放行', res.length === 1 && res[0].x === 100 && events.length === 1 && st.verify === 1, JSON.stringify(res))
}

// 5) verifier HTTP 500 -> fail open, actions unchanged
{
  const events = []
  const { send, st } = mkSend({ mains: [[{ name: 'click', x: 100, y: 200 }]], verifiers: ['HTTP500'] })
  const res = await planChatVision(provider, mkTask(events), IMG, undefined, send)
  check('5 核对路失败不拦主路（fail-open）', res.length === 1 && res[0].x === 100 && !res[0].review && events.length === 1 && st.main === 1 && st.verify === 1, `${st.main}/${st.verify}`)
}

// 6) simple goal -> single path, no verifier (decided by Open Skydive itself)
{
  const events = []
  const { send, st } = mkSend({ mains: [[{ name: 'click', x: 100, y: 200 }]], verifiers: [{ allow: false, reason: 'x' }] })
  const res = await planChatVision(provider, mkTask(events, SIMPLE_GOAL), IMG, undefined, send)
  check('6 简单任务只走主路', st.main === 1 && st.verify === 0 && res[0].x === 100, `${st.main}/${st.verify}`)
  check('6 主路请求头 X-Desk-Paths=1', st.mainHeads[0]['X-Desk-Paths'] === '1', JSON.stringify(st.mainHeads[0]))
}

// 7) env override + revisions
{
  const saved = process.env.SKYDIVE_DESK_VERIFY
  try {
    process.env.SKYDIVE_DESK_VERIFY = 'off'
    const r1 = mkSend({ mains: [[{ name: 'click', x: 100, y: 200 }]], verifiers: [{ allow: true }] })
    await planChatVision(provider, mkTask([]), IMG, undefined, r1.send)
    check('7 env off：复杂 goal 也单路', r1.st.main === 1 && r1.st.verify === 0, `${r1.st.main}/${r1.st.verify}`)
    process.env.SKYDIVE_DESK_VERIFY = 'on'
    const r2 = mkSend({ mains: [[{ name: 'click', x: 100, y: 200 }]], verifiers: [{ allow: true, reason: 'ok' }] })
    await planChatVision(provider, mkTask([], SIMPLE_GOAL), IMG, undefined, r2.send)
    check('7 env on：简单 goal 也两路', r2.st.main === 1 && r2.st.verify === 1, `${r2.st.main}/${r2.st.verify}`)
    delete process.env.SKYDIVE_DESK_VERIFY
    const r3 = mkSend({ mains: [[{ name: 'click', x: 100, y: 200 }]], verifiers: [{ allow: true, reason: 'ok' }] })
    const revGoal = { originalRequest: '算一下', revisions: ['再减 3'] }
    await planChatVision(provider, mkTask([], revGoal), IMG, undefined, r3.send)
    check('7 带修订的 goal 两路', r3.st.main === 1 && r3.st.verify === 1, `${r3.st.main}/${r3.st.verify}`)
  } finally {
    if (saved === undefined) delete process.env.SKYDIVE_DESK_VERIFY
    else process.env.SKYDIVE_DESK_VERIFY = saved
  }
}

// 8) verify summary carries proposed actions incl type text and key (so the guardrail can see sends/deletes/payments)
{
  const events = []
  const { send, st } = mkSend({
    mains: [[{ name: 'click', x: 10, y: 20 }, { name: 'type', text: 'hello' }, { name: 'key', key: 'enter' }]],
    verifiers: [{ allow: false, reason: '回车可能发送' }],
  })
  let err = null
  try { await planChatVision(provider, mkTask(events), IMG, undefined, send) } catch (e) { err = e }
  const vtext = st.verifyBodies[0].messages[1].content[0].text
  const obj = JSON.parse(vtext)
  check('8 核对上下文含 proposedActions 全部动作', Array.isArray(obj.proposedActions) && obj.proposedActions.length === 3 && obj.proposedActions[1].text === 'hello' && obj.proposedActions[2].key === 'enter', vtext.slice(0, 200))
  check('8 该拦下场景真的拦下并报原因', err && err.message === '风险护栏已拦下：回车可能发送' && events.length === 0, String(err && err.message))
}

console.log(`\n${ok} passed, ${bad} failed`)
process.exit(bad ? 1 : 0)
