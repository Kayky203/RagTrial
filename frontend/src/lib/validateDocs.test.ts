import { describe, expect, it } from 'vitest'
// @ts-expect-error – arquivo .mjs sem tipos declarados
import { findMissingDocs } from '../../scripts/validate-docs.mjs'

describe('findMissingDocs', () => {
  it('lista arquivos ausentes do srcDir', () => {
    const docs = [
      { file: 'a.pdf', public: true },
      { file: 'b.pdf' },            // público implícito
      { file: 'c.pdf', public: false }, // oculto, ignorado
    ]
    const missing = findMissingDocs(docs, (f: string) => f === 'a.pdf')
    expect(missing.map((d: { file: string }) => d.file)).toEqual(['b.pdf'])
  })

  it('retorna vazio quando todos os arquivos existem', () => {
    const docs = [{ file: 'a.pdf' }, { file: 'b.pdf' }]
    expect(findMissingDocs(docs, () => true)).toHaveLength(0)
  })

  it('ignora entradas com public:false mesmo se ausentes', () => {
    const docs = [{ file: 'secret.pdf', public: false }]
    expect(findMissingDocs(docs, () => false)).toHaveLength(0)
  })
})
