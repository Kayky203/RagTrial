<p align="center">
  <img src="frontend/public/images/logo/bot-rounded.png" width="64" alt="RagTrial">
</p>

<h1 align="center">project-evals</h1>
<p align="center">RAG sobre um currículo real, com painel de evals LLM-as-judge para medir e evoluir a qualidade das respostas.</p>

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

---

## 🎯 Sobre o projeto

Um assistente de chat que responde perguntas sobre documentos, com suporte a múltiplos corpora: o corpus `kayky` usa dois arquivos Markdown (`curriculo.md` e `projetos.md` — experiência profissional real); o corpus `empresa` usa cinco PDFs de documentos internos de uma empresa fictícia (Vitta Distribuidora), indexados por página com extração layout. Um seletor no dashboard alterna entre os dois corpora sem recarregar a página. A pergunta do usuário vira um vetor de números, o sistema encontra os trechos mais próximos e o modelo de linguagem gera uma resposta fundamentada só nesses trechos.

A parte mais importante não é o chat: é o painel de evals. Para cada configuração do pipeline, um runner roda um dataset de casos com resposta esperada (32 para `kayky`, 28 para `empresa`), chama um segundo modelo como juiz e devolve um veredicto por critério. Isso transforma "acho que ficou melhor" em "23/26 → 26/26, sem regressão em fidelidade" — o ciclo fechado que permite evoluir o pipeline com confiança.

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
| `GEMINI_FALLBACK_MODELS` | — | vazio (sem fallback); lista separada por vírgula de modelos alternativos |
| `VITE_API_URL` | — | URL da API; omitir = modo demo |

### 2. Backend e frontend

> Veja os comandos em [⚡ Início rápido](#-início-rápido).

**Backend:** `INFO: Uvicorn running on http://127.0.0.1:8000` — confirme com `curl http://localhost:8000/health` → `{"status":"ok"}`

**Frontend:** `Local: http://localhost:5173/` — se `VITE_API_URL` não estiver definido, o chat funciona em **modo demo** (respostas vêm do `demo-chat.json` gerado pelo `sync-data`).

**Testes** (`make test`): `224 passed, 3 skipped`

### 5. Evals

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
project_evals/
├── backend/
│   ├── app/
│   │   ├── config.py         # settings via pydantic-settings; nomes de modelo só via env
│   │   ├── rag.py            # chunking, embedding, busca cosine, geração de resposta
│   │   ├── judge.py          # avalia answer vs expected com um segundo LLM
│   │   ├── llm.py            # cache em disco, retry/backoff, limitador de RPM
│   │   ├── main.py           # FastAPI: POST /chat, GET /corpora, GET /health
│   │   ├── schemas.py        # pydantic: fonte de verdade para JSON schema e tipos TS
│   │   ├── prompts/          # answer_v1..v7.md, judge_v1.md
│   │   └── export_schema.py  # gera evals/*.schema.json e frontend/src/types.ts
│   ├── data/
│   │   └── corpora/
│   │       ├── kayky/
│   │       │   ├── corpus.json   # metadados: nome, descrição, sugestões de perguntas
│   │       │   └── sources/      # curriculo.md, projetos.md
│   │       └── empresa/
│   │           ├── corpus.json   # metadados: Vitta Distribuidora (fictícia)
│   │           └── sources/      # 5 PDFs (contratos, receita, pedido, política, memorando)
│   └── tests/                # pytest: 195 testes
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
│   ├── gen_readme_table.py   # injeta tabela de resultados no README.v2.md (--corpus <id>)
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
flowchart TD
    P[Pergunta do usuário]
    E[Vira vetor\nembedding]
    C[(curriculo.md\nprojetos.md\npré-divididos em chunks\ncom vetores)]
    B[Busca top_k trechos\nmais parecidos]
    M[Modelo de resposta\nsó com os trechos]
    R[Resposta]
    D[(Dataset\npergunta + esperado)]
    J[Juiz LLM\ncompara com esperado]
    V[Veredito por critério\ncorreção · fidelidade\nrelevância · recusa]
    PA[Painel de evals]

    P --> E
    E --> B
    C --> B
    B --> M
    M --> R
    R --> J
    D --> J
    J --> V
    V --> PA
```

**💡 Por que vetorizar?** Palavras diferentes podem significar a mesma coisa: "bancos de dados" e "MySQL e Redis" são equivalentes semanticamente. O embedding converte o texto em coordenadas numéricas onde textos parecidos ficam próximos; a similaridade cosine mede essa proximidade. Resultado: a busca encontra o trecho certo mesmo quando o usuário usa termos diferentes dos documentos.

Nota honesta: o corpus inteiro caberia no contexto do modelo. O RAG aqui demonstra a técnica e habilita medir a qualidade da recuperação — se um trecho errado entra no contexto, a resposta piora e o juiz captura.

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

> **O painel mostra principalmente testes já executados.** As abas de "Evolução do RAG" (Visão geral, Comparar, Casos) leem runs salvas em `evals/results/`, medidas durante o desenvolvimento. Nada é recalculado ao abrir o painel. Para gerar uma run nova, rode `python -m evals.run` com a sua chave do Gemini. As perguntas feitas no chat não viram runs.

### Evolução do RAG: testes já executados

#### 1. Visão geral
<img src="frontend/public/images/explicacao/dashboard1.png" alt="Visão geral dos testes já executados" width="900">

Uma **run** é uma execução completa da suíte de avaliação: todas as perguntas do dataset passam pelo RAG e o juiz (LLM-as-judge) avalia cada resposta. As runs são numeradas (run-001, run-002...) e guardam a configuração usada (`top_k`, versão do prompt e do juiz). Esta aba mostra a última run: casos julgados, erros de API, a taxa de aprovação por critério e os casos que falharam. O gráfico mostra a correção ao longo das runs, e as linhas pontilhadas marcam mudanças de configuração.

#### 2. Comparar
<img src="frontend/public/images/explicacao/dashboard2.png" alt="Comparação entre duas runs" width="900">

Escolha duas runs salvas, **Base A** e **Base B**, e veja o que mudou: a configuração que diferiu, as contagens e o delta de aprovação por critério em pontos percentuais (B − A). O botão **Inverter** troca A e B. É assim que se vê se uma mudança de prompt ou de parâmetro melhorou, piorou ou não alterou nada.

#### 3. Casos
<img src="frontend/public/images/explicacao/dashboard3.png" alt="Casos de teste de uma run" width="900">

Lista os casos do dataset de testes para a run escolhida, com o veredito do juiz em cada critério. Linhas com falha ficam destacadas, e dá para filtrar por categoria ou só por falhas e erros. Trocando a run no seletor, o mesmo caso aparece em versões diferentes do sistema.

#### 4. Detalhe do caso
<img src="frontend/public/images/explicacao/dashboard4.png" alt="Detalhe de um caso" width="900">

Ao clicar num caso, abre o painel com a pergunta, o **gabarito** (a resposta correta, escrita no dataset antes da run), a **resposta do modelo**, a avaliação por critério com a justificativa do juiz e os trechos recuperados dos documentos. O juiz não tem expectativa própria: ele compara a resposta com o gabarito e com os trechos.

### Perguntas da sessão (só no modo local)

Com o backend rodando, a aba Casos ganha a seção **Perguntas desta sessão**. Ela lista o que você perguntou no chat desde que abriu a página. Essas perguntas não ficam salvas (somem ao recarregar), não viram runs e não têm gabarito.

#### 5. Lista da sessão
<img src="frontend/public/images/explicacao/dashboard5.png" alt="Perguntas desta sessão" width="900">

Cada linha mostra a hora, a pergunta e, se já foi avaliada, os selos de Fidelidade e Relevância.

#### 6. Detalhe da pergunta
<img src="frontend/public/images/explicacao/dashboard6.png" alt="Detalhe de uma pergunta da sessão" width="900">

Ao clicar, você vê a pergunta, a resposta, os **contextos recuperados** (por exemplo, o trecho do aditivo contratual que traz a nova data de vencimento) e o botão **Avaliar**. A avaliação é feita **sem gabarito**, então mede só duas coisas: **Fidelidade** (a resposta está apoiada nos trechos recuperados?) e **Relevância** (ela responde à pergunta feita?). A correção não é avaliada, porque ninguém definiu a resposta certa. O juiz não foi calibrado contra avaliação humana, então o veredito é um indicativo, não uma garantia.

---

## 🧱 Decisões de arquitetura

**Índice em memória, sem banco vetorial.** Resultados são arquivos JSON; o índice de chunks é em memória. Com dezenas de chunks, O(n) cosine é instantâneo (<1 ms) e os embeddings ficam em disco (`.cache/llm`). Quando eu trocaria: milhares de chunks ou multi-usuário simultâneo — aí pgvector, Chroma ou FAISS fariam sentido.

**Corpus como pasta + corpus.json.** Cada corpus vive em `backend/data/corpora/<id>/`. O campo `subject` alimenta os prompts via `{{subject}}`; o campo `no_answer` define a frase de recusa padrão (gerado automaticamente se omitido). A API descobre os corpora disponíveis listando o diretório — adicionar um corpus não exige alteração de código.

**PDF indexado por página.** Cada página vira um ou mais chunks, não o documento inteiro. Isso limita o ruído por recuperação e preserva a localização (`p.N`) exibida na UI como "Documentos consultados".

**Versão do prompt é imutável.** `answer_v1.md` … `answer_v7.md`, `judge_v1.md` nunca são editados. Uma mudança no prompt cria um arquivo novo e incrementa a constante. Isso garante que comparar `run-005` com `run-011` sempre faz sentido.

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

</details>

---

## 🌐 Respostas em inglês

O sistema responde em inglês quando a pergunta for inteiramente em inglês — sem biblioteca de detecção de idioma, sem roteamento no backend.

**Como funciona:** `answer_v7` (prompt padrão) instrui o modelo: "responda no idioma da pergunta — inteiramente inglês → inglês; caso contrário → português (pt-BR)". A inferência do idioma fica a cargo do modelo, que é robusto o suficiente para isso.

**Limites conhecidos:**
- Perguntas mistas (ex.: "What é a stack dele?") ou muito curtas ("MySQL?") → resposta em português. O modelo interpreta ambiguidade como português.
- O modo demo e as perguntas sugeridas no seletor de corpus estão em português; o chat ao vivo responde em inglês normalmente se a pergunta for em inglês.
- A recusa ("não sei") também segue o idioma: perguntas em inglês recebem "I don't know: that information is not in the documents about Kayky Souza."

**Validação:** 6 casos EN por corpus (2 fact, 2 synthesis, 2 no\_answer) no dataset v5; `run-011/013` (kayky) e `run-003/005` (empresa) passaram 100% nos casos EN.

---

### ⚠️ Limitações

- **Conjunto de desenvolvimento** (n=32 kayky / n=28 empresa): todos os ajustes de configuração foram feitos sobre os mesmos casos usados na avaliação. O "100%" pode não se manter em perguntas inéditas — com intervalos de confiança, o limite inferior realista gira em torno de 89%.
- **Variância não medida**: cada configuração foi rodada uma vez. Um segundo run com os mesmos parâmetros pode dar resultado diferente por não-determinismo do modelo.
- **Avaliação humana pendente**: os casos de síntese foram revisados manualmente durante o desenvolvimento, mas não há taxa de concordância sistemática entre o juiz LLM e um avaliador humano.
- **Falhas conhecidas (empresa):** s01 (janela de 90 dias — omite LogTrans, que vence em 14/01/2027), s05 (aritmética de receita — resultado errado por R$ 20), n04 (data de corte incorreta na justificativa da recusa: modelo disse "até 07/12", relatório mostra posição em 05/12) — mantidas como metas de melhoria futura.
- **Dataset Vitta sintético:** os 28 casos do corpus `empresa` foram criados a partir dos próprios documentos da empresa fictícia; não há casos avaliados por um validador externo independente.
- **Configuração ajustada no kayky:** `top_k=12` foi escolhido sobre os 32 casos de Markdown e reaproveitado em `empresa` (PDFs) sem busca independente.

---

## 🗺️ Roadmap

- **Métricas de recuperação (hit@k):** medir se o trecho-resposta aparece entre os top-k recuperados, não só a qualidade da resposta final.
- **Prompt de datas (empresa):** adicionar exemplos de raciocínio temporal ao prompt e verificar se s01/s05 passam sem regredir outros casos.
- **Dataset mais difícil (empresa):** adicionar casos que cruzam mais de um documento, como checar fornecedores sem contrato vigente.
- **Concordância juiz × humano:** anotar uma amostra de casos manualmente e medir quantas vezes o juiz LLM concorda.
- **Conjunto de teste separado:** criar casos que nunca influenciaram as escolhas de configuração, para medir desempenho real em dados novos.
- **Múltiplas execuções por configuração:** rodar cada configuração mais de uma vez para separar ganho real de variação aleatória do modelo.
- **Peso por categoria:** dar mais importância a `refusal_ok` nos casos `no_answer`, onde ele é o critério principal.
