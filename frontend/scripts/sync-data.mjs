// copies evals/results/<corpus_id>/*.json into public/data/<corpus_id>/ for the static dashboard,
// generates per-corpus demo-chat.json from the latest run, writes corpora.json manifest,
// and copies corpus source files (docs) to public/docs/<corpus_id>/.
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
import { findMissingDocs } from './validate-docs.mjs'

const resultsRoot = fileURLToPath(new URL('../../evals/results/', import.meta.url))
const dstRoot = fileURLToPath(new URL('../public/data/', import.meta.url))
const docsRoot = fileURLToPath(new URL('../public/docs/', import.meta.url))
const dataRoot = fileURLToPath(new URL('../../backend/data/', import.meta.url))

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

const numId = (id) => { const m = id.match(/(\d+)$/); return m ? parseInt(m[1], 10) : 0 }

for (const corpus of corpora) {
  const src = `${resultsRoot}${corpus}/`
  const dst = `${dstRoot}${corpus}/`
  mkdirSync(dst, { recursive: true })
  const files = readdirSync(src).filter((f) => f.endsWith('.json'))
  for (const f of files) copyFileSync(src + f, dst + f)
  totalFiles += files.length
  console.log(`copied ${files.length} file(s) to public/data/${corpus}: ${files.join(', ')}`)

  // per-corpus demo-chat.json: 5 casos guiados (2 fact, 2 synthesis, 1 no_answer)
  // apenas casos PT (sem _en), preferindo os que passaram no juiz
  const index = JSON.parse(readFileSync(`${dst}index.json`, 'utf8'))
  if (index.runs.length > 0) {
    const best = index.runs.reduce((a, r) => numId(r.id) > numId(a.id) ? r : a)
    const run = JSON.parse(readFileSync(`${dst}${best.id}.json`, 'utf8'))
    const passed = (c, cat) =>
      c.judge && (cat === 'no_answer' ? c.judge.refusal_ok === true : c.judge.correctness === true)
    const parseCtx = (text) => {
      const m = text.match(/^\[([^\]]+) p\.(\d+)\]/)
      return m ? { text, score: 0, source: m[1], page: parseInt(m[2], 10) } : { text, score: 0 }
    }
    const target = [
      { category: 'fact', count: 2 },
      { category: 'synthesis', count: 2 },
      { category: 'no_answer', count: 1 },
    ]
    const demoCases = []
    for (const { category, count } of target) {
      const pool = run.cases
        .filter((c) => c.category === category && !c.id.endsWith('_en') && c.answer)
        .sort((a, b) => (passed(b, category) ? 1 : 0) - (passed(a, category) ? 1 : 0))
      if (pool.length < count) {
        console.error(`demo-chat: ${corpus}/${category}: precisa de ${count}, encontrou ${pool.length} caso(s) PT`)
        process.exit(1)
      }
      demoCases.push(...pool.slice(0, count).map((c) => ({
        id: c.id,
        category: c.category,
        question: c.question,
        answer: c.answer,
        sources: c.contexts.map(parseCtx),
      })))
    }
    writeFileSync(`${dst}demo-chat.json`, JSON.stringify(demoCases, null, 2))
    console.log(`generated ${corpus}/demo-chat.json with ${demoCases.length} guided case(s) from ${best.id}`)
  }
}

console.log(`total: ${totalFiles} file(s) across ${corpora.length} corpus/corpora`)

// corpora.json manifest from backend/data/*/corpus.json
const corpusMeta = []
for (const corpus of corpora) {
  const metaPath = `${dataRoot}${corpus}/corpus.json`
  if (existsSync(metaPath)) {
    corpusMeta.push(JSON.parse(readFileSync(metaPath, 'utf8')))
  }
}
writeFileSync(`${dstRoot}corpora.json`, JSON.stringify(corpusMeta, null, 2))
console.log(`generated corpora.json with ${corpusMeta.length} entry/entries`)

// copia arquivos-fonte (docs) para public/docs/<corpus>/ e escreve manifest.json
rmSync(docsRoot, { recursive: true, force: true })
for (const corpus of corpora) {
  const metaPath = `${dataRoot}${corpus}/corpus.json`
  if (!existsSync(metaPath)) continue
  const meta = JSON.parse(readFileSync(metaPath, 'utf8'))
  const docEntries = (meta.docs ?? []).filter((d) => d.public !== false)
  if (docEntries.length === 0) continue

  const dstDir = `${docsRoot}${corpus}/`
  mkdirSync(dstDir, { recursive: true })

  const srcDir = `${dataRoot}${corpus}/sources/`
  // falha em vez de ignorar silenciosamente
  const missing = findMissingDocs(docEntries, (f) => existsSync(`${srcDir}${f}`))
  if (missing.length > 0) {
    for (const d of missing) console.error(`docs: arquivo ausente: ${srcDir}${d.file}`)
    process.exit(1)
  }
  const copied = []
  for (const doc of docEntries) {
    copyFileSync(`${srcDir}${doc.file}`, `${dstDir}${doc.file}`)
    // manifest não expõe a flag "public" (já filtrado)
    const { public: _pub, ...entry } = doc
    copied.push(entry)
  }

  const manifest = {
    corpus_id: corpus,
    fictional: meta.fictional ?? false,
    docs: copied,
  }
  writeFileSync(`${dstDir}manifest.json`, JSON.stringify(manifest, null, 2))
  console.log(`docs: ${copied.length} arquivo(s) → public/docs/${corpus}: ${copied.map((d) => d.file).join(', ')}`)
}
