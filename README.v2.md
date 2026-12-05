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

Um assistente de chat que responde perguntas sobre a experiência profissional de um desenvolvedor, com dois documentos reais como base: `curriculo.md` (histórico de empregos) e `projetos.md` (narrativa de projetos). A pergunta do usuário vira um vetor de números, o sistema encontra os trechos mais próximos e o modelo de linguagem gera uma resposta fundamentada só nesses trechos.

A parte mais importante não é o chat: é o painel de evals. Para cada configuração do pipeline, um runner roda um dataset de 26 casos com resposta esperada, chama um segundo modelo como juiz e devolve um veredicto por critério. Isso transforma "acho que ficou melhor" em "23/26 → 26/26, sem regressão em fidelidade" — o ciclo fechado que permite evoluir o pipeline com confiança.

---

## 🚀 Começando

### Pré-requisitos

- Python 3.12+ com [uv](https://docs.astral.sh/uv/)
- Node 20+ com npm
- Chave de API do Google Gemini (plano gratuito funciona)

### 1. Clone o repositório

```bash
git clone <url-do-repo>
cd project_evals
```

### 2. Configure as variáveis de ambiente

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
| `RAG_PROMPT_VERSION` | — | `answer_v2` |
| `LLM_RPM` | — | `10` (requisições/minuto) |
| `LLM_CACHE_DIR` | — | `.cache/llm` |
| `CORS_ORIGINS` | — | `http://localhost:5173` (dev) |
| `VITE_API_URL` | — | URL da API; omitir = modo demo |

### 3. Backend

```bash
cd backend/
uv sync              # instala dependências (backend/pyproject.toml + uv.lock)
uv run uvicorn app.main:app --reload
```

**O que você deve ver:** `INFO: Uvicorn running on http://127.0.0.1:8000`

Confirme que está funcionando:

```bash
curl http://localhost:8000/health
# {"status":"ok"}
```

Para rodar os testes (189 testes):

```bash
uv run pytest
```

### 4. Frontend (dashboard)

```bash
cd frontend/
npm install          # instala dependências (package.json)

# de volta à raiz: copia evals/results/kayky/*.json para frontend/public/data/kayky/
npm run sync-data --prefix frontend

npm run dev -- --port 5173 --strictPort
```

**O que você deve ver:** `Local: http://localhost:5173/`

Abra `http://localhost:5173` no browser. O dashboard carrega os resultados dos runs. Se `VITE_API_URL` não estiver definido, o chat funciona em **modo demo** (banner "modo demo" aparece; respostas vêm do `demo-chat.json` gerado pelo `sync-data`, sem chamadas à API).

### 5. Evals

```bash
# da raiz: valida o dataset
uv run --project backend python -m evals.validate_dataset

# novo run (--limit N para subset, --top-k/--prompt-version para experimentos)
uv run --project backend python -m evals.run --name meu-run

# retocar só os casos com erro (cota diária esgotada?)
uv run --project backend python -m evals.run --resume meu-run

# comparar dois runs
uv run --project backend python -m evals.compare run-007 run-008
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
│   │   ├── prompts/          # answer_v1.md, answer_v2.md, answer_v3.md, judge_v1.md
│   │   └── export_schema.py  # gera evals/*.schema.json e frontend/src/types.ts
│   ├── data/
│   │   └── corpora/
│   │       └── kayky/
│   │           ├── corpus.json   # metadados: nome, descrição, sugestões de perguntas
│   │           └── sources/      # curriculo.md, projetos.md
│   └── tests/                # pytest: 189 testes
├── evals/
│   ├── datasets/
│   │   └── kayky.jsonl       # 26 casos reais: pergunta, resposta esperada, critérios
│   ├── results/
│   │   └── kayky/            # run-001..run-008.json + index.json (versionados no git)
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

**Chunker:** roda uma vez ao construir o índice, não a cada pergunta. `curriculo.md` usa cabeçalhos em MAIÚSCULAS → cada seção vira um chunk. `projetos.md` usa `## Empresa` → cada seção `##` vira um chunk prefixado com "Projeto: Nome". Chunks pequenos = match mais preciso.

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

## 🧱 Decisões de arquitetura

**Sem banco de dados.** Resultados são arquivos JSON; o índice de chunks é em memória. O corpus inteiro tem dezenas de chunks — um scan linear é instantâneo, sem dependência de infraestrutura.

**Corpus como diretório.** Cada corpus fica em `backend/data/corpora/<id>/sources/`. Um novo corpus é uma pasta nova — sem código a mudar, sem migração. A API descobre os corpora disponíveis listando o diretório.

**Versão do prompt é imutável.** `answer_v1.md`, `answer_v2.md`, `judge_v1.md` nunca são editados. Uma mudança no prompt cria um arquivo novo e incrementa a constante. Isso garante que comparar `run-005` com `run-007` sempre faz sentido.

**TS types gerados, não escritos.** `frontend/src/types.ts` é gerado por `app/export_schema.py` a partir do pydantic. Uma mudança em `schemas.py` sem regenerar os tipos quebra o build — intencional.

**Erros de eval não são falhas.** Um caso com erro (cota esgotada, bug) não conta no denominador da taxa de aprovação. Aparece em `n_errors` e pode ser re-rodado com `--resume`. Misturar erro de infraestrutura com erro de qualidade mascararia regressões.

Veja o registro completo em [`docs/decisions.md`](docs/decisions.md).

---

## 📊 Resultados

<!-- RESULTS:START -->

| Run | Dataset | Mudança vs anterior | Correção k/n | Fidelidade | Relevância | Recusa |
| :--- | :---: | :--- | :---: | :---: | :---: | :---: |
| `run-001` | – | baseline | 23/26 | 100% | 100% | 100% |
| `run-002` | – | top\_k 4→6 | 25/26 | 100% | 100% | 100% |
| `run-003` | – | – | 25/26 | 100% | 100% | 100% |
| `run-004` | – | top\_k 6→8 | 25/26 | 100% | 100% | 100% |
| `run-005` | – | prompt→answer\_v2 | 26/26 | 100% | 100% | 100% |
| `run-006` | – | corpus↑ (projetos.md) | 24/26 | 100% | 100% | 100% |
| `run-007` | v3 | dataset→v3 | 25/26 | 100% | 100% | 100% |
| `run-008` | v3 | top\_k 8→12 | **26/26** | 100% | 100% | 100% |

<!-- RESULTS:END -->

**Takeaway:** o ganho de 88% → 100% em correção veio de três mudanças independentes — `top_k` maior (mais contexto), `answer_v2` (regra de listagem), e `must_include` any-of (remove falso negativo em f06). Fidelidade e relevância se mantiveram em 100% durante todo o processo.

<details>
<summary>Jornada dos runs</summary>

**run-001 — baseline** `top_k=4, answer_v1`: 23/26 (88%). Três casos de síntese falhando por contexto insuficiente — 4 chunks não cobrem todo o currículo para perguntas de resumo amplo.

**run-002/003 — top_k 4→6**: 25/26 (96%). Dois casos de síntese resolvidos; s10 ("faça um resumo profissional") ainda precisava de mais contexto.

**run-004 — top_k 6→8**: 25/26. s10 ainda falhando.

**run-005 — answer_v2**: 26/26 ✓. Regra explícita "cite todos os empregadores presentes no contexto" resolveu o caso de síntese restante.

**run-006 — corpus↑** (adição de `projetos.md`): 24/26 (92%). Regressão: dois casos de síntese passaram a falhar com o corpus ampliado — mais documentos, mais ruído sem `top_k` suficiente.

**run-007 — dataset v3** (`must_include` any-of): 25/26 (96%). f06 voltou a passar (aceita "março de 2025" ou "03/2025"); s10 ainda falha.

**run-008 — top_k 8→12**: 26/26 ✓. s10 resolvido — 12 chunks cobrem o currículo completo para perguntas de resumo. Latência média: ~6,7 s (síntese: ~9,5 s).

</details>

### ⚠️ Limitações

- **Conjunto de desenvolvimento** (n=26): todas as decisões de hiperparâmetro foram tomadas sobre os mesmos 26 casos. O Wilson lower bound para 26/26 com IC 95% é ~87% — o "100%" pode não generalizar para perguntas inéditas.
- **Variância não medida**: cada configuração foi rodada uma vez. Um segundo run com os mesmos parâmetros pode dar resultado diferente por não-determinismo do modelo.
- **Avaliação humana pendente**: os casos de síntese com múltiplos empregadores foram validados manualmente durante o desenvolvimento, mas não há taxa de concordância sistemática entre o juiz LLM e um avaliador humano.

---

## 🗺️ Roadmap

- **Métricas de recuperação (hit@k, MRR):** medir qual fração dos casos tem a chunk-resposta entre os top-k recuperados; hoje só a qualidade da resposta final é avaliada.
- **Corpus alternativo (empresa fictícia):** segundo corpus com dados inventados para demonstração pública sem expor dados reais de carreira — a abstração de corpus já está implementada.
- **Calibração do juiz vs. avaliação humana:** anotar um subconjunto dos casos manualmente e medir taxa de concordância com o juiz LLM.
- **Conjunto de teste separado:** introduzir casos que nunca guiaram escolhas de hiperparâmetro; evitar overfitting ao dev set.
- **Múltiplas execuções por configuração:** estimar variância do modelo e do juiz; hoje um único run não distingue ganho real de flutuação aleatória.
- **Critério focal por categoria:** hoje `correctness` é avaliado em todos os casos; para `no_answer` o critério mais importante é `refusal_ok` — considerar pesos diferentes por categoria no score agregado. Também penalizar informação não pedida (ex.: citar Click Jobs para uma pergunta sobre setembro de 2026 que ainda não ocorreu).
