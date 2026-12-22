// Offline test for 5.2.7z2 readback + locate patch in chat-vision.mjs (fake transport + local card/draw server).
// 1) UIA readback on done: typed text must exist in Document/Edit value; simple calculator goal must match displayed value.
//    mismatch -> feedback replan once; second mismatch -> throw 结果校验未通过.
// 2) Locate tool: done paused/cannot-find -> locator returns bbox+confidence candidates -> drawn via /desk/draw ->
//    candidates added as uiControls l1.. and annotated image sent back -> planner picks target id -> resolved click.
import http from 'node:http'

let cardState = []
const drawCalls = []
const srv = http.createServer((req, res) => {
  if (req.method === 'GET' && req.url === '/card') {
    res.writeHead(200, { 'content-type': 'application/json' })
    res.end(JSON.stringify({ controls: cardState }))
    return
  }
  if (req.method === 'POST' && req.url === '/draw') {
    let b = ''
    req.on('data', (d) => { b += d })
    req.on('end', () => {
      try { drawCalls.push(JSON.parse(b)) } catch {}
      res.writeHead(200, { 'content-type': 'application/json' })
      res.end(JSON.stringify({ image: 'data:image/png;base64,ANNOTATED' }))
    })
    return
  }
  res.writeHead(404); res.end('{}')
})
await new Promise((r) => srv.listen(0, '127.0.0.1', r))
const port = srv.address().port
process.env.SKYDIVE_UI_CARD_URL = `http://127.0.0.1:${port}/card`
process.env.SKYDIVE_DRAW_URL = `http://127.0.0.1:${port}/draw`
process.env.SKYDIVE_DESK_VERIFY = 'off'

const mod = await import('file:///C:/Users/user/AppData/Local/Programs/Open%20Skydive/resources/app/desktop/chat-vision.mjs')
const { planChatVision } = mod
const IMG = 'data:image/png;base64,AAAA'
const provider = { chatUrl: 'http://127.0.0.1:8082/v1/chat/completions', chatKey: 'k', model: 'deepseek-flash' }

function mkSend(plan) {
  const st = { main: 0, locate: 0, mainBodies: [], locateBodies: [] }
  const send = async (url, init) => {
    const body = JSON.parse(init.body)
    const sys = body.messages[0].content
    if (typeof sys === 'string' && sys.includes('object locator')) {
      st.locate++
      st.locateBodies.push(body)
      const r = plan.locates[Math.min(st.locate - 1, plan.locates.length - 1)] || { candidates: [] }
      return new Response(JSON.stringify({ choices: [{ message: { content: JSON.stringify(r) } }] }), { status: 200, headers: { 'content-type': 'application/json' } })
    }
    if (typeof sys === 'string' && sys.includes('risk guardrail')) throw new Error('verify path should not run here')
    st.main++
    st.mainBodies.push(body)
    const m = plan.mains[Math.min(st.main - 1, plan.mains.length - 1)]
    const hdr = { 'content-type': 'application/json' }
    const content = JSON.stringify({ actions: m })
    if (body.stream) {
      hdr['content-type'] = 'text/event-stream'
      const half = Math.ceil(content.length / 2)
      const ev = (d) => 'data: ' + JSON.stringify(d) + '\n\n'
      const sse = ev({ choices: [{ index: 0, delta: { content: content.slice(0, half) } }] })
        + ev({ choices: [{ index: 0, delta: { content: content.slice(half) } }] })
        + ev({ choices: [{ index: 0, delta: {}, finish_reason: 'stop' }] })
        + 'data: [DONE]\n\n'
      return new Response(sse, { status: 200, headers: hdr })
    }
    return new Response(JSON.stringify({ choices: [{ message: { content }, finish_reason: 'stop' }] }), { status: 200, headers: hdr })
  }
  return { send, st }
}

function mkTask(events, goal, history = []) {
  return { goal, history, rounds: 2, config: { speed: 'fast' }, onStreamAction: (c, i) => events.push([c.name, i]) }
}

let ok = 0, bad = 0
const check = (name, cond, extra = '') => { if (cond) { ok++; console.log('  PASS ' + name) } else { bad++; console.log('  FAIL ' + name + ' ' + extra) } }

// 1) readback: typed text present in Document value -> done accepted without extra round
{
  cardState = [{ id: 'u1', name: '文本编辑器', role: 'Document', x: 307, y: 390, w: 581, h: 594, value: 'hello world' }]
  const events = []
  const { send, st } = mkSend({ mains: [[{ name: 'done', text: '已输入 hello world' }]] })
  const res = await planChatVision(provider, mkTask(events, '打开记事本，输入 hello world', [{ name: 'type', text: 'hello world' }]), IMG, undefined, send)
  check('1 回读通过：done 直接接受（1 轮）', st.main === 1 && res.length === 1 && res[0].name === 'done', `${st.main} ${JSON.stringify(res)}`)
}

// 2) readback: typed text missing -> replan with validationFeedback; planner sends a click -> accepted
{
  cardState = [{ id: 'u1', name: '文本编辑器', role: 'Document', x: 307, y: 390, w: 581, h: 594, value: '' }]
  const events = []
  const { send, st } = mkSend({ mains: [[{ name: 'done', text: '完成' }], [{ name: 'click', x: 307, y: 390 }]] })
  const res = await planChatVision(provider, mkTask(events, '打开记事本，输入 hello world', [{ name: 'click', x: 307, y: 390 }, { name: 'type', text: 'hello world' }]), IMG, undefined, send)
  const secondUser = st.mainBodies[1].messages[1].content[0].text
  check('2 文本回读不过：带 validationFeedback 重规划', st.main === 2 && secondUser.includes('validationFeedback') && secondUser.includes('hello world'), secondUser.slice(0, 160))
  check('2 重规划改为 click 后接受', res.length === 1 && res[0].name === 'click' && res[0].x === 307, JSON.stringify(res))
}

// 3) readback: typed text missing, done again -> throws 结果校验未通过
{
  cardState = [{ id: 'u1', name: '文本编辑器', role: 'Document', x: 307, y: 390, w: 581, h: 594, value: '' }]
  const events = []
  const { send, st } = mkSend({ mains: [[{ name: 'done', text: '完成' }], [{ name: 'done', text: '完成' }]] })
  let err = null
  try { await planChatVision(provider, mkTask(events, '打开记事本，输入 hello world', [{ name: 'type', text: 'hello world' }]), IMG, undefined, send) } catch (e) { err = e }
  check('3 两次回读不过抛错 结果校验未通过', err && err.message.startsWith('结果校验未通过：') && err.message.includes('UIA 回读校验未通过') && st.main === 2, String(err && err.message))
}

// 4) readback: calculator display 1,081 matches 23 乘 47 -> accepted
{
  cardState = [{ id: 'u1', name: '显示为 1,081', role: 'Text', x: 547, y: 350, w: 458, h: 112 }]
  const events = []
  const { send, st } = mkSend({ mains: [[{ name: 'done', text: '23 × 47 = 1,081' }]] })
  const res = await planChatVision(provider, mkTask(events, '打开计算器，计算 23 乘 47', []), IMG, undefined, send)
  check('4 计算器回读 1,081 匹配 23 乘 47', st.main === 1 && res[0].name === 'done', `${st.main}`)
}

// 5) readback: calculator display wrong -> replan; wrong again -> throws with expected value
{
  cardState = [{ id: 'u1', name: '显示为 1', role: 'Text', x: 547, y: 350, w: 458, h: 112 }]
  const events = []
  const { send, st } = mkSend({ mains: [[{ name: 'done', text: '算好了' }], [{ name: 'done', text: '算好了' }]] })
  let err = null
  try { await planChatVision(provider, mkTask(events, '打开计算器，计算 23 乘 47', []), IMG, undefined, send) } catch (e) { err = e }
  check('5 计算器回读不符：重规划一次后抛错含目标值 1081', err && err.message.includes('结果校验未通过') && err.message.includes('1081') && st.main === 2, String(err && err.message))
}

// 6) readback: sequential arithmetic "7 乘 8 加 9" expects 65
{
  cardState = [{ id: 'u1', name: '显示为 65', role: 'Text', x: 547, y: 350, w: 458, h: 112 }]
  const events = []
  const { send, st } = mkSend({ mains: [[{ name: 'done', text: '65' }]] })
  await planChatVision(provider, mkTask(events, '打开计算器，计算 7 乘 8 加 9', []), IMG, undefined, send)
  check('6 连续运算 7 乘 8 加 9 回读 65 通过', st.main === 1)
}

// 7) locate: done paused -> locator candidates drawn + re-plan with annotated image & l1 target resolved
{
  cardState = [{ id: 'u1', name: '任务栏', role: 'Pane', x: 500, y: 978, w: 1000, h: 44 }]
  const events = []
  drawCalls.length = 0
  const { send, st } = mkSend({
    mains: [[{ name: 'done', text: 'paused: cannot find Notepad icon' }], [{ name: 'click', target: 'l1' }]],
    locates: [{ candidates: [{ label: 'Notepad icon', x: 300, y: 300, w: 60, h: 40, confidence: 0.86 }] }],
  })
  const res = await planChatVision(provider, mkTask(events, '打开记事本，输入 hello world', []), IMG, undefined, send)
  check('7 触发定位：主路 2 轮 + 定位 1 次', st.main === 2 && st.locate === 1, `${st.main}/${st.locate}`)
  check('7 候选框送 /desk/draw（l1 300,300 60x40）', drawCalls.length === 1 && drawCalls[0].boxes.length === 1 && drawCalls[0].boxes[0].id === 'l1' && drawCalls[0].boxes[0].x === 300, JSON.stringify(drawCalls).slice(0, 120))
  const secondUser = JSON.parse(st.mainBodies[1].messages[1].content[0].text)
  check('7 第二轮带 locatorNote + l1 候选控件', typeof secondUser.locatorNote === 'string' && secondUser.uiControls.some((c) => c.id === 'l1' && c.role === 'Locate' && c.x === 300), JSON.stringify(secondUser.locatorNote || '').slice(0, 80))
  check('7 第二轮用画好框的图', st.mainBodies[1].messages[1].content[1].image_url.url === 'data:image/png;base64,ANNOTATED')
  check('7 target l1 解析成 click(300,300)', res.length === 1 && res[0].name === 'click' && res[0].x === 300 && res[0].y === 300, JSON.stringify(res))
}

// 8) locate returns no candidates -> fall through to original done (fail-open)
{
  cardState = [{ id: 'u1', name: '任务栏', role: 'Pane', x: 500, y: 978, w: 1000, h: 44 }]
  const events = []
  drawCalls.length = 0
  const { send, st } = mkSend({
    mains: [[{ name: 'done', text: 'paused: cannot find it' }]],
    locates: [{ candidates: [] }],
  })
  const res = await planChatVision(provider, mkTask(events, '打开记事本，输入 hello world', []), IMG, undefined, send)
  check('8 定位无候选：不画框、原 done 照常返回', st.main === 1 && st.locate === 1 && drawCalls.length === 0 && res[0].name === 'done', `${st.main}/${st.locate} draw=${drawCalls.length}`)
}

srv.close()
console.log(`\n${ok} passed, ${bad} failed`)
process.exit(bad ? 1 : 0)
