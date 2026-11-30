// copies evals/results/*.json (runs + index.json) into public/data for the static dashboard
import { copyFileSync, existsSync, mkdirSync, readdirSync, rmSync } from 'node:fs'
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
