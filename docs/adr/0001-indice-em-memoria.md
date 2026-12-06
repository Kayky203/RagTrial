# ADR-0001: Índice em memória, sem banco vetorial

- **Status:** Aceita
- **Data:** 2026-12-01

## Contexto

O pipeline RAG precisa armazenar embeddings de chunks e fazer busca por similaridade cosseno em tempo de execução. O corpus inicial (kayky) tem dezenas de chunks de Markdown; o corpus empresa adicionou PDFs, chegando a ~80 chunks totais. A regra do projeto proíbe banco de dados.

## Decisão

O índice de chunks e vetores é mantido em memória (`rag.Index`: duas listas paralelas). A similaridade é calculada com cosseno em Python puro (`rag.cosine`). Os embeddings são obtidos via `llm.embed` e cacheados em disco (`.cache/llm/`) — uma reinicialização não recalcula embeddings já conhecidos. O índice é construído na primeira requisição (`get_index`, lazy) e reaproveitado em chamadas seguintes via `_indexes: dict[tuple, Index]`.

## Alternativas consideradas

- **pgvector / SQLite-vec:** banco vetorial relacional; descartado pela regra do projeto (sem banco de dados) e pelo overhead de setup para dezenas de chunks.
- **FAISS / Chroma:** bibliotecas de índice vetorial em memória; descartadas por adicionar dependência sem ganho de performance em corpora de dezenas a centenas de chunks.
- **Construção no startup:** carregaria o índice antes da primeira requisição; descartado porque exige a chave de API no momento do import e atrasa o boot do servidor em testes.

## Consequências

### Ganhos
- Zero dependências extras; puro Python.
- Busca O(n) é imperceptível com dezenas de chunks (<1 ms).
- Embeddings em cache: restart não custa chamadas à API.
- Index lazy: testes que não precisam do RAG não constroem o índice.

### Perdas
- O(n) não escala para milhares de chunks sem degradação de latência.
- Sem persistência do índice: restart reconstrói o objeto em memória (embeddings vêm do cache de disco; o custo é de leitura, não de API).
- Sem suporte a múltiplos processos simultâneos: cada worker teria seu próprio índice.

## Evidências

- Implementação: `backend/app/rag.py` — funções `build_index`, `get_index`, `cosine`, `retrieve`.
- Cache de embeddings: `backend/app/llm.py` — classe `DiskCache`.
- Restrição de escopo do projeto: sem banco de dados; usar arquivos (jsonl/json) e estruturas em memória.
- Quando trocar: corpora de milhares de chunks, múltiplos workers ou busca aproximada (ANN) — aí pgvector, Chroma ou FAISS fariam sentido.
