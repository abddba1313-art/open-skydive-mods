// patched (5.2.7 WS transport): when SKYDIVE_WS_HUB is set, keep ONE persistent
// WebSocket to the local longctx hub and multiplex requests by id (long-connection).
// Falls back to normal fetch when the env var is absent.
let hubSocket = null
const hubPending = new Map()
let hubSeq = 0
function wsHubFetch(urlString, init = {}) {
  const signal = init?.signal
  return new Promise((resolve, reject) => {
    let ws = hubSocket
    if (!ws || (ws.readyState !== 0 && ws.readyState !== 1)) {
      ws = new WebSocket(process.env.SKYDIVE_WS_HUB)
      hubSocket = ws
      ws.addEventListener('message', (ev) => {
        let m
        try { m = JSON.parse(typeof ev.data === 'string' ? ev.data : String(ev.data)) } catch { return }
        const p = hubPending.get(m.id)
        if (!p) return
        if (m.type === 'head') p.head(m)
        else if (m.type === 'chunk') p.chunk(Buffer.from(m.data, 'base64'))
        else if (m.type === 'end') { hubPending.delete(m.id); p.end() }
        else if (m.type === 'error') { hubPending.delete(m.id); p.fail(new Error(m.message || 'WS hub error')) }
      })
      const drop = () => {
        if (hubSocket === ws) hubSocket = null
        for (const [id, p] of [...hubPending]) {
          p.fail(new Error('WS hub 连接断开'))
        }
        hubPending.clear()
      }
      ws.addEventListener('close', drop)
      ws.addEventListener('error', () => {})
    }
    const id = String(++hubSeq)
    const path = (() => { try { const u = new URL(urlString); return u.pathname + (u.search || '') } catch { return '/v1/chat/completions' } })()
    let body = init?.body
    try { if (typeof body === 'string') body = JSON.parse(body) } catch {}
    let controller = null
    const queue = []
    let finished = false
    let headSent = false
    const entry = {
      head(m) {
        headSent = true
        const headers = new Headers()
        for (const [k, v] of Object.entries(m.headers || {})) { try { headers.set(k, v) } catch {} }
        const stream = new ReadableStream({
          start(c) { controller = c; for (const b of queue) c.enqueue(b); queue.length = 0 },
        })
        resolve(new Response(stream, { status: m.status || 200, headers }))
      },
      chunk(bytes) {
        if (finished) return
        if (controller) controller.enqueue(new Uint8Array(bytes))
        else queue.push(new Uint8Array(bytes))
      },
      end() {
        if (finished) return
        finished = true
        if (controller) { try { controller.close() } catch {} }
        else if (!headSent) reject(new Error('WS hub closed without response'))
      },
      fail(err) {
        if (finished) return
        finished = true
        if (controller) { try { controller.error(err) } catch {} }
        if (!headSent) reject(err)
      },
    }
    hubPending.set(id, entry)
    const sendReq = () => {
      let xh = {}
      try {
        const H = init?.headers
        if (H && typeof H.forEach === 'function') H.forEach((v, k) => { if (String(k).toLowerCase().startsWith('x-desk-')) xh[k] = String(v) })
        else if (H && typeof H === 'object') for (const [k, v] of Object.entries(H)) if (String(k).toLowerCase().startsWith('x-desk-')) xh[k] = String(v)
      } catch {}
      try { ws.send(JSON.stringify({ type: 'req', id, path, body, headers: xh })) } catch (e) { hubPending.delete(id); entry.fail(e) }
    }
    const abort = () => {
      if (!hubPending.has(id)) return
      hubPending.delete(id)
      try { ws.send(JSON.stringify({ type: 'cancel', id })) } catch {}
      entry.fail(new DOMException('Aborted', 'AbortError'))
    }
    if (signal) {
      if (signal.aborted) return abort()
      signal.addEventListener('abort', abort, { once: true })
    }
    if (ws.readyState === 1) sendReq()
    else ws.addEventListener('open', sendReq, { once: true })
  })
}

