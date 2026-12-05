# Decisions

Short log: decision, why, alternative rejected. Newest at the bottom.

## Dataset tooling

### Dataset schema lives in `evals/dataset.py`, validated by pydantic
- **Why:** one model for the runner and the validator CLI; bad lines fail fast with line numbers.
- **Rejected:** a JSON Schema file for the dataset (second source of truth, weaker errors).

### `source` required for fact/synthesis, optional for no_answer
- **Why:** an unanswerable question has no source by definition; forcing one would be a fake value.
- **Rejected:** always-required `source` (would need a dummy file for no_answer cases).

### `must_include` checked deterministically before the judge
- **Why:** missing key facts/dates is a guaranteed correctness fail; no need to spend a judge call.
  Match is case-insensitive substring with normalized whitespace.
- **Rejected:** letting the judge catch it (slower, costs quota, nondeterministic);
  fuzzy/regex matching (more false passes, harder to reason about).

### Deterministic fail sets correctness=false, faithfulness/relevance=null
- **Why:** those criteria weren't evaluated; null excludes them from the pass rate instead of
  inventing a verdict.
- **Rejected:** marking all criteria failed (penalizes faithfulness for a correctness problem).

### `evals/` is a python package that adds `backend/` to `sys.path`
- **Why:** scripts run as `python -m evals.<x>` from the root and are importable from pytest,
  with no path hacks in each file.
- **Rejected:** putting eval code inside `backend/app` (user asked for `evals/`);
  making backend an installable package (extra build config for little gain).

## LLM-as-judge + runner

### Pass/fail per criterion instead of 1-5 scores
- **Why:** binary verdicts are more consistent across judge runs and aggregate into clear pass rates.
- **Rejected:** 1-5 Likert scores with a threshold (noisier, threshold is arbitrary).

### `refusal_ok` only for no_answer, forced to null in code otherwise
- **Why:** refusal only makes sense when the answer isn't in the sources; enforcing it in code
  doesn't depend on the model following instructions.
- **Rejected:** trusting the model's `refusal_ok` for every category.

### Rubric is the system prompt in `prompts/judge_vN.md`; case sent as a JSON user message
- **Why:** versioned rubric file (version stored in run config); JSON keeps case text clearly data,
  no template escaping, and a rubric change changes the cache key.
- **Rejected:** string-templating the case into the markdown (brace escaping, prompt injection).

### JSON mode + pydantic validation, one retry with error feedback
- **Why:** `response_mime_type=application/json` makes valid JSON likely; the retry prompt includes
  the error, which also bypasses the disk-cached invalid response.
- **Rejected:** retrying the identical prompt (would return the same cached bad output).

### Errored cases count as failures in pass rates (superseded, see "Errors are not failures")
- **Why:** an eval must not look better when the pipeline crashes; `n_errors` is reported too.
- **Rejected:** excluding errored cases from the denominator (hides regressions).

### Results JSON + `index.json`, no database
- **Why:** files are enough for a handful of runs; the frontend reads `index.json` for the run list.
- **Rejected:** sqlite (project rule: no DB).

### TS types generated from the JSON Schema by `app/export_schema.py`
- **Why:** pydantic stays the single source of truth; a test fails if schema/types drift.
- **Rejected:** hand-written TS (drifts); json-schema-to-typescript (node dep for a small schema).

### `app/rag.py` is an interface stub for now
- **Why:** the runner calls `rag.answer` directly; the stub pins the contract (`RagResult`) before
  the pipeline exists.
- **Rejected:** going through the HTTP api (slower, needs a running server).

## Chunking

### Default chunk strategy "section"; "size" kept as an option
- **Why:** cv-style sources are structured (ALL-CAPS headers, one blank-line block per job entry);
  keeping a section / job entry whole means one retrieved chunk answers a question about it, and
  lists like "NÃO TEM EXPERIÊNCIA COM" are never cut, which no_answer cases depend on.
- **How:** a section that fits `chunk_size` is one chunk; a longer one is packed block by block,
  each chunk prefixed with its header; a block is never split, even if oversized.
- **Rejected:** fixed-size windows as default (cut job entries mid-way, lose the section header);
  one chunk per block (loses header context, splits short lists that use blank lines).

### `chunk_strategy` recorded in run config
- **Why:** runs with different strategies aren't comparable; the panel must show which one ran.
- **Rejected:** keeping it implicit in `prompt_version` (hides a retrieval change behind a prompt name).

## RAG answer

### In-memory index, built lazily once; pure-python cosine
- **Why:** a handful of markdown sources = tens of chunks; a list scan is instant, embeddings are
  disk-cached by `llm.embed`, so a restart costs no api calls. First request pays the build.
- **Rejected:** a vector DB / faiss / numpy (project rule: no DB; extra deps for no gain at this size);
  building at import/startup (slows tests and server boot, needs the api key just to import).

### Answer prompt is a versioned system prompt (`prompts/answer_v1.md`), context in the user message
- **Why:** same pattern as the judge; `PROMPT_VERSION` in run config identifies it; numbered
  `[i] (source)` context blocks keep chunks distinguishable.
- **Rejected:** inline f-string prompt in code (unversioned, harder to diff).

### Fixed "don't know" sentence (`NO_ANSWER`), returned without the llm when nothing is retrieved
- **Why:** one exact phrase is easy for the judge and the UI to recognize; empty index or empty
  model reply maps to it instead of returning blank text.
- **Rejected:** a similarity threshold to refuse before calling the llm (needs tuning on real
  data first; may revisit once evals show false answers).

### `/chat` calls `rag.answer` directly, sync endpoint
- **Why:** same code path as the eval runner, so evals measure what users get; sync def runs in
  fastapi's threadpool since the llm client is blocking.
- **Rejected:** async endpoint wrapping blocking calls (would block the event loop).

### Settings reject empty model names / api key
- **Why:** a failed eval run recorded `answer_model: ""` from an empty `.env`; fail at startup instead.
- **Rejected:** defaulting model names (project rule: models only from env).

## Eval runner robustness

### Errors are not failures (supersedes "errored cases count as failures")
- **Decision:** errored cases (rag/judge crash, quota) are excluded from pass-rate denominators and
  reported separately: `n_cases`, `n_errors`, `n_judged`.
- **Why:** an error means "no verdict", not "bad answer". Counting it as a fail mixed infrastructure
  problems (free-tier quota) with answer quality: a run that hit the quota halfway looked like a
  quality regression. Errors stay visible via `n_errors`, and `--resume` turns them into verdicts.
- **Rejected:** errors as failures (previous rule; conflates quota with quality);
  dropping errored cases silently (hides that the run is incomplete).

### Daily quota (429 with RetryInfo > 5 min, or a `PerDay` quota id) is non-retryable
- **Why:** waiting hours inside a run is useless; the runner stops calling the llm, marks the
  failing case and all remaining cases as errored, and still writes the partial run.
  Short 429s still retry, honoring the server's RetryInfo delay when longer than our backoff.
  `/chat` returns 429 for it.
- **Rejected:** retrying with long backoff (hangs the run for hours); aborting without writing
  (loses the cases already judged and paid for).

### `--resume NAME` reruns only errored cases
- **Why:** with a daily quota, a run finishes over several days; already-judged cases are kept
  untouched, summary and index are rewritten. Refuses if the config changed, so a run never
  mixes models/prompts.
- **Rejected:** rerunning everything (wastes quota; the disk cache helps, but judge retries and
  changed prompts would still cost calls); allowing a config change on resume (incomparable cases).

### `index.json` is a derived cache, rebuilt from run files (`--rebuild-index`, auto on invalid)
- **Why:** after adding `n_judged`, legacy index entries failed `RunIndex` validation and every new
  run crashed on index update. Run files (config + cases) are the source of truth; summaries are
  recomputed with the current `summarize()`, so any summary schema change heals itself. Rebuild
  runs automatically when the index doesn't validate, after the new run file is written.
  Run files with a stale summary are rewritten too (cases untouched); `sample.json` is never indexed.
- **Rejected:** hand-editing the JSON (error-prone, repeats on every schema change); a migration
  script per schema version (more code than recomputing); making new fields optional in the
  schema (weakens types for the frontend forever to support old files).

## Experiments

### CLI overrides for rag settings (`--top-k`, `--chunk-strategy`, `--prompt-version`)
- **Why:** experiments without editing code. The effective config is validated (prompt file must
  exist), recorded in the run, and the answer function is built *from that config*, so what's
  recorded is by construction what ran. Models stay env-only. `--resume` replays the stored rag
  settings and only requires env-derived fields (models, judge prompt) to match.
- **Rejected:** env vars for rag settings (easy to forget what was set; not visible per run);
  recording overrides separately from config (two places to read).

### `evals/compare.py`: deltas over judged cases + per-case flips
- **Why:** pass-rate deltas hide churn (+1 fixed, -1 broken = 0pp); flips per case and criterion
  show what actually changed. Null verdicts and errored cases are never counted as flips.
  Summaries are recomputed on load, so old runs compare fine.
- **Rejected:** comparing only summary numbers; diffing answer text (noisy, not a verdict).

### `latency_ms` excludes rate-limiter and backoff sleep
- **Why:** it measured our own throttling, not the pipeline: with a low RPM, latency grew with
  case order. `llm` keeps a per-thread counter of seconds slept; the runner subtracts it.
  Latency still includes the time of failed attempts that were retried.
- **Rejected:** disabling the limiter during evals (breaks free-tier quota);
  timing only the raw api calls inside `llm` (misses retrieval/prompt time, needs plumbing).

## Dashboard (frontend/)

### Static dashboard reading copied JSON; no backend
- **Why:** results are files already; `npm run sync-data` copies `evals/results/*.json` to
  `public/data` (gitignored, generated) and the app fetches relative URLs, so it deploys to
  GitHub Pages as plain files. `base` defaults to `./` (any subpath), `VITE_BASE` overrides.
- **Rejected:** serving results from the FastAPI app (needs a server for a read-only view);
  importing JSON into the bundle (rebuild per run, bloats the bundle).

### Hash routing (`#/cases?run=…&case=…`), filters and selection in the URL
- **Why:** works on Pages without server rewrites; every view, filter and open case is a
  shareable link; no router dependency.
- **Rejected:** react-router with history mode (404s on Pages refresh without a fallback hack).

### Data helpers mirror the python, verified against a python-generated fixture
- **Why:** `summarize`, deltas and flips are re-implemented in `src/lib/metrics.ts` so Compare
  recomputes summaries like `evals/compare.py`; a vitest asserts the ts summary of
  `sample.json` equals the python one, so the two can't silently drift.
- **Rejected:** precomputing comparisons in python for every run pair (n² files);
  trusting stored summaries in Compare (stale after schema changes).

### Chart colors: fixed slot per criterion from a validated palette; status kept separate
- **Why:** correctness/faithfulness/relevance/refusal always get the same hue (color follows the
  criterion, never rank); the 4-slot palette passes CVD and normal-vision checks in light and
  dark. Two light hues are under 3:1 on the surface, so every chart has a legend and a
  "Ver como tabela" view. Verdict badges use icon + label with ink text; color only reinforces.
- **Rejected:** recharts default colors (not checked for CVD/dark); colored text for verdicts
  (fails contrast for yellow/green on light).

### Recharts
- **Why:** declarative React API, built-in responsive container and tooltips; split into its
  own chunk so app code stays small.
- **Rejected:** hand-rolled SVG (more code for axes/tooltips); heavier libs (echarts, plotly).

## Public chat UI

### Response schema adds `contexts[{text, score}]`, `answer_model`, `latency_ms`
- **Why:** the UI shows which chunks were retrieved (and how relevant), which model answered,
  and how fast — without those fields the client can't distinguish a demo answer from a live one
  or surface retrieval quality. `ContextItem` replaces `str` in `RagResult.contexts`; the eval
  runner was updated to extract `.text` from each item so `Case.contexts: list[str]` is unchanged.
- **Rejected:** a separate `/chat/details` endpoint (another round-trip); keeping contexts as
  strings (the score is cheap to pass and needed by the UI to show confidence).

### Per-IP sliding-window rate limit + global daily cap (in-memory)
- **Why:** protects the free-tier Gemini quota from one client burning it; in-memory is enough
  for a single-process deploy, no Redis needed. Per-IP limit returns 429 + `Retry-After`; daily
  cap and upstream quota exhaustion return 503 + `Retry-After` (service unavailable, not the
  client's fault). Both counters reset automatically (IP window: 60 s; cap: UTC midnight).
- **Rejected:** a middleware (harder to unit-test with `Depends`-based settings override);
  Redis (overkill for a single process, adds a dependency).

### Upstream 429 / 5xx mapped to 503 `{error, retry_after}`; never forward raw API errors
- **Why:** Gemini error messages can contain quota IDs, project names, or other internal
  details. 503 "service temporarily unavailable" is accurate and leaks nothing. The 429 path
  (per-IP) stays 429 to let clients distinguish "you are too fast" from "backend is down".
- **Rejected:** forwarding `e.message` from `APIError` (leaks internal details); using 502
  for quota exhaustion (502 means gateway error, not quota; 503 is correct for "try again later").

### CORS origins via `get_cors_origins_at_startup()` (pydantic-settings, no `os.getenv`)
- **Why (bug fixed):** the original `os.getenv("CORS_ORIGINS")` read the OS environment only;
  pydantic-settings loads `.env` into model fields but does NOT inject them into `os.environ`,
  so a value set only in `.env` was silently ignored and origins were always empty.
  Fix: `get_cors_origins_at_startup()` uses a minimal `BaseSettings` subclass (no required
  fields) to read `CORS_ORIGINS` from env / `.env`. `Settings` also exposes `cors_origins` as a
  property (via `cors_origins_raw: str` with `validation_alias="cors_origins"`) so the same
  parsing logic is reachable from the full settings object.
  `cors_origins_raw` is `str` (not `list[str]`) to prevent pydantic-settings from attempting
  JSON-parsing on comma-separated values, which raises `SettingsError`.
  Middleware is added at import time (before the first ASGI call); Starlette 1.10 raises
  `RuntimeError` if `add_middleware` is called inside a lifespan (the middleware stack is built
  when the lifespan event fires, before user code runs).
  Dev defaults (`localhost:5173`) apply when `CORS_ORIGINS` is absent.
- **Rejected:** `os.getenv` (doesn't read `.env`); lifespan-based `add_middleware` (breaks in
  Starlette 1.10 — stack is built before lifespan user code runs); `list[str]` field type
  (pydantic-settings JSON-parses it and fails on comma-separated strings).

### Chat view demo mode: health-check `/health`, serve from `demo-chat.json` if unavailable
- **Why:** the dashboard is a static page deployable to GitHub Pages with no server; without
  demo mode it would show a blank chat with an error. `sync-data` generates `demo-chat.json`
  from the latest eval run so the demo answers are real pipeline outputs, not invented text.
  The UI shows a "modo demo" banner so the user knows they are not hitting the live model.
- **Rejected:** hard-coding a sample Q&A (invented content, not representative);
  disabling the chat tab when no server is configured (unhelpful for a portfolio site).

### `<dialog>` native element for the case detail drawer
- **Why:** focus trap, Esc to close and backdrop click come for free; no JS needed to manage
  focus or block scroll.
- **Rejected:** custom `div` with `aria-modal` and manual focus management (more code, more
  edge cases).

### Eval fixes: compare deltas on common cases; per-case cached flag; `--no-cache`

#### `compare.py` deltas over common cases only
- **Decision:** `format_comparison` now uses summaries recomputed from the cases present in BOTH
  runs (via `Comparison.common_summary_a/b`). When case sets differ, a note is printed and exclusive
  cases are listed with their per-case verdict (pass / fail: ... / error).
- **Why:** when run A has N cases and run B has M cases, using the full summary makes the delta
  depend on which cases exist, not on whether answers improved. A case added to B that is an easy
  pass inflates B's rate; a removed hard case deflates A's. Restricting to common cases makes the
  delta answer "did answers change for the same questions?".
- **Rejected:** always requiring identical case sets (too strict; runs can legitimately differ if
  the dataset evolved); showing both full and common stats (too noisy for the CLI output).

#### Per-case `cached` flag + `avg_latency_ms` excludes cache hits
- **Decision:** `Case.cached: bool = False` records whether the LLM answer was served from the
  disk cache. `stats().avg_latency_ms` now filters out cached cases (and null-latency error cases).
  `--no-cache` on `evals/run.py` bypasses the disk cache read for answer calls only (embeds and
  judge calls are unaffected).
- **Why:** a cache hit costs ~1 ms (a disk read); including it in the latency average masked the
  true API latency. With caching enabled, a second run of the same dataset shows near-zero latency
  — `avg_latency_ms = null` when every answer came from cache makes this explicit. `--no-cache`
  lets you measure real API latency without discarding cached data for future runs.
- **Rejected:** disabling the whole cache for latency runs (wastes quota); a separate latency
  metric alongside a cached-inclusive one (more schema fields with limited benefit).

### Resultados de evals versionados no repositório
- **Decisão:** `evals/results/*.json` (index, runs, sample) são rastreados pelo git.
  `.gitignore` não ignora mais esse diretório.
- **Por quê:** os arquivos de resultado são a evidência primária do projeto (qual modelo, qual
  prompt, qual top_k gerou qual taxa de acerto) e a fonte de dados do dashboard estático.
  Sem versionamento, um resultado antigo se perde ao reexecutar; o histórico de runs fica fora
  do repositório e qualquer pessoa que clone o projeto não consegue abrir o dashboard.
  Os arquivos são pequenos (JSON de texto, dezenas de KB), não contêm segredos e mudam
  raramente — o custo de rastreá-los é irrisório.
- **Rejeitado:** manter os resultados fora do git e copiá-los manualmente (dificulta reprodução
  e colaboração); usar um artefato externo como DVC ou S3 (dependência extra desnecessária para
  o tamanho do projeto).

### Desacordo do juiz em s05 — expected corrigido; calibração humana necessária
- **Decisão:** o campo `expected` de s05 ("O que ele fez com busca semântica?") foi alterado de
  "Na Click Jobs, implementou busca semântica com embeddings na plataforma de recrutamento." para
  "Na Click Jobs, a reescrita da página principal da plataforma de recrutamento incluiu busca
  semântica com embeddings." — refletindo a frase real da fonte (`curriculo.md`).
- **Por quê:** nos runs 001–005 o juiz reprovava respostas corretas do modelo em s05. A análise
  mostrou que o `expected` original era uma paráfrase mais curta que a fonte; o juiz (que compara
  com o `expected`) cobrava a reescrita da página, mas o `expected` não a mencionava, gerando
  desacordo sistemático. A correção torna o `expected` fiel à fonte e remove a ambiguidade.
- **Lição:** o LLM-juiz precisa de calibração humana periódica: um `expected` impreciso produz
  falsos negativos silenciosos que contaminam as métricas de qualidade. Revisar casos com
  discrepância recorrente entre runs é parte do ciclo de manutenção do dataset.

### Defaults RAG: top_k=8 e answer_v2 escolhidos após runs 001–005
- **Decisão:** `Settings.rag_top_k = 8` e `Settings.rag_prompt_version = "answer_v2"` tornaram-se
  os defaults do sistema, usados por `/chat` e pelo runner de evals quando não há override de CLI.
  Configuráveis via `RAG_TOP_K` e `RAG_PROMPT_VERSION` em `.env`.
- **Por quê:** os runs 001–005 mostraram que top_k=8 aumenta recall sem custo de latência
  perceptível (casos no_answer continuaram corretos) e answer_v2 reduziu omissões em perguntas de
  síntese. Registrar os defaults em `Settings` garante que `/chat` e evals usem o mesmo
  comportamento automaticamente, sem depender de flags manuais a cada execução.
- **Rejeitado:** alterar `rag.TOP_K` e `rag.PROMPT_VERSION` diretamente (constantes de módulo não
  são configuráveis via env; afetariam testes que dependem dos valores originais);
  exigir flags explícitas em cada run (dificulta reprodutibilidade e garante erros de omissão).

### `answer_v2.md`: regra extra para perguntas de resumo/visão geral
- **Decision:** `answer_v2.md` herda todas as regras de `answer_v1.md` e acrescenta: para
  perguntas de resumo ou visão geral, citar todos os empregadores, projetos e clientes presentes
  no contexto sem omitir nenhum.
- **Why:** nos casos de categoria `synthesis` ("liste empresas", "resuma a experiência"), o modelo
  às vezes omite itens ao resumir. Uma regra explícita na versão v2 do prompt corrige isso sem
  alterar o comportamento das perguntas factuais (v1 permanece o default).
  A versão do prompt é registrada em `RunConfig.prompt_version`, então runs com v1 e v2 são
  comparáveis via `evals/compare.py`.
- **Rejected:** editar `answer_v1.md` (quebraria o princípio de não editar versões existentes;
  invalidaria comparações com runs anteriores); prompt separado por categoria (mais complexo,
  exige lógica de seleção no runner).

### `useAsync` custom hook; no data-fetching library
- **Why:** the dashboard fetches at most two JSON files per view (index + run); 15 lines cover
  the full lifecycle (key-based cancellation of stale responses, loading/error/ok states)
  without an extra dependency.
- **Rejected:** SWR / React Query (heavy for read-only static files with no cache invalidation
  or mutation needs).

### corpus update: `projetos.md` + chunker por cabeçalho, `corpus_hash`, `answer_v3`

#### `projetos.md` e chunker por `## ` heading
- **Decisão:** adicionado `backend/data/sources/projetos.md` com seções `## ` e separadores `---`,
  escrito em primeira pessoa. Novo `chunk_by_heading(text)` em `rag.py`: cada `## <Título>` vira
  um chunk prefixado com "Projeto: <Título>"; linhas `---` e preamble antes do primeiro `## ` são
  descartados; o corpo de cada seção não é fragmentado por linhas em branco. `chunk_source()`
  despacha automaticamente: arquivos com `## ` usam `chunk_by_heading`, demais usam `chunk()`.
  `build_index` chama `chunk_source` em vez de `chunk`.
- **Por quê:** `curriculo.md` usa cabeçalhos em MAIÚSCULAS e blocos separados por linha em branco
  (uma empresa por bloco); `projetos.md` tem uma seção por empresa/projeto com texto contínuo.
  Manter os dois comportamentos separados evita fragmentar as seções de projeto em chunks pequenos
  sem contexto suficiente.
- **Rejeitado:** estratégia única parametrizada (exigiria lógica condicional por arquivo dentro da
  função de chunking, misturando responsabilidades); detecção por nome de arquivo (frágil ao renomear).

#### `corpus_hash` em `RunConfig`
- **Decisão:** `RunConfig` ganha o campo `corpus_hash: str = ""` (SHA-256[:16] das fontes + estratégia
  de chunking). Calculado em `execute()` antes de salvar o run. `compare.py` emite aviso visível
  quando os dois hashes são diferentes e não vazios. Runs antigos (sem hash) são carregados com
  `corpus_hash=""` e não disparam o aviso.
- **Por quê:** sem rastrear o corpus, comparar run-001 (apenas curriculo.md) com um run pós-adição
  de projetos.md não faz sentido — as diferenças de qualidade podem vir do corpus, não do prompt.
  O aviso alerta o analista sem bloquear o fluxo.
- **Rejeitado:** hash do índice em memória (calculado de forma preguiçosa, não salvo no JSON);
  campo separado fora de `RunConfig` (dificulta leitura no dashboard e exportação para index.json).

#### `answer_v3.md`: fonte em primeira pessoa, resposta sempre em terceira pessoa + prosa de resumo
- **Decisão:** `answer_v3.md` herda as regras de `answer_v2.md` e acrescenta: (a) a fonte é escrita
  em primeira pessoa pelo próprio Kayky — sempre responder na terceira pessoa; (b) resumos em prosa
  natural (um parágrafo curto por empregador/projeto: o que foi construído, tecnologia, resultado),
  sem listar competências nem "não tem experiência" a não ser que seja perguntado, e nunca inventar
  números ausentes do contexto. Não é o default do sistema.
- **Por quê:** `projetos.md` é escrito em primeira pessoa ("Trabalhei..."); sem a regra (a), o modelo
  pode espelhar a primeira pessoa do contexto e responder "Trabalhei na Click Jobs...", o que é
  incorreto para um assistente sobre Kayky. A regra (b) melhora a densidade informativa dos resumos
  para leitores externos (recrutadores), sem mudar o comportamento das perguntas factuais simples.
- **Rejeitado:** alterar `answer_v2.md` (quebraria a imutabilidade das versões e invalidaria comparações);
  pós-processamento da resposta no backend (adiciona latência e ponto de falha sem controle de qualidade).

### `must_include` aceita alternativas (dataset v3)
- **Decisão:** cada item de `must_include` pode ser uma string (backward-compatible) ou uma lista de
  strings alternativas (qualquer-um-dos). Um item de lista passa se qualquer alternativa aparecer na
  resposta (match case/accent-insensitivo). `normalize()` em `dataset.py` agora também remove acentos
  via NFKD. `dataset_version: str = ""` adicionado a `RunConfig` (calculado como constante `"v3"` em
  todos os novos runs; `""` em runs antigos). `schemas.py` atualizado: `must_include_missing:
  list[str | list[str]]`. Regenerados: `results.schema.json`, `index.schema.json`, `frontend/src/types.ts`.
  `CaseDrawer.tsx` atualizado para renderizar itens de lista como `[a | b]`.
- **Por quê:** run-006 gerou regressão falsa no caso f06 porque o modelo respondeu "março de 2025" em
  vez de "03/2025". O match literal exigia exatamente o formato do curriculo.md (numérico); formulações
  escritas por extenso são igualmente corretas. A alternativa any-of preserva o rigor do teste sem
  rejeitar respostas semanticamente corretas.
- **Rejeitado:** remover must_include de f06 (perde verificação determinística para datas, que são fatos
  críticos); ampliar o expected para incluir todas as variantes (redundante e frágil); match por regex
  (mais poderoso do que necessário, dificulta leitura do dataset).

### abstração de corpus (kayky como corpus padrão)

- **Decisão:** fontes movidas para `backend/data/corpora/<corpus_id>/sources/`; datasets para
  `evals/datasets/<corpus_id>.jsonl`; resultados para `evals/results/<corpus_id>/`. Corpus atual
  `kayky` mantém histórico via `git mv`. `RunConfig` ganha `corpus_id: str = "kayky"` (valor padrão
  para runs legados). `corpus_hash` existente preservado: `kayky` gera `0c0cb3b44ba97ccb`, idêntico
  ao run-008 — 26/26 casos inalterados. API: `POST /chat` aceita `corpus_id` opcional (422 se
  desconhecido); `GET /corpora` lista ids + metadados de `corpus.json`. CLI: `--corpus` em
  `evals/run.py`, `evals/compare.py`, `evals/validate_dataset.py` (padrão `kayky`). `compare.py`
  emite aviso quando `corpus_id` difere entre runs. `sync-data.mjs` copia por corpus para
  `public/data/<corpus_id>/`.
- **Por quê:** permitir um segundo corpus sem mexer na lógica existente; isolamento total de índice,
  dataset e resultados por corpus. O padrão `kayky` mantém compatibilidade retroativa: runs antigos
  (sem `corpus_id` no JSON) são carregados com `corpus_id="kayky"` pelo valor default do pydantic.
- **Rejeitado:** corpus como env var (não permite múltiplos corpora simultâneos na API); corpus como
  subdiretório dentro do `sources/` existente (mistura arquivos de corpora distintos);
  migration script separado (pydantic default torna a migração transparente no load).

### top_k 12: novo padrão do sistema

- **Decisão:** `Settings.rag_top_k` alterado de 8 para 12. Ponto único de verdade; `--top-k` ainda
  substitui via CLI.
- **Evidência (run-007 vs run-008 no dataset de 26 casos):**
  - s10 ("faça um resumo profissional"): fail → pass com top_k=12 (contexto insuficiente com 8 chunks)
  - Sem regressões em outros casos
  - Faithfulness e relevância: 100% nos dois runs
  - run-008: 100% de pass-rate geral
- **Trade-off:** latência média ~6,7 s (vs ~5 s com top_k=8); síntese ~9,5 s (janela de contexto
  maior). Aceitável para o caso de uso (chat não-interativo em tempo real, eval offline).
- **Ressalva:** ajustado no conjunto de desenvolvimento (n=26). Wilson lower bound ~87% com IC 95%.
  Resultado deve ser validado com conjunto maior antes de generalizar.
- **Rejeitado:** top_k=16 (latência acima de 12 s em síntese; ganho marginal não justifica);
  manter top_k=8 (s10 continuaria falhando em resumos que exigem visão completa do currículo).

### Prompts agnósticos ao corpus via `{{subject}}` (em vez de um arquivo por corpus)

- **Decisão:** `answer_v*/judge_v*` usam `{{subject}}` como único placeholder de nome; cada
  `corpus.json` tem um campo `"subject"` obrigatório. Optionalmente, `"no_answer"` explicita a
  mensagem de recusa (kayky preserva o texto exato para manter o cache LLM; outros corpora recebem
  texto gerado do `subject`). Renderização ocorre em `system_prompt()` / `load_rubric()` no momento
  do uso, não em carga.
- **Por que:** um único template por versão de prompt, independente do corpus, é mais fácil de
  manter e testar. Adicionar um novo corpus não exige criar novos arquivos de prompt.
- **Rejeitado:** um par `answer_vN_<corpus>.md` / `judge_vN_<corpus>.md` por corpus (proliferação
  de arquivos; mudança de rubrica obriga duplicação); subject como campo de `Settings` / env
  (impossibilitaria múltiplos corpora simultâneos na mesma instância).

---

## Ingestão de PDF (pypdf, extraction_mode="layout")

- **Decisão:** usar `pypdf` para extração de texto de PDFs, com `extraction_mode="layout"` como
  padrão e fallback automático para `"plain"` quando o modo layout retorna texto vazio. Chunk =
  uma página; prefixo `[<arquivo> p.<N>]` no texto do chunk para rastreabilidade.
- **Por que:** corpora empresariais frequentemente incluem tabelas em PDF (catálogos, contratos).
  O modo layout mantém linhas de tabela intactas numa única linha, evitando que pypdf quebre
  células em linhas separadas e perca o alinhamento. Fallback para plain garante que PDFs sem
  layout estruturado (texto corrido) ainda sejam indexados.
- **Por que corpus_hash inclui pdf_extract_mode apenas quando há PDFs:** corpora md-only
  (como kayky) não mudam de hash ao adicionar o parâmetro — retrocompatibilidade com runs
  anteriores. Hashes de corpora com PDF incluem o modo para que mudanças de extração
  invalidem o cache corretamente.
- **Rejeitado:** PDFMiner (mais pesado, sem fallback limpo); LangChain PDF loaders (dependência
  desnecessária); chunk por parágrafo em vez de por página (perde a âncora de página, dificulta
  citação de fonte).
