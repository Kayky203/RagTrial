# ADR-0002: Chunking por seção e por cabeçalho `##`

- **Status:** Aceita
- **Data:** 2026-12-01

## Contexto

O corpus kayky usa `curriculo.md` com cabeçalhos em MAIÚSCULAS (`EXPERIÊNCIA`, `NÃO TEM EXPERIÊNCIA COM`) e uma empresa/bloco por parágrafo em branco. O corpus empresa usa PDFs com páginas brutas. Com janelas de tamanho fixo, um bloco de emprego é cortado no meio e o cabeçalho da seção desaparece do chunk — o retriever perde o contexto de qual seção pertence a resposta.

## Decisão

Dois modos de chunking foram implementados, com despacho automático:

- **`chunk_by_section`** (padrão para `.md` sem `##`): um chunk por seção; seções grandes são empacotadas bloco a bloco até `chunk_size`; cada chunk mantém o cabeçalho da seção como prefixo; blocos nunca são divididos mesmo se maiores que `chunk_size`.
- **`chunk_by_heading`** (ativado quando o texto tem linhas `## `): um chunk por seção `##`; preamble e separadores `---` são descartados; corpo não fragmentado; chunk prefixado com `"Projeto: <título>"`.
- **PDF:** um chunk por página, prefixado com `[<arquivo> p.<N>]`; página longa é dividida em parágrafos se ultrapassar `chunk_size`.

`chunk_source()` despacha automaticamente pelo conteúdo do arquivo (presença de `## `), sem depender do nome do arquivo.

## Alternativas consideradas

- **Janela de tamanho fixo como padrão (`chunk_by_size`):** implementada e mantida como opção (`--chunk-strategy size`), mas não é o padrão. Corta job entries ao meio e perde cabeçalhos de seção.
- **Um chunk por bloco (parágrafo):** perde o contexto do cabeçalho da seção; listas curtas com linhas em branco (como `NÃO TEM EXPERIÊNCIA COM`) ficam fragmentadas em chunks de uma linha.
- **Detecção do formato de chunking pelo nome do arquivo:** frágil ao renomear; a presença de `## ` é uma propriedade do conteúdo, não do nome.

## Consequências

### Ganhos
- Listas como `NÃO TEM EXPERIÊNCIA COM` ficam em um único chunk — essencial para casos `no_answer`.
- Cada chunk carrega o cabeçalho da seção: o retriever tem contexto completo.
- Chunks de projeto (`## Empresa Alpha`) são atômicos: title + body recuperados juntos.
- Estratégia registrada em `RunConfig.chunk_strategy`: runs com estratégias diferentes não são comparados erroneamente.

### Perdas
- Lógica de chunking mais complexa que uma janela fixa.
- Blocos muito grandes não são divididos — um bloco oversized vira um chunk longo que pode ultrapassar o limite de contexto se `top_k` for alto.

## Evidências

- Implementação: `backend/app/rag.py` — `chunk_by_section`, `chunk_by_heading`, `chunk_source`, `_chunk_pdf_page`.
- Testes: `backend/tests/test_rag.py` — `test_nao_tem_experiencia_block_stays_in_one_chunk`, `test_chunk_by_heading_basic`.
- run-001 (baseline, strategy=section): 23/26; fidelidade e relevância 100% desde o início.
