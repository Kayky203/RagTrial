# ADR-0011: Ingestão de PDF com pypdf em modo layout

- **Status:** Aceita
- **Data:** 2026-12-05

## Contexto

O corpus empresa é composto de PDFs (catálogos, contratos, tabelas de preço). PDFs com tabelas precisam de extração que preserve o alinhamento de colunas; extração ingênua (modo plain) desfaz as linhas de tabela em linhas separadas, perdendo a associação entre célula e coluna.

## Decisão

- **Biblioteca:** `pypdf` com `extraction_mode="layout"` como padrão (`PDF_EXTRACT_MODE = "layout"`).
- **Fallback:** se o modo layout retornar texto vazio para uma página, a extração é repetida com `extraction_mode="plain"` — garante indexação de PDFs sem estrutura tabular.
- **Granularidade:** uma página = um ou mais chunks. Se o texto da página exceder `chunk_size`, é dividido por parágrafos em branco; parágrafos oversized ficam inteiros.
- **Rastreabilidade:** cada chunk é prefixado com `[<arquivo> p.<N>]`, exibido na UI como "Documentos consultados (p.N)".
- **Hash:** `corpus_hash` inclui `pdf_extract_mode` quando o corpus tem PDFs; corpora md-only não são afetados.

## Alternativas consideradas

- **PDFMiner:** mais pesado, sem fallback limpo para PDFs sem estrutura.
- **LangChain PDF loaders:** dependência desnecessária; adiciona uma camada de abstração sobre pypdf sem ganho para o caso de uso.
- **Chunk por parágrafo em vez de por página:** perde a âncora de página, dificulta citar a fonte ao usuário.
- **Chunk do documento inteiro:** ruído excessivo; uma página irrelevante contamina o contexto.

## Consequências

### Ganhos
- Tabelas de PDF são preservadas em uma linha por linha de tabela, não fragmentadas.
- Fallback automático: PDFs sem layout estruturado ainda são indexados.
- Localização (`p.N`) exibida na UI e registrada nos contextos do run.
- `pypdf` é import local (`rag.py`) — corpora md-only não precisam da dependência.

### Perdas
- PDFs com colunas múltiplas podem produzir texto intercalado mesmo com modo layout.
- Chunk por página pode incluir cabeçalhos e rodapés repetitivos — ruído por recuperação.
- `pypdf` como dependência opcional: corpora md-only funcionam sem ela, mas o erro aparece apenas na primeira tentativa de indexar um PDF.

## Evidências

- Implementação: `backend/app/rag.py` — `_extract_pdf_pages`, `_chunk_pdf_page`, `build_index`.
- Corpus: `backend/data/empresa/sources/` — PDFs da Vitta Distribuidora.
- Testes: `backend/tests/test_rag.py` — `test_pdf_chunks_carry_page_metadata`, `test_pdf_chunk_prefix_format`, `test_corpus_hash_includes_mode_when_pdf_present`.
- Commit: `feat: ingestão de PDF validada (21 chunks da empresa)` (2026-12-06).
- Run validação: `evals/results/empresa/run-001` — 21 chunks indexados, 21/22 casos aprovados.
