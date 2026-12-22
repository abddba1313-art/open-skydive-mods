// Offline regression for patch 11 (5.2.7z5 quota retry): 429 -> backoff -> retry.
import { pathToFileURL } from 'url'
process.env.SKYDIVE_QUOTA_RETRY_MS = '50'
const app = 'C:/Users/user/AppData/Local/Programs/Open Skydive/resources/app'
const { requestPlan } = await import(pathToFileURL(app + '/desktop/action-stream.mjs'))
const sse = (text) => 'data: ' + JSON.stringify({ id: 'x', object: 'chat.completion.chunk', choices: [{ index: 0, delta: { content: text }, finish_reason: null }] }) + '\n\n'
  + 'data: ' + JSON.stringify({ id: 'x', object: 'chat.completion.chunk', choices: [{ index: 0, delta: {}, finish_reason: 'stop' }] }) + '\n\n'
  + 'data: [DONE]\n\n'
const okResp = () => new Response(sse('{"actions":[{"name":"click","x":10,"y":20}]}'), { status: 200, headers: { 'content-type': 'text/event-stream' } })
const limitResp = () => new Response(JSON.stringify({ error: { message: 'Allocated quota exceeded' } }), { status: 429, headers: { 'content-type': 'application/json' } })
const task = () => ({ config: { speed: 'fast' }, onStreamAction() {}, controls: null, reviewing: false })
let pass = 0, fail = 0
const check = (name, cond) => { if (cond) { pass++; console.log('  PASS', name) } else { fail++; console.log('  FAIL', name) } }

// 1: one 429 then success -> resolves, send called twice
{
  let n = 0
  const send = async () => { n++; return n === 1 ? limitResp() : okResp() }
  const r = await requestPlan(task(), new AbortController().signal, send, { protocol: 'chat' })
  check('429 once then retry succeeds', r.data?.choices?.[0]?.message?.content?.includes('click') && n === 2)
}
// 2: persistent 429 -> bounded 3 attempts, returns res (no throw)
{
  let n = 0
  const send = async () => { n++; return limitResp() }
  const r = await requestPlan(task(), new AbortController().signal, send, { protocol: 'chat' })
  check('persistent 429 bounded to 3 attempts', n === 3 && r.res?.status === 429)
}
// 3: no 429 -> single attempt
{
  let n = 0
  const send = async () => { n++; return okResp() }
  await requestPlan(task(), new AbortController().signal, send, { protocol: 'chat' })
  check('no 429 single attempt', n === 1)
}
console.log(`\n${pass} passed, ${fail} failed`)
process.exit(fail ? 1 : 0)
