// copies evals/results/<corpus_id>/*.json into public/data/<corpus_id>/ for the static dashboard,
// then generates demo-chat.json from the latest run of the default corpus.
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

const resultsRoot = fileURLToPath(new URL('../../evals/results/', import.meta.url))
const dstRoot = fileURLToPath(new URL('../public/data/', import.meta.url))

// discover corpora: subdirectories of evals/results/ that contain index.json
const corpora = readdirSync(resultsRoot, { withFileTypes: true })
  .filter((e) => e.isDirectory())
  .map((e) => e.name)
  .filter((name) => existsSync(`${resultsRoot}${name}/index.json`))

if (corpora.length === 0) {
  console.error(`no corpus results found in ${resultsRoot}`)
  console.error('run: uv run --project backend python -m evals.run --name <name>')
  process.exit(1)
}

rmSync(dstRoot, { recursive: true, force: true })
mkdirSync(dstRoot, { recursive: true })

let totalFiles = 0
let latestRunId = null
let latestCorpus = null

for (const corpus of corpora) {
  const src = `${resultsRoot}${corpus}/`
  const dst = `${dstRoot}${corpus}/`
  mkdirSync(dst, { recursive: true })
  const files = readdirSync(src).filter((f) => f.endsWith('.json'))
  for (const f of files) copyFileSync(src + f, dst + f)
  totalFiles += files.length
  console.log(`copied ${files.length} file(s) to public/data/${corpus}: ${files.join(', ')}`)

  // track latest run across corpora by run index timestamp
  const index = JSON.parse(readFileSync(`${dst}index.json`, 'utf8'))
  if (index.runs.length > 0) {
    const numId = (id) => { const m = id.match(/(\d+)$/); return m ? parseInt(m[1], 10) : 0 }
    const best = index.runs.reduce((a, r) => numId(r.id) > numId(a.id) ? r : a)
    if (latestRunId === null || numId(best.id) > numId(latestRunId)) {
      latestRunId = best.id
      latestCorpus = corpus
    }
  }
}

console.log(`total: ${totalFiles} file(s) across ${corpora.length} corpus/corpora`)

// generate demo-chat.json from the latest run
if (latestRunId !== null) {
  const run = JSON.parse(readFileSync(`${dstRoot}${latestCorpus}/${latestRunId}.json`, 'utf8'))
  const demoCases = run.cases
    .filter((c) => c.answer)
    .map((c) => ({
      question: c.question,
      answer: c.answer,
      contexts: c.contexts.map((text) => ({ text, score: 0 })),
    }))
  writeFileSync(`${dstRoot}demo-chat.json`, JSON.stringify({ cases: demoCases }, null, 2))
  console.log(`generated demo-chat.json with ${demoCases.length} case(s) from ${latestCorpus}/${latestRunId}`)
}
