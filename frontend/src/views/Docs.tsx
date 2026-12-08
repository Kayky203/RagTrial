import { useEffect, useState } from 'react'
import { MarkdownContent } from '../components/MarkdownContent'
import { Empty, Loading } from '../components/States'
import type { DocEntry, DocManifest } from '../lib/api'
import { loadDocManifest, useAsync } from '../lib/data'
import { href, navigate } from '../lib/route'

interface DocsProps {
  corpusId: string
  params: URLSearchParams
}

function PdfViewer({ url }: { url: string }) {
  return (
    <iframe
      className="doc-iframe"
      src={url}
      title="Visualizador de PDF"
      aria-label="Documento PDF"
    />
  )
}

function MdViewer({ url }: { url: string }) {
  const [content, setContent] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    setContent(null)
    setError(null)
    fetch(url)
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`)
        return r.text()
      })
      .then(setContent)
      .catch((e: unknown) => setError(String(e)))
  }, [url])

  if (error) return <p className="doc-error">Erro ao carregar documento: {error}</p>
  if (content === null) return <Loading label="Carregando…" />
  return (
    <div className="doc-md-wrap">
      <MarkdownContent>{content}</MarkdownContent>
    </div>
  )
}

function DocViewer({
  entry,
  page,
  corpusId,
}: {
  entry: DocEntry
  page: number
  corpusId: string
}) {
  const base = import.meta.env.BASE_URL as string
  const fileUrl = `${base}docs/${corpusId}/${entry.file}`

  if (entry.type === 'pdf') {
    const src = page > 1 ? `${fileUrl}#page=${page}` : fileUrl
    return <PdfViewer url={src} />
  }
  return <MdViewer url={fileUrl} />
}

function typeBadge(type: 'pdf' | 'md') {
  return (
    <span className={`doc-type-badge doc-type-badge--${type}`}>
      {type.toUpperCase()}
    </span>
  )
}

export function Docs({ corpusId, params }: DocsProps) {
  const manifestState = useAsync(() => loadDocManifest(corpusId), `docs:${corpusId}`)
  const selectedFile = params.get('doc')
  const selectedPage = Math.max(1, parseInt(params.get('page') ?? '1', 10) || 1)

  // seleciona o primeiro doc automaticamente quando nenhum está na URL
  useEffect(() => {
    if (
      manifestState.status === 'ok' &&
      !selectedFile &&
      manifestState.data.docs.length > 0
    ) {
      navigate('documentos', { corpus: corpusId, doc: manifestState.data.docs[0].file })
    }
  }, [manifestState, selectedFile, corpusId])

  if (manifestState.status === 'loading') return <Loading label="Carregando documentos…" />

  if (manifestState.status === 'error') {
    return (
      <Empty title="Documentos não disponíveis">
        <p>
          Execute <code>npm run sync-data</code> para gerar os arquivos estáticos.
        </p>
      </Empty>
    )
  }

  const { fictional, docs } = manifestState.data as DocManifest

  if (docs.length === 0) {
    return <Empty title="Nenhum documento público neste corpus" />
  }

  const selected: DocEntry | undefined =
    docs.find((d) => d.file === selectedFile) ?? docs[0]

  return (
    <div className="docs-layout">
      {/* sidebar com lista de arquivos */}
      <aside className="docs-sidebar" aria-label="Lista de documentos">
        {docs.map((doc) => {
          const active = doc.file === selected?.file
          return (
            <a
              key={doc.file}
              href={href('documentos', { corpus: corpusId, doc: doc.file })}
              className={`docs-sidebar-item${active ? ' docs-sidebar-item--active' : ''}`}
              aria-current={active ? 'page' : undefined}
            >
              <div className="docs-sidebar-item-header">
                {typeBadge(doc.type)}
                {fictional && (
                  <span className="doc-fictional-badge">fictício</span>
                )}
              </div>
              <span className="docs-sidebar-item-title">{doc.title}</span>
              {doc.description && (
                <span className="docs-sidebar-item-desc">{doc.description}</span>
              )}
            </a>
          )
        })}
      </aside>

      {/* painel de visualização */}
      <section className="docs-viewer" aria-label="Visualizador de documento">
        {selected ? (
          <DocViewer entry={selected} page={selectedPage} corpusId={corpusId} />
        ) : (
          <Empty title="Selecione um documento" />
        )}
      </section>
    </div>
  )
}
