// Test double for end-to-end runs: answers like Groq's chat completions endpoint, so the real
// Groq SDK in the API talks HTTP to it. It is never used outside the e2e tests.
// GET /__requests returns the message texts it received (to check PII masking).
import { createServer } from 'node:http'

const port = Number(process.env.STUB_PORT ?? 8030)
const received = []
const suggestion = {
  category: 'network',
  priority: 'medium',
  reply: 'Thanks for reporting this. Please restart the VPN client and tell us if it still drops.',
  reason: 'The connection drops, which points to the network.',
  confidence: 0.86,
}
const usage = { prompt_tokens: 512, completion_tokens: 96, total_tokens: 608 }
const answer = ['Try ', 'restarting ', 'the VPN ', 'client, ', 'then sign in again.']
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

// Day 15: requests with `tools` come from the Ticket Assistant agent (OpenAI Agents SDK).
// A fixed script: "comment ... ticket N" -> add_comment; anything else -> search_tickets;
// after a tool result -> a short answer that lists the ticket titles the tool returned.
const textOf = (content) => (Array.isArray(content) ? content.map((p) => p.text ?? '').join('') : String(content ?? ''))
function agentMessage(messages) {
  const last = messages.at(-1)
  if (last.role === 'tool') {
    const titles = [...textOf(last.content).matchAll(/\\?"title\\?": \\?"([^"\\]+)/g)].map((m) => m[1])
    return { role: 'assistant', content: `Stub agent: I found ${titles.length} ticket(s): ${titles.join('; ')}.` }
  }
  const asked = textOf(last.content)
  const ticket = /ticket #?(\d+)/i.exec(asked)
  const call = /comment/i.test(asked) && ticket
    ? { name: 'add_comment', arguments: { ticket_id: Number(ticket[1]), body: 'Could you give me an update, please?' } }
    : { name: 'search_tickets', arguments: { status: 'open' } }
  return {
    role: 'assistant',
    content: null,
    tool_calls: [{ id: `call_${received.length}`, type: 'function', function: { name: call.name, arguments: JSON.stringify(call.arguments) } }],
  }
}

createServer(async (req, res) => {
  if (req.method === 'GET' && req.url === '/__requests') {
    res.writeHead(200, { 'content-type': 'application/json' })
    return res.end(JSON.stringify(received))
  }
  if (req.method === 'GET' && req.url === '/health') return res.end('ok')
  if (req.method !== 'POST' || !req.url.endsWith('/chat/completions')) {
    res.writeHead(404)
    return res.end()
  }
  let raw = ''
  for await (const chunk of req) raw += chunk
  const body = JSON.parse(raw)
  received.push(body.messages.map((m) => textOf(m.content)).join('\n'))
  const base = { id: 'stub', created: 1, model: body.model }
  if (body.tools) {
    const message = agentMessage(body.messages)
    res.writeHead(200, { 'content-type': 'application/json' })
    return res.end(JSON.stringify({
      ...base,
      object: 'chat.completion',
      choices: [{ index: 0, finish_reason: message.tool_calls ? 'tool_calls' : 'stop', message }],
      usage,
    }))
  }
  if (!body.stream) {
    res.writeHead(200, { 'content-type': 'application/json' })
    return res.end(JSON.stringify({
      ...base,
      object: 'chat.completion',
      choices: [{ index: 0, finish_reason: 'stop', message: { role: 'assistant', content: JSON.stringify(suggestion) } }],
      usage,
    }))
  }
  res.writeHead(200, { 'content-type': 'text/event-stream' })
  for (const piece of answer) {
    const chunk = { ...base, object: 'chat.completion.chunk', choices: [{ index: 0, delta: { content: piece }, finish_reason: null }] }
    res.write(`data: ${JSON.stringify(chunk)}\n\n`)
    await sleep(250) // slow enough that the page shows the answer growing
  }
  const last = { ...base, object: 'chat.completion.chunk', choices: [{ index: 0, delta: {}, finish_reason: 'stop' }], x_groq: { id: 'x', usage: { prompt_tokens: 40, completion_tokens: 12, total_tokens: 52 } } }
  res.write(`data: ${JSON.stringify(last)}\n\ndata: [DONE]\n\n`)
  res.end()
}).listen(port, '127.0.0.1')
