// Stands in for Ollama and Crossref during end-to-end tests, so the real UI,
// API and pipelines run without a model or the internet.
// Words in the submitted text choose the behaviour: OUTAGE, SLOW, ALLGOOD.
import { createServer } from 'node:http'

const LECUN = {
  title: ['Deep learning'], DOI: '10.1038/nature14539', issued: { 'date-parts': [[2015, 5]] },
  author: [{ family: 'LeCun' }, { family: 'Bengio' }, { family: 'Hinton' }],
}

function answer(system, user) {
  if (system.includes('requirements analyst')) return { criteria: [{ id: 'c1', description: 'the function', kind: 'function' }] }
  if (system.includes('SCOPE CREEP')) {
    const names = [...user.split('FUNCTIONS FOUND IN CODE:')[1].matchAll(/^- ([\w.]+)\(/gm)].map((m) => m[1])
    return { results: names.map((n) => ({
      function_name: n,
      verdict: n.includes('analytics') ? 'scope_creep' : 'in_scope',
      justification: n.includes('analytics') ? 'The spec does not mention tracking.' : 'The spec asks for it.',
    })) }
  }
  if (system.includes("LOGIC plausibly")) {
    const name = user.split('FUNCTION UNDER REVIEW:')[1].match(/def (\w+)/)[1]
    return { function_name: name, verdict: 'pass', reason: 'The logic matches the spec.' }
  }
  const { passages, claims } = JSON.parse(user)
  return { results: claims.map(({ id, claim, passages: [first] }) => {
    const quote = passages[first].split(/(?<=\.)\s/)
    if (claim.includes('2.1 million')) return { id, verdict: 'contradicted', quote: 'cost 1.2 million crowns', reason: 'The source gives a different cost.' }
    if (claim.includes('painted')) return { id, verdict: 'unsupported', quote: '', reason: 'The source does not mention paint.' }
    return { id, verdict: 'supported', quote: quote.find((s) => s.includes(claim.split(' ').at(-1).slice(0, 4))) ?? quote[0], reason: 'The source says so.' }
  }) }
}

createServer(async (request, response) => {
  const send = (status, body) => { response.writeHead(status, { 'Content-Type': 'application/json' }); response.end(JSON.stringify(body)) }
  if (request.url === '/api/tags') return send(200, { models: [{ name: 'fake-model' }] })
  if (request.url.startsWith('/crossref')) return request.url.includes('nature14539') ? send(200, { message: LECUN }) : send(404, {})
  if (request.url.startsWith('/doi')) return send(404, { responseCode: 100 })
  if (request.url !== '/api/chat') return send(404, {})
  let body = ''
  for await (const chunk of request) body += chunk
  const [system, user] = JSON.parse(body).messages.map((m) => m.content)
  if (user.includes('OUTAGE') && system.includes('SCOPE CREEP')) return send(400, { error: 'simulated outage' })
  await new Promise((done) => setTimeout(done, user.includes('SLOW') ? 2500 : 100))
  send(200, { model: 'fake-model', created_at: new Date().toISOString(), done: true, done_reason: 'stop',
    message: { role: 'assistant', content: JSON.stringify(answer(system, user)) } })
}).listen(9911, '127.0.0.1')
