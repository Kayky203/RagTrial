<p align="center">
  <img src="frontend/public/images/logo/bot-rounded.png" width="64" alt="RagTrial">
</p>

<h1 align="center">RagTrial</h1>
<p align="center">Chat RAG sobre documentos reais, com um painel de evals (LLM-as-judge) que mede cada mudança no pipeline.</p>

<p align="center">
  <a href="https://kayky203.github.io/RagTrial/"><b>Ver demo</b></a>
  · respostas gravadas e perguntas ao vivo (limitadas por dia)
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=fff" alt="Python 3.12">
  <img src="https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=fff" alt="FastAPI">
  <img src="https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=000" alt="React 19">
  <img src="https://img.shields.io/badge/TypeScript-5.8-3178C6?logo=typescript&logoColor=fff" alt="TypeScript">
  <img src="https://img.shields.io/badge/Vite-6-646CFF?logo=vite&logoColor=fff" alt="Vite">
  <img src="https://img.shields.io/badge/Gemini-API-4285F4?logo=google&logoColor=fff" alt="Gemini API">
  <img src="https://img.shields.io/badge/pytest-8.3+-0A9EDC?logo=pytest&logoColor=fff" alt="pytest">
  <img src="https://img.shields.io/badge/ruff-0.8+-D7FF64?logo=ruff&logoColor=000" alt="ruff">
</p>

<p align="center">
  <img src="https://skillicons.dev/icons?i=python,fastapi,react,ts,vite,github" alt="stack icons">
</p>

<p align="center">
  <img src="frontend/public/images/explicacao/ragtrial-demo-curto.gif" alt="Demonstração: pergunta, fontes, documento e painel de evals" width="900">
</p>

---

## 🎯 Sobre o projeto

Um chat que responde perguntas sobre documentos e mostra os trechos usados em cada resposta. Há dois corpora, e um seletor na interface alterna entre eles:

- **`kayky`**: dois arquivos Markdown (`curriculo.md` e `projetos.md`) com experiência profissional real.
- **`empresa`**: cinco PDFs internos de uma empresa fictícia, a Vitta Distribuidora (contratos, receita, pedido de compra, política, memorando), indexados por página.

O chat é só metade do projeto. A outra metade é um **painel de evals**: um runner passa um dataset de perguntas com gabarito (32 em `kayky`, 28 em `empresa`) pelo pipeline, um segundo modelo (o juiz) avalia cada resposta, e o painel compara as execuções. Assim, cada mudança de prompt ou de parâmetro vira um número antes/depois, como "23/26 → 26/26, sem regressão em fidelidade", em vez de "acho que melhorou".

---

## ⚡ Início rápido

### Demo (sem chave de API)

```bash
make demo
```

Abre `http://localhost:5173`. O chat usa respostas pré-geradas do último run; nenhuma chave é necessária.

### Ao vivo (precisa de `GEMINI_API_KEY`)

1. **Instale as dependências:**
   ```bash
   make install
   ```
2. **Configure as variáveis de ambiente:**
   ```bash
   cp .env.example .env
   # preencha GEMINI_API_KEY, ANSWER_MODEL, JUDGE_MODEL e EMBED_MODEL
   ```
3. **Inicie o backend** (na raiz do projeto):
   ```bash
   make backend
   ```
   Confirme: `curl http://localhost:8000/health` → `{"status":"ok"}`
4. **Inicie o frontend** (em outro terminal, na raiz):
   ```bash
   make frontend
   ```
   Abra `http://localhost:5173`.

### Trocar portas

- **Frontend:** altere `server.port` em `frontend/vite.config.ts` e atualize `CORS_ORIGINS` no `.env`.
- **Backend:** `make backend PORT=9000` e atualize `VITE_API_URL` em `frontend/.env.live`.
- Porta do frontend diferente do valor em `CORS_ORIGINS` = chat bloqueado pelo CORS.

<details>
<summary>Sem make — comandos completos</summary>

```bash
# instalar
uv sync --project backend
npm install --prefix frontend

# backend (da raiz)
PYTHONPATH=backend uv run --project backend uvicorn app.main:app --reload --port 8000

# frontend — modo ao vivo (conecta ao back)
cd frontend && npm run dev:live

# frontend — modo demo (sem API, sem chave)
cd frontend && npm install && npm run sync-data && npm run dev
```

</details>

---

## 🚀 Começando

### Pré-requisitos

- Python 3.12+ com [uv](https://docs.astral.sh/uv/)
- Node 20+ com npm
- Chave de API do Google Gemini (plano gratuito funciona)

### 1. Configure as variáveis de ambiente

```bash
cp .env.example .env
# edite .env e preencha as variáveis obrigatórias
```

| Variável | Obrigatória | Valor/padrão |
|----------|:-----------:|--------------|
| `GEMINI_API_KEY` | ✓ | sua chave em [aistudio.google.com](https://aistudio.google.com/) |
| `ANSWER_MODEL` | ✓ | ex.: `gemini-2.0-flash` |
| `JUDGE_MODEL` | ✓ | ex.: `gemini-2.0-flash` |
| `EMBED_MODEL` | ✓ | ex.: `text-embedding-004` |
| `RAG_TOP_K` | — | `12` |
| `RAG_PROMPT_VERSION` | — | `answer_v7` |
| `LLM_RPM` | — | `10` (requisições/minuto) |
| `LLM_CACHE_DIR` | — | `.cache/llm` |
| `CORS_ORIGINS` | — | `http://localhost:5173` (dev) |
| `GEMINI_FALLBACK_MODELS` | — | modelos reserva se o principal falhar (vazio = desligado) |
| `GEMINI_FALLBACK_AFTER` | — | `2`. Tentativas no modelo principal antes de trocar para o reserva |
| `VITE_API_URL` | — | `http://localhost:8000` (backend local); omitir = modo demo |
| `VITE_LIVE_API_URL` | — | API do seu servidor, para a demo publicada; omitir = só respostas gravadas |
| `PUBLIC_MODE` | — | `false`; `true` liga os limites do modo público |
| `RATE_LIMIT_PER_IP` | — | `5` (máx. de perguntas por dia por IP) |
| `RATE_LIMIT_GLOBAL` | — | `100` (máx. de perguntas por dia no total) |
| `MAX_QUESTION_CHARS` | — | `300` (tamanho máximo da pergunta) |
| `MAX_OUTPUT_TOKENS` | — | `1024` (tamanho máximo da resposta) |
| `PUBLIC_CORS_ORIGINS` | — | sites permitidos, separados por vírgula (modo público) |

**Modelo reserva:** se o modelo principal falhar (sobrecarga ou timeout), o pedido é refeito no próximo modelo de `GEMINI_FALLBACK_MODELS`.

### Modo público (opcional)

Rodando localmente, não há limite de perguntas: o projeto usa a sua chave Gemini. Se for publicar a API na internet, ligue `PUBLIC_MODE=true` para ativar limites:

- limite diário por IP: máximo de perguntas por visitante, por dia (`RATE_LIMIT_PER_IP=5`)
- limite diário global: máximo de perguntas por dia somando todos os visitantes (`RATE_LIMIT_GLOBAL=100`)
- tamanho máximo da pergunta (`MAX_QUESTION_CHARS=300`)
- CORS restrito a `PUBLIC_CORS_ORIGINS`
- endpoint `/judge-chat` desativado (retorna 404)
- `GET /limits` informa quantas perguntas ainda restam ao IP

Para remover os limites, não defina `PUBLIC_MODE` ou deixe como `false`.

**Demo no Pages:** com `VITE_LIVE_API_URL` definido no build, a demo abre em modo ao vivo e volta para as respostas gravadas quando as perguntas do dia acabam ou a API não responde.

### 2. Backend e frontend

> Veja os comandos em [⚡ Início rápido](#-início-rápido).

**Backend:** `INFO: Uvicorn running on http://127.0.0.1:8000` — confirme com `curl http://localhost:8000/health` → `{"status":"ok"}`

**Frontend:** `Local: http://localhost:5173/` — se `VITE_API_URL` não estiver definido, o chat funciona em **modo demo** (respostas vêm do `demo-chat.json` gerado pelo `sync-data`).

**Testes:** `make test`

### 3. Evals

```bash
# da raiz: valida o dataset (--corpus padrão = kayky)
uv run --project backend python -m evals.validate_dataset --corpus kayky

# novo run (--limit N para subset, --top-k/--prompt-version para experimentos)
uv run --project backend python -m evals.run --name meu-run --corpus kayky

# retocar só os casos com erro (cota diária esgotada?)
uv run --project backend python -m evals.run --resume meu-run

# comparar dois runs do mesmo corpus
uv run --project backend python -m evals.compare run-007 run-008 --corpus kayky
```

**O que você deve ver:** uma tabela de resultados por critério e categoria no terminal.

---

**Troubleshooting rápido**

- **CORS bloqueando o chat:** certifique que `CORS_ORIGINS=http://localhost:5173` está no `.env` (exatamente a porta do Vite).
- **Erro de `.env` faltando:** `GEMINI_API_KEY`, `ANSWER_MODEL`, `JUDGE_MODEL` e `EMBED_MODEL` são obrigatórios; deixar qualquer um vazio falha no startup.
- **Cota diária esgotada durante eval:** o runner salva o run parcial e marca os casos restantes como erro. Use `--resume meu-run` no dia seguinte para completar.

---

## 🗂️ Estrutura do projeto

```
RagTrial/
├── backend/
│   ├── app/
│   │   ├── config.py         # settings via pydantic-settings; nomes de modelo só via env
│   │   ├── rag.py            # chunking, embedding, busca cosine, geração de resposta
│   │   ├── judge.py          # avalia answer vs expected com um segundo LLM
│   │   ├── llm.py            # cache em disco, retry/backoff, limitador de RPM
│   │   ├── main.py           # FastAPI: /chat, /judge-chat, /corpora, /health
│   │   ├── schemas.py        # pydantic: fonte de verdade para JSON schema e tipos TS
│   │   ├── prompts/          # answer_v1..v7, judge_v1, judge_chat_v1
│   │   └── export_schema.py  # gera evals/*.schema.json e frontend/src/types.ts
│   ├── data/
│   │   └── corpora/
│   │       ├── kayky/
│   │       │   ├── corpus.json   # metadados: nome, descrição, sugestões de perguntas
│   │       │   └── sources/      # curriculo.md, projetos.md
│   │       └── empresa/
│   │           ├── corpus.json   # metadados: Vitta Distribuidora (fictícia)
│   │           └── sources/      # 5 PDFs (contratos, receita, pedido, política, memorando)
│   └── tests/                # pytest
├── evals/
│   ├── datasets/
│   │   ├── kayky.jsonl       # 32 casos reais: pergunta, resposta esperada, critérios (incl. 6 EN)
│   │   └── empresa.jsonl     # 28 casos sintéticos (Vitta Distribuidora, incl. 6 EN)
│   ├── results/
│   │   ├── kayky/            # run-001..run-013.json + index.json (versionados no git)
│   │   └── empresa/          # run-001..run-005.json + index.json
│   ├── run.py                # runner CLI: --name, --resume, --rebuild-index, --corpus
│   ├── compare.py            # deltas de pass-rate + flips por caso
│   ├── dataset.py            # schema e validação do dataset
│   └── validate_dataset.py   # CLI de validação
├── frontend/
│   ├── src/
│   │   ├── App.tsx           # dashboard: Overview, Runs, Compare, Chat
│   │   ├── types.ts          # gerado por export_schema.py; não editar
│   │   └── lib/
│   │       └── metrics.ts    # summarize, deltas, flips (espelha schemas.py)
│   └── scripts/
│       └── sync-data.mjs     # copia results/<corpus>/ → public/data/<corpus>/
├── scripts/
│   ├── gen_readme_table.py   # injeta tabela de resultados no README (--corpus <id>)
│   └── show_chunks.py        # inspeciona chunks gerados para um corpus
├── Makefile                  # make help · install · backend · frontend · demo · test · eval
├── docs/
│   └── decisions.md          # registro de decisões técnicas
├── .env.example              # template de variáveis
└── ruff.toml                 # config de lint/format
```

---

## ➕ Adicionando um novo corpus

Siga os passos abaixo para adicionar um corpus diferente do `kayky` (ex.: uma empresa, produto ou
projeto).

### 1. Crie a estrutura de diretórios

```
backend/data/<corpus_id>/
  corpus.json          # metadados do corpus (obrigatório)
  sources/             # arquivos-fonte para indexação
    documento.md       # arquivos Markdown são suportados nativamente
    catalogo.pdf       # arquivos PDF são indexados página a página
```

### 2. Preencha o `corpus.json`

Todos os campos abaixo são obrigatórios:

```json
{
  "id": "<corpus_id>",
  "name": "Nome legível do corpus",
  "description": "Descrição curta para exibição no seletor de corpora.",
  "subject": "o assunto principal (ex.: 'a Vitta Distribuidora' ou 'João Silva')",
  "suggested_questions": [
    "Pergunta sugerida 1?",
    "Pergunta sugerida 2?"
  ]
}
```

O campo `no_answer` é opcional; se omitido, é gerado automaticamente como
`"Não sei: essa informação não está nos documentos sobre <subject>."`.

### 3. Adicione os fontes

Coloque os arquivos `.md` ou `.pdf` em `backend/data/<corpus_id>/sources/`.
Cada arquivo PDF é indexado **por página** — uma página vira um ou mais chunks
prefixados com `[arquivo.pdf p.<N>]`.

Para inspecionar os chunks gerados:

```bash
uv run --project backend python scripts/show_chunks.py --corpus <corpus_id>
```

### 4. Crie o dataset de avaliação (opcional)

```bash
# cada linha é um caso JSON; veja evals/datasets/kayky.jsonl como referência
evals/datasets/<corpus_id>.jsonl
```

Valide o dataset:

```bash
uv run --project backend python -m evals.validate_dataset --corpus <corpus_id>
```

### 5. Teste o corpus

```bash
# rodar o backend e testar via /chat com corpus_id=<corpus_id>
uv run uvicorn app.main:app --reload   # em backend/
```

### 6. Execute as evals (opcional)

```bash
uv run --project backend python -m evals.run --name run-001 --corpus <corpus_id>
```

---

## ⚙️ Como funciona

```mermaid
flowchart LR
    P[Pergunta] --> E[Embedding]
    E --> B[Busca top_k trechos]
    C[(Chunks com vetores)] --> B
    B --> M[Modelo de resposta]
    M --> R[Resposta + fontes]

    D[(Dataset com gabarito)] --> RUN[Runner de evals]
    RUN --> M
    M --> J[Juiz LLM]
    J --> V[Veredito por critério]
    V --> PA[Painel]
```

**💡 Por que vetorizar?** Palavras diferentes podem significar a mesma coisa: "bancos de dados" e "MySQL e Redis" são equivalentes semanticamente. O embedding converte o texto em coordenadas numéricas onde textos parecidos ficam próximos; a similaridade cosine mede essa proximidade. Resultado: a busca encontra o trecho certo mesmo quando o usuário usa termos diferentes dos documentos.

**Chunker:** roda uma vez ao construir o índice, não a cada pergunta. Markdown: `curriculo.md` usa cabeçalhos em MAIÚSCULAS → cada seção vira um chunk; `projetos.md` usa `## Empresa` → cada seção `##` vira um chunk. PDF: cada página vira um ou mais chunks com prefixo `[arquivo.pdf p.N]`, extraídos em modo layout (pypdf) para preservar colunas e tabelas — com fallback para extração plain se o layout retornar vazio. Chunks menores = match mais preciso.

---

## 🧩 Componentes

### `app/rag.py` — busca e resposta

**O que faz:** carrega as fontes, divide em chunks, gera embeddings, e para cada pergunta encontra os `top_k` trechos mais próximos e pede ao modelo que responda só por eles.

```python
def cosine(a: list[float], b: list[float]) -> float:
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(x * x for x in b))
    if na == 0 or nb == 0:
        return 0.0
    return sum(x * y for x, y in zip(a, b, strict=True)) / (na * nb)


def retrieve(question, index, top_k=TOP_K, embed=None):
    embed = embed or llm.embed
    [q] = embed([question])
    scored = [(c, cosine(q, v)) for c, v in zip(index.chunks, index.vectors)]
    scored.sort(key=lambda cs: cs[1], reverse=True)
    return scored[:top_k]
```

**Em palavras:** cada chunk e cada pergunta viram listas de números. `cosine` mede o ângulo entre eles: 1.0 = mesma direção (muito parecidos), 0.0 = perpendiculares (nada em comum). `retrieve` ordena os chunks por esse score e devolve os `top_k` melhores.

**Depende de:** `app/llm.py` (embed, generate), `app/schemas.py` (ChunkStrategy).

---

### `evals/dataset.py` — validação do dataset

**O que faz:** valida cada linha do `.jsonl`, garante que `source` existe, e checa que `must_include` aparece na resposta esperada. Um caso inválido impede o run de começar.

```python
def missing_terms(text: str, terms: list[MustIncludeItem]) -> list[MustIncludeItem]:
    haystack = normalize(text)
    for item in terms:
        if isinstance(item, list):  # any-of: basta uma alternativa
            if not any(normalize(alt) in haystack for alt in item):
                missing.append(item)
        else:
            if normalize(item) not in haystack:
                missing.append(item)
    return missing
```

**Em palavras:** antes de chamar o juiz, verifica deterministicamente se fatos obrigatórios aparecem na resposta. Um item pode ser uma lista de alternativas (`["março de 2025", "03/2025"]`) para aceitar formatos diferentes.

**Depende de:** `app/schemas.py` (Category).

---

### `app/judge.py` — avaliação LLM-as-judge

**O que faz:** monta um prompt com pergunta, resposta esperada, resposta gerada e trechos recuperados, chama o modelo juiz e valida a resposta JSON com pydantic.

```python
class Judge(Strict):
    correctness: bool
    faithfulness: bool | None
    relevance: bool | None
    refusal_ok: bool | None  # só para casos no_answer
    reason: str
```

**Em palavras:** o juiz devolve um objeto estruturado — binário por critério, sem scores de 1 a 5. Binário é mais consistente entre runs e agrega diretamente em taxa de aprovação. `faithfulness` e `relevance` são `null` para casos `no_answer` (não aplicável).

**Depende de:** `app/llm.py`, `app/prompts/judge_v1.md`.

---

### `app/llm.py` — cliente LLM com cache

**O que faz:** envolve o SDK do Gemini com cache em disco (evita repetir chamadas idênticas), retry com backoff e um limitador de RPM por thread.

**Depende de:** SDK `google-genai`, `app/config.py` (Settings).

---

## Como ler o painel

Os arquivos de run são a única fonte do painel. Nada é recalculado ao abrir a página. Uma **run** é uma execução completa do dataset; as runs são numeradas e guardam a configuração usada (`top_k`, versões do prompt e do juiz).

**Visão geral.** Mostra a última run: casos julgados, erros de API, aprovação por critério e os casos que falharam. O gráfico traz a correção ao longo das runs, com linhas pontilhadas nas mudanças de configuração.

<img src="frontend/public/images/explicacao/dashboard1.png" alt="Visão geral" width="900">

**Comparar.** Escolha duas runs (Base A e Base B) e veja a configuração que mudou, as contagens e o delta de aprovação por critério em pontos percentuais (B − A). **Inverter** troca A e B.

<img src="frontend/public/images/explicacao/dashboard2.png" alt="Comparar duas runs" width="900">

**Casos.** Lista os casos do dataset para a run escolhida, com o veredito de cada critério. Linhas com falha ficam destacadas, e dá para filtrar por categoria ou só por falhas e erros. Trocar a run mostra o mesmo caso em outra versão do sistema.

<img src="frontend/public/images/explicacao/dashboard3.png" alt="Casos de uma run" width="900">

**Detalhe do caso.** Abre a pergunta, o **gabarito** (a resposta correta, escrita à mão no dataset antes da run), a resposta do modelo, a avaliação com a justificativa do juiz e os trechos recuperados. O juiz compara a resposta com o gabarito e com esses trechos.

<img src="frontend/public/images/explicacao/dashboard4.png" alt="Detalhe de um caso" width="900">

### Perguntas desta sessão (só no modo ao vivo)

Com o backend rodando, a aba Casos também lista o que você perguntou no chat desde que abriu a página. Elas ficam só em memória (somem ao recarregar) e não viram runs.

<img src="frontend/public/images/explicacao/dashboard5.png" alt="Perguntas desta sessão" width="900">

O botão **Avaliar** chama o juiz sem gabarito, então ele mede só **fidelidade** (a resposta se apoia nos trechos recuperados?) e **relevância** (ela responde à pergunta?). Correção não é avaliada, porque ninguém definiu a resposta certa.

<img src="frontend/public/images/explicacao/dashboard6.png" alt="Detalhe de uma pergunta da sessão" width="900">

---

## 🧱 Decisões de arquitetura

**Índice em memória, sem banco vetorial.** Resultados são arquivos JSON; o índice de chunks é em memória. Com dezenas de chunks, O(n) cosine é instantâneo (<1 ms) e os embeddings ficam em disco (`.cache/llm`). Quando eu trocaria: milhares de chunks ou multi-usuário simultâneo — aí pgvector, Chroma ou FAISS fariam sentido.

**Corpus como pasta + corpus.json.** Cada corpus vive em `backend/data/corpora/<id>/`. O campo `subject` alimenta os prompts via `{{subject}}`; o campo `no_answer` define a frase de recusa padrão (gerado automaticamente se omitido). A API descobre os corpora disponíveis listando o diretório — adicionar um corpus não exige alteração de código.

**PDF indexado por página.** Cada página vira um ou mais chunks, não o documento inteiro. Isso limita o ruído por recuperação e preserva a localização (`p.N`) exibida na UI como "Documentos consultados".

**Versão do prompt é imutável.** `answer_v1.md` … `answer_v8.md`, `judge_v1.md` nunca são editados. Uma mudança no prompt cria um arquivo novo e incrementa a constante. Isso garante que comparar `run-005` com `run-011` sempre faz sentido.

**TS types gerados, não escritos.** `frontend/src/types.ts` é gerado por `app/export_schema.py` a partir do pydantic. Uma mudança em `schemas.py` sem regenerar os tipos quebra o build — intencional.

**Erros de eval não são falhas.** Um caso com erro (cota esgotada, bug) não conta no denominador da taxa de aprovação. Aparece em `n_errors` e pode ser re-rodado com `--resume`. Misturar erro de infraestrutura com erro de qualidade mascararia regressões.

Veja o registro completo em [`docs/decisions.md`](docs/decisions.md).

---

## 📊 Resultados

Para regenerar uma tabela: `python scripts/gen_readme_table.py --corpus <id>`

### Corpus kayky (currículo real)

<!-- RESULTS:kayky:START -->

| Run | Mudança vs anterior | Correção k/n | Fidelidade | Relevância | Recusa |
| :--- | :--- | :---: | :---: | :---: | :---: |
| `run-001` | baseline | 23/26 | 100% | 100% | 100% |
| `run-002` | top\_k 4→6 | 25/26 | 100% | 100% | 100% |
| `run-003` | – | 25/26 | 100% | 100% | 100% |
| `run-004` | top\_k 6→8 | 25/26 | 100% | 100% | 100% |
| `run-005` | prompt→answer_v2 | 26/26 | 100% | 100% | 100% |
| `run-006` | corpus↑ | 24/26 | 100% | 100% | 100% |
| `run-007` | dataset→v3 | 25/26 | 100% | 100% | 100% |
| `run-008` | top\_k 8→12 | 26/26 | 100% | 100% | 100% |
| `run-009` | – | 26/26 | 100% | 100% | 100% |
| `run-010` | prompt→answer_v4, dataset→v4 | 29/32 | 100% | 100% | 100% |
| `run-011` | prompt→answer_v5 | 32/32 | 100% | 100% | 100% |
| `run-012` | prompt→answer_v6, dataset→v5 | 30/32 | 100% | 100% | 100% |
| `run-013` | prompt→answer_v7 | 32/32 | 100% | 100% | 100% |

<!-- RESULTS:kayky:END -->

**Takeaway:** o ganho de 88% → 100% em correção veio de três mudanças independentes — `top_k` maior (mais contexto), `answer_v2` (regra de listagem), e `must_include` any-of (remove falso negativo em f06). Fidelidade e relevância se mantiveram em 100% durante todo o processo. `run-010/011` expandiram o dataset para 32 casos (+ 6 EN) e validaram o suporte a inglês: `answer_v5` atingiu 32/32 (100%). `run-012` (`answer_v6` + dataset v5) regrediu para 30/32 — s04 e s05 falharam. `run-013` (`answer_v7`) recuperou 32/32 ✓.

### Corpus empresa (Vitta Distribuidora — fictícia)

<!-- RESULTS:empresa:START -->

| Run | Mudança vs anterior | Correção k/n | Fidelidade | Relevância | Recusa |
| :--- | :--- | :---: | :---: | :---: | :---: |
| `run-001` | baseline | 21/22 | 100% | 100% | 100% |
| `run-002` | prompt→answer_v5, dataset→v4 | 24/28 | 100% | 100% | 100% |
| `run-003` | prompt→answer_v6, dataset→v5 | 25/28 | 100% | 100% | 100% |
| `run-004` | – | 25/28 | 100% | 100% | 100% |
| `run-005` | prompt→answer_v7 | 25/28 | 100% | 100% | 100% |

<!-- RESULTS:empresa:END -->

**Takeaway:** 21/22 no baseline; dataset expandido para 28 casos (incluindo 6 EN) em run-002/003. `answer_v6` atingiu 25/28 (89%); `answer_v7` (run-005) manteve 25/28. Falhas conhecidas: s01 (janela de 90 dias — omite LogTrans), s05 (aritmética de receita — resultado errado por R$ 20), n04 (data de corte incorreta na justificativa da recusa) — ver Limitações.

<details>
<summary>Jornada dos runs</summary>

**run-001 — baseline** `top_k=4, answer_v1`: 23/26 (88%). Três casos de síntese falhando por contexto insuficiente — 4 chunks não cobrem todo o currículo para perguntas de resumo amplo.

**run-002/003 — top_k 4→6**: 25/26 (96%). Dois casos de síntese resolvidos; s10 ("faça um resumo profissional") ainda precisava de mais contexto.

**run-004 — top_k 6→8**: 25/26. s10 ainda falhando.

**run-005 — answer_v2**: 26/26 ✓. Regra explícita "cite todos os empregadores presentes no contexto" resolveu o caso de síntese restante.

**run-006 — corpus↑** (adição de `projetos.md`): 24/26 (92%). Regressão: dois casos de síntese passaram a falhar com o corpus ampliado — mais documentos, mais ruído sem `top_k` suficiente.

**run-007 — dataset v3** (`must_include` any-of): 25/26 (96%). f06 voltou a passar (aceita "março de 2025" ou "03/2025"); s10 ainda falha.

**run-008 — top_k 8→12**: 26/26 ✓. s10 resolvido — 12 chunks cobrem o currículo completo para perguntas de resumo. Latência média: ~6,7 s (síntese: ~9,5 s).

**run-009 — rerun com dataset v3**: 26/26 ✓. Mesma config de run-008; confirma a estabilidade do resultado. Latências não registradas (respostas servidas do cache de disco).

**run-010 — answer_v4 + dataset v4**: 29/32 (91%). Dataset expandido com 6 casos EN por corpus. `answer_v4` adicionou regra de idioma; três falhas EN: recusa ficou em PT (v4 usava placeholder PT único) e heurística de idioma errava em s06_en por "OS" colidindo com stopword PT.

**run-011 — answer_v5**: 32/32 ✓. `answer_v5` incluiu as duas frases literais de recusa (EN e PT); heurística de stopwords corrigida. 100% incluindo todos os 6 casos EN.

**run-012 — answer_v6 + dataset v5**: 30/32 (94%). s04 falhando por stack de back-end incompleta (omitiu Laravel); s05 falhando por soma incorreta (resultado errado por R$ 20).

**run-013 — answer_v7**: 32/32 ✓. s04 e s05 resolvidos.

**answer_v8** (disponível, padrão ainda `answer_v7` até evals confirmar): endurece a defesa contra prompt injection — chunks são marcados explicitamente como dados não confiáveis; instruções detectadas no contexto ou na pergunta são ignoradas. Aguardando run de validação.

</details>

---

## 🌐 Respostas em inglês

O `answer_v7` manda responder no idioma da pergunta: inteiramente em inglês → inglês; qualquer outro caso → português (pt-BR). Não há biblioteca de detecção de idioma nem roteamento no backend; a decisão é do modelo.

- Perguntas mistas ("What é a stack dele?") ou muito curtas ("MySQL?") saem em português.
- A recusa também segue o idioma: em inglês, "I don't know: that information is not in the documents about Kayky Souza."
- A demo e as perguntas sugeridas estão em português; o chat ao vivo responde em inglês se a pergunta for em inglês.
- Validação: 6 casos em inglês por corpus (2 fact, 2 synthesis, 2 no\_answer) no dataset v5.

---

### ⚠️ Limitações

- **Conjunto pequeno e ajustado sobre ele.** Os ajustes de configuração usaram os mesmos 32 casos de `kayky` e 28 de `empresa`. O "100%" pode não se manter em perguntas inéditas; o limite inferior de um intervalo de confiança de 95% para 32/32 é cerca de 89%.
- **Uma execução por configuração.** Não medi a variação entre execuções iguais, então diferenças pequenas podem ser ruído do modelo.
- **Juiz não calibrado.** Os casos de síntese foram revisados à mão durante o desenvolvimento, mas não há taxa de concordância sistemática entre o juiz e um avaliador humano. O veredito é um indicativo.
- **Dataset da Vitta sintético.** Os 28 casos foram criados a partir dos próprios documentos fictícios, sem validação externa.
- **`top_k=12`** foi escolhido nos 32 casos de Markdown de `kayky` e reaproveitado em `empresa` (PDF) sem busca independente.
- **RAG sem necessidade de escala.** O corpus inteiro caberia no contexto do modelo; o RAG aqui serve para demonstrar a técnica e medir a recuperação.
- **Falhas conhecidas em `empresa`:** `s01`, `s05` e `n04` (detalhes em Resultados), mantidas como metas de melhoria.

---

## 🗺️ Roadmap

- Métricas de recuperação (hit@k): medir se o trecho-resposta aparece entre os `top_k`, e não só a qualidade da resposta final.
- Prompt de datas em `empresa`: exemplos de raciocínio temporal, para ver se `s01` e `s05` passam sem regredir outros casos.
- Casos mais difíceis em `empresa`, que cruzem mais de um documento (por exemplo, fornecedores sem contrato vigente).
- Conjunto de teste separado, com casos que nunca influenciaram uma decisão de configuração.
- Várias execuções por configuração, para separar ganho real de variação aleatória.
- Concordância juiz × humano em uma amostra anotada à mão.
- Peso por categoria: `refusal_ok` deveria pesar mais nos casos `no_answer`.
