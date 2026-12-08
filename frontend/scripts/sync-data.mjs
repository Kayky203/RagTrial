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

  // per-corpus demo-chat.json: apenas sugestoes do corpus, do último run com resposta
  const index = JSON.parse(readFileSync(`${dst}index.json`, 'utf8'))
  if (index.runs.length > 0) {
    const best = index.runs.reduce((a, r) => numId(r.id) > numId(a.id) ? r : a)
    const run = JSON.parse(readFileSync(`${dst}${best.id}.json`, 'utf8'))
    const metaPath = `${dataRoot}${corpus}/corpus.json`
    const sugestoeTexts = existsSync(metaPath)
      ? new Set(JSON.parse(readFileSync(metaPath, 'utf8')).sugestoes?.map((s) => s.text.toLowerCase()) ?? [])
      : new Set()
    const demoCases = run.cases
      .filter((c) => c.answer && sugestoeTexts.has(c.question.toLowerCase()))
      .map((c) => ({
        question: c.question,
        answer: c.answer,
        // extrai source/page do prefixo "[arquivo.pdf p.N]" presente em chunks de PDF
        contexts: c.contexts.map((text) => {
          const m = text.match(/^\[([^\]]+) p\.(\d+)\]/)
          return m ? { text, score: 0, source: m[1], page: parseInt(m[2], 10) }
                   : { text, score: 0 }
        }),
      }))
    writeFileSync(`${dst}demo-chat.json`, JSON.stringify({ cases: demoCases }, null, 2))
    console.log(`generated ${corpus}/demo-chat.json with ${demoCases.length} case(s) from ${best.id} (sugestoes only)`)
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
