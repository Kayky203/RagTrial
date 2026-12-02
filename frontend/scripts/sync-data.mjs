// copies evals/results/*.json (runs + index.json) into public/data for the static dashboard,
// then generates demo-chat.json from the latest run for the Chat view demo mode.
import {
  copyFileSync,
  existsSync,
  mkdirSync,
  readFileSync,
  readdirSync,
  rmSync,
  writeFileSync,
} from 'node:fs'
import { fileURLToPath } from 'node:url'

const src = fileURLToPath(new URL('../../evals/results/', import.meta.url))
const dst = fileURLToPath(new URL('../public/data/', import.meta.url))

if (!existsSync(`${src}index.json`)) {
  console.error(`no index.json in ${src}`)
  console.error('run: uv run --project backend python -m evals.run --rebuild-index')
  process.exit(1)
}

rmSync(dst, { recursive: true, force: true })
mkdirSync(dst, { recursive: true })
const files = readdirSync(src).filter((f) => f.endsWith('.json'))
for (const f of files) copyFileSync(src + f, dst + f)
console.log(`copied ${files.length} file(s) to public/data: ${files.join(', ')}`)

// generate demo-chat.json from the latest run (question, answer, contexts as scored items)
const index = JSON.parse(readFileSync(`${dst}index.json`, 'utf8'))
if (index.runs.length > 0) {
  const numId = (id) => { const m = id.match(/(\d+)$/); return m ? parseInt(m[1], 10) : 0 }
  const latestId = index.runs.reduce((best, r) => numId(r.id) > numId(best.id) ? r : best).id
  const run = JSON.parse(readFileSync(`${dst}${latestId}.json`, 'utf8'))
  const demoCases = run.cases
    .filter((c) => c.answer)
    .map((c) => ({
      question: c.question,
      answer: c.answer,
      // run contexts are plain strings; score is not stored, use 0 as placeholder
      contexts: c.contexts.map((text) => ({ text, score: 0 })),
    }))
  writeFileSync(`${dst}demo-chat.json`, JSON.stringify({ cases: demoCases }, null, 2))
  console.log(`generated demo-chat.json with ${demoCases.length} case(s) from ${latestId}`)
}
