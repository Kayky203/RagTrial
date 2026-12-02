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

<!-- screenshots: adicionar docs/img/*.png quando disponíveis -->

---

## 🎯 Sobre o projeto

Um assistente de chat que responde perguntas sobre a experiência profissional de um desenvolvedor, alimentado por dois documentos reais: `curriculo.md` (histórico de empregos) e `projetos.md` (narrativa de projetos). O usuário pergunta — o sistema recupera os trechos mais relevantes via busca semântica e gera uma resposta fundamentada apenas nesses trechos.

A parte mais interessante não é o chat: é o painel de evals. Para cada configuração do pipeline (tamanho do índice, versão do prompt, estratégia de chunking), um runner executa um dataset de 26 casos reais com resposta esperada e chama um segundo modelo como juiz. O juiz avalia quatro critérios — correção, fidelidade, relevância e recusa adequada — e devolve um veredicto JSON validado pelo pydantic.

Esse ciclo fechado (pipeline → evals → ajuste → novo run) é o que permite mudar o `top_k` de 4 para 12 e saber com precisão quais casos melhoraram, quais regrediram e quanto a latência aumentou — sem depender de impressão subjetiva.

---

## ⚙️ Como funciona

### Pipeline de resposta

```
fontes .md ──► chunker ──► embeddings ──► índice em memória
                                               │
                                    pergunta ──► top_k retrieval (cosine)
                                               │
                                         contexto ──► ANSWER_MODEL ──► resposta
```

**Embeddings:** cada chunk de texto é convertido em um vetor pelo `EMBED_MODEL`. Na consulta, a pergunta também é convertida e comparada com todos os vetores por similaridade de cosseno:

```
           A · B
cos(A,B) = ─────       onde A, B são vetores de embedding
           |A||B|
```

Os `top_k` chunks com maior similaridade são montados como contexto numerado e enviados ao modelo de resposta.

### Pipeline do juiz

```
resposta ──► must_include check (determinístico) ──► se falhar: correctness=false, judge skipped
                                                  ──► se passar:  JUDGE_MODEL (JSON mode)
                                                                        │
                                              ┌─────────────────────────┘
                                              ▼
                              correctness / faithfulness / relevance / refusal_ok
                                              │
                                        pydantic Judge ──► Case ──► results/<name>.json
```

`must_include` verifica antes do judge se a resposta contém fatos obrigatórios (datas, nomes). Se algum faltar, o caso já é marcado como reprovado sem gastar uma chamada de API. O juiz avalia os demais casos por critério e devolve um JSON que o pydantic valida; em caso de JSON inválido, uma segunda tentativa inclui o erro no prompt.

### Diagrama completo

```mermaid
flowchart LR
    sources["📄 sources/\ncurriculo.md\nprojetos.md"]
    chunker["chunker\nsection / heading"]
    embed["embeddings\nEMBED_MODEL"]
    retrieval["top_k retrieval\ncosine"]
    answer["ANSWER_MODEL\nanswer_vN"]
    judge["JUDGE_MODEL\njudge_vN"]
    results["results/\n*.json"]
    panel["dashboard\nReact"]

    sources --> chunker --> embed --> retrieval --> answer --> judge --> results --> panel
```

---

## 🧩 Componentes

### Chunker — `backend/app/rag.py`

**O que faz**
- `chunk_by_section(text, max_size=500)` — divide por cabeçalhos em MAIÚSCULAS (curriculo.md); blocos (separados por linha em branco) são empacotados até `max_size`; nenhum bloco é cortado ao meio.
- `chunk_by_heading(text)` — divide por `## Título`; cada chunk vira `"Projeto: <Título>\n<corpo>"` e ignora separadores `---` e preamble.
- `chunk_source(text, strategy, size)` — despacha automaticamente: se o texto tiver alguma linha `## `, usa `chunk_by_heading`; caso contrário, usa `chunk()` com a estratégia passada.
- `chunk_by_size(text, size, overlap)` — janelas fixas com overlap; baseline, ignora estrutura.

**Depende de** `app/schemas.py` (`ChunkStrategy`)

### Embeddings + índice — `backend/app/rag.py`

**O que faz**
- `build_index(sources_dir, strategy, size)` — lê todos os `.md` de `sources/`, chama `chunk_source()` em cada um, embeds em batch via `llm.embed()`.
- `get_index(strategy, size)` — mantém um índice por `(strategy, size)`; construído na primeira chamada (lazy) com double-checked locking.
- `cosine(a, b)` e `retrieve(question, index, top_k)` — busca semântica pura Python.

```python
# backend/app/rag.py
def cosine(a: list[float], b: list[float]) -> float:
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(x * x for x in b))
    if na == 0 or nb == 0:
        return 0.0
    return sum(x * y for x, y in zip(a, b, strict=True)) / (na * nb)

def retrieve(question, index, top_k=TOP_K, embed=None):
    embed = embed or llm.embed
    [q] = embed([question])
    scored = [(c, cosine(q, v)) for c, v in zip(index.chunks, index.vectors, strict=True)]
    scored.sort(key=lambda cs: cs[1], reverse=True)
    return scored[:top_k]
```

**Depende de** `app/llm.py` (`embed`), `app/schemas.py`

### Cliente LLM / cache / retry — `backend/app/llm.py`

**O que faz**
- `DiskCache` — chave SHA-256 do dict `{op, model, prompt, system, temperature, json_mode}`; escrita atômica via arquivo `.tmp` (renomeado sobre o final).
- `RateLimiter` — janela deslizante de 60 s; no máximo `rpm` chamadas; espera e subtrai o tempo de throttle da latência medida.
- `LLM._call()` — backoff exponencial em 429/5xx; respeita `RetryInfo` do servidor; `QuotaExhausted` quando a cota diária é detectada.
- `LLM.generate()` — cache check → limiter → `generate_content` → cache write; `json_mode` ativa `response_mime_type=application/json`.
- `LLM.embed()` — cache por texto individual; chamadas em batches de até 100.

**Depende de** `google-genai`, `app/config.py` (env vars `GEMINI_API_KEY`, modelos, `LLM_RPM`, `LLM_MAX_RETRIES`, `LLM_CACHE_DIR`)

### Prompts de resposta — `backend/app/prompts/answer_vN.md`

**O que faz**
- Prompt de sistema versionado; a versão é gravada em `RunConfig.prompt_version`.
- `answer_v1.md`: regras base (responda só pelo contexto, não invente, português, máx. 5 frases).
- `answer_v2.md` (default): herda v1 + regra de listagem em sínteses (cite todos os empregadores/projetos do contexto sem omitir).
- `answer_v3.md` (não é default): herda v2 + sempre responda na terceira pessoa + prosa de resumo por empregador/projeto.
- Nunca editar versões existentes; mudança = novo arquivo + bump da constante `PROMPT_VERSION` ou do env `RAG_PROMPT_VERSION`.

**Depende de** `app/rag.py` (`system_prompt()`, `PROMPTS_DIR`)

### Juiz LLM — `backend/app/prompts/judge_v1.md` + `backend/app/schemas.py`

**O que faz**
- Rubric de sistema versionada; pergunta + expected + resposta + contextos chegam como JSON no user message (proteção contra injeção).
- Avalia 4 critérios: `correctness`, `faithfulness`, `relevance`, `refusal_ok`.
- `refusal_ok` é `null` para categorias `fact`/`synthesis` — forçado no código, não só no prompt.
- Resultado validado pelo pydantic:

```python
# backend/app/schemas.py
class Judge(Strict):
    # true = pass, false = fail, null = not evaluated / not applicable
    correctness: bool
    faithfulness: bool | None
    relevance: bool | None
    refusal_ok: bool | None  # only set for no_answer cases
    reason: str
```

**Depende de** `app/llm.py` (`generate(json_mode=True)`), `app/schemas.py`

### Runner de evals — `evals/run.py`

**O que faz**
- Carrega o dataset (`evals/dataset.jsonl`), instancia o pipeline RAG com a config do run.
- Para cada caso: RAG → `missing_terms()` → (se ok) judge.
- `missing_terms()` — verificação any-of case/accent-insensitiva antes de gastar uma chamada de juiz:

```python
# evals/dataset.py
def missing_terms(text, terms):
    haystack = normalize(text)
    for item in terms:
        if isinstance(item, list):        # any-of: basta uma alternativa
            if not any(normalize(alt) in haystack for alt in item):
                missing.append(item)
        else:
            if normalize(item) not in haystack:
                missing.append(item)
    return missing
```

- `QuotaExhausted` para o run, marca os casos restantes como erro, escreve o arquivo parcial.
- `--resume NAME` reexecuta só os casos com erro do run anterior; recusa se a config mudou.
- Registra `corpus_hash` (SHA-256[:16] das fontes + estratégia) e `dataset_version` em `RunConfig`.

**Depende de** `app/rag.py`, `app/llm.py`, `app/schemas.py`, `evals/dataset.py`

### Compare — `evals/compare.py`

**O que faz**
- `compare(a, b)` — diff de config, flips por caso/critério, sumários restritos aos casos em comum (para deltas significativos quando o dataset muda).
- Aviso automático quando `corpus_hash` difere entre os dois runs.

```python
# evals/compare.py  (fragmento de compare())
ca, cb = a.config.model_dump(), b.config.model_dump()
cmp.config_diff = {k: (ca[k], cb[k]) for k in ca if ca[k] != cb[k]}
```

**Depende de** `app/schemas.py`, `evals/run.py`

### Dashboard — `frontend/`

**O que faz**
- `npm run sync-data` copia `evals/results/*.json` → `frontend/public/data/`; o app lê JSON relativos, funciona em qualquer subpath (GitHub Pages).
- Visão geral: gráfico de correção por run (Recharts LineChart, rótulo k/n por ponto, ReferenceLine onde corpus/dataset muda), linhas de progresso por categoria, lista "Falhou neste run".
- Comparação: deltas por critério e categoria, lista de flips por caso.
- Drawer de caso: pergunta, resposta, contextos, veredictos, motivo do juiz.
- Demo mode: faz `GET /health`; se indisponível, serve `demo-chat.json` (gerado pelo sync-data a partir do último run) com banner "modo demo".
- Hash routing — sem configuração de servidor.

**Depende de** `frontend/public/data/*.json` (gerado por sync-data), `VITE_API_URL` (opcional)

---

## 🧱 Decisões de arquitetura

| Decisão | Por quê |
|---------|---------|
| **Índice em memória, construído lazy** | Dezenas de chunks → scan O(n) com cosine puro é instantâneo; embeddings ficam em cache em disco, então reiniciar não custa chamadas de API. |
| **Dois chunkers: `section` (MAIÚSCULAS) e `heading` (`##`)** | `curriculo.md` tem uma empresa por bloco separado por linha em branco; `projetos.md` tem um projeto por seção `##` com texto contínuo. Um chunker único cortaria os projetos no meio. |
| **Prompts e rubrica versionados (imutáveis)** | Mudar um prompt em produção invalida a comparação com runs anteriores. Cada versão é um arquivo novo; a versão usada fica gravada em `RunConfig`. |
| **`must_include` antes do juiz** | Datas e nomes são fatos críticos — uma falha aqui é garantida. Verificar deterministicamente evita gastar uma chamada de API do juiz para um resultado previsível. |
| **Cache em disco com chave SHA-256** | Reruns do mesmo dataset com a mesma config não chamam a API; latência de cache (~1 ms) é excluída da média medida. |
| **Uma config por run, gravada integralmente** | Modelos, `top_k`, prompt e estratégia de chunking ficam no JSON do run — não há ambiguidade sobre o que gerou aquele resultado ao comparar runs meses depois. |
| **Erros ≠ falhas (excluídos das taxas)** | Um crash por cota diária contamina as métricas se for contado como reprovação. `n_errors` fica visível separadamente; `--resume` converte erros em veredictos reais. |
| **Dashboard estático (sem backend)** | Resultados já são arquivos; `sync-data` os copia e o app lê URLs relativas. Funciona no GitHub Pages sem servidor. |

Ver `docs/decisions.md` para o log completo com alternativas rejeitadas.

---

## 📊 Resultados

<!-- RESULTS:START -->

| Run | Dataset | Mudança vs anterior | Correção k/n | Fidelidade | Relevância | Recusa |
| :--- | :---: | :--- | :---: | :---: | :---: | :---: |
| `run-001` | – | baseline | 23/26 | 100% | 100% | 100% |
| `run-002` | – | top\_k 4→6 | 25/26 | 100% | 100% | 100% |
| `run-003` | – | – | 25/26 | 100% | 100% | 100% |
| `run-004` | – | top\_k 6→8 | 25/26 | 100% | 100% | 100% |
| `run-005` | – | prompt→answer_v2 | 26/26 | 100% | 100% | 100% |
| `run-006` | – | corpus↑ | 24/26 | 100% | 100% | 100% |
| `run-007` | v3 | dataset→v3 | 25/26 | 100% | 100% | 100% |
| `run-008` | v3 | top\_k 8→12 | 26/26 | 100% | 100% | 100% |

<!-- RESULTS:END -->

> Para regenerar: `python3 scripts/gen_readme_table.py`

**Takeaway:** o ganho de 88% → 100% em correção veio de três mudanças independentes — `top_k` maior (mais contexto), `answer_v2` (regra de listagem), e `must_include` any-of (remove falso negativo em f06). Fidelidade e relevância se mantiveram em 100% durante todo o processo.

<details>
<summary>Jornada dos runs</summary>

**run-001 — baseline** `top_k=4, answer_v1`: 23/26 (88%). Três casos de síntese falhando por contexto insuficiente — 4 chunks não cobrem todo o currículo para perguntas de resumo amplo.

**run-002/003 — top_k 4→6**: 25/26 (96%). Dois casos de síntese resolvidos; s10 ("faça um resumo profissional") ainda precisava de mais contexto.

**run-004 — top_k 6→8**: manteve 25/26. Sem melhora em s10.

**run-005 — answer_v2**: 26/26 ✓. Regra explícita "cite todos os empregadores presentes no contexto" resolveu o caso de síntese restante.

**run-006 — corpus +projetos.md**: 24/26 — aparente regressão. Duas causas independentes: (1) f06 usava `must_include: "03/2025"` mas o modelo respondeu `"março de 2025"` — igualmente correto, falso negativo; (2) com mais chunks no índice, `top_k=8` já não trazia contexto suficiente para s10.

**run-007 — dataset v3**: 25/26. `must_include` agora aceita alternativas `["03/2025","março de 2025","mar/2025"]` (any-of); f06 corrigido. s10 ainda falha.

**run-008 — top_k 8→12**: 26/26 ✓. s10 resolvido — 12 chunks cobrem o currículo completo para resumos profissionais abrangentes.

</details>

### ⚠️ Limitações

- **n=26, ajustado no dev set.** Wilson lower bound para 26/26 com IC 95% é ~87%. Hiperparâmetros (`top_k`, prompt) foram escolhidos observando esse conjunto — a taxa real em perguntas novas pode ser menor.
- **Juiz não calibrado contra avaliação humana.** Falso positivos e negativos do juiz não são medidos. Um caso de desacordo sistemático foi corrigido manualmente (s05, `expected` impreciso).
- **Execução única por run.** Sem medida de variância — uma nova execução da mesma config pode produzir resultado diferente por nondeterminismo do modelo.
- **Latência ~6,7 s** média com `top_k=12`; sínteses chegam a ~9,5 s. A API gratuita do Gemini impõe cota diária, o que pode interromper um run a partir de ~20–25 chamadas.
- **Sem hit@k / MRR.** Não há métrica de recuperação por enquanto — ver roadmap.

---

## 📦 Instalação e execução

### Pré-requisitos

- Python 3.12+ com [uv](https://docs.astral.sh/uv/)
- Node 20+ com npm
- Chave de API do Google Gemini (`GEMINI_API_KEY`) e nomes de modelos válidos

### Variáveis de ambiente

Copie `.env.example` para `.env` na raiz e preencha:

| Variável | Obrigatória | Descrição |
|----------|:-----------:|-----------|
| `GEMINI_API_KEY` | ✓ | Chave da API do Google Gemini |
| `ANSWER_MODEL` | ✓ | Modelo para respostas (ex.: `gemini-2.0-flash`) |
| `JUDGE_MODEL` | ✓ | Modelo para o juiz (ex.: `gemini-2.0-flash`) |
| `EMBED_MODEL` | ✓ | Modelo de embeddings (ex.: `text-embedding-004`) |
| `RAG_TOP_K` | — | Chunks por consulta (padrão: `12`) |
| `RAG_PROMPT_VERSION` | — | Versão do prompt de resposta (padrão: `answer_v2`) |
| `LLM_RPM` | — | Requisições por minuto (padrão: `10`) |
| `LLM_CACHE_DIR` | — | Diretório do cache em disco (padrão: `.cache/llm`) |
| `CORS_ORIGINS` | — | Origens permitidas para o `/chat` (dev: `localhost:5173`) |
| `VITE_API_URL` | — | URL da API para o frontend (omitir = demo mode) |

### Backend

```bash
cd backend/
uv sync
uv run uvicorn app.main:app --reload   # API em http://localhost:8000
uv run pytest                          # 181 testes
```

### Frontend (dashboard)

```bash
# da raiz: copia evals/results/*.json para frontend/public/data/
npm run sync-data --prefix frontend

cd frontend/
npm install
npm run dev -- --port 5173 --strictPort   # dashboard em http://localhost:5173
npm test && npm run build                  # vitest + build de produção
```

**Demo mode:** se `VITE_API_URL` não estiver definido (ou o backend estiver indisponível), o chat serve respostas do `demo-chat.json` gerado pelo `sync-data` com um banner "modo demo". Nenhuma chamada à API é feita.

### Evals

```bash
# da raiz
uv run --project backend python -m evals.validate_dataset

# novo run (--limit N para subset; --top-k, --prompt-version para experimentos)
uv run --project backend python -m evals.run --name meu-run

# retomar casos com erro (cota diária)
uv run --project backend python -m evals.run --resume meu-run

# comparar dois runs
uv run --project backend python -m evals.compare run-007 run-008

# atualizar tabela do README
python3 scripts/gen_readme_table.py
```

---

## 🗺️ Roadmap

- **Métricas de recuperação (hit@k, MRR):** medir qual fração dos casos tem a chunk-resposta entre os top-k recuperados; hoje só a qualidade da resposta final é avaliada.
- **Corpus alternativo (empresa fictícia):** versão do projeto com dados inventados para demonstração pública sem expor dados de carreira pessoais.
- **Calibração do juiz vs. avaliação humana:** anotar um subconjunto dos casos manualmente e medir taxa de concordância com o juiz LLM antes de confiar nas métricas.
- **Conjunto de teste separado:** introduzir casos que nunca guiaram escolhas de hiperparâmetro; evitar overfitting ao dev set.
- **Múltiplas execuções por configuração:** estimar variância do modelo e do juiz; hoje um único run não distingue ganho real de flutuação aleatória.
- **Critério focal por categoria:** hoje `correctness` é avaliado em todos os casos; para `no_answer` o critério mais importante é `refusal_ok` — considerar pesos diferentes por categoria no score agregado.
