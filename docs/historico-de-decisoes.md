# Histórico de Decisões

> **Diário detalhado** de decisões técnicas: o quê, por quê e o que foi descartado.
> Decisões de arquitetura com impacto duradouro têm um ADR formal em [`docs/adr/`](adr/README.md).
> Mais recentes ao final.

---

## Ferramentas do dataset

### Schema do dataset em `evals/dataset.py`, validado por pydantic
- **Status:** Ativa
- **Por quê:** um único modelo para o runner e o validador CLI; linhas inválidas falham rápido com número de linha.
- **Rejeitado:** arquivo JSON Schema para o dataset (segunda fonte de verdade, erros mais fracos).

### `source` obrigatório para fact/synthesis, opcional para no_answer
- **Status:** Ativa
- **Por quê:** uma pergunta sem resposta não tem fonte por definição; forçar uma seria um valor falso.
- **Rejeitado:** `source` sempre obrigatório (exigiria um arquivo dummy para casos no_answer).

### `must_include` verificado deterministicamente antes do juiz
- **Status:** Ativa — ver também [ADR-0005](adr/0005-must-include-antes-do-juiz.md)
- **Por quê:** fatos/datas ausentes são falha de corretude garantida; não há razão para gastar uma chamada ao juiz. Match é substring case-insensitivo com normalização de espaços e acentos (NFKD).
- **Rejeitado:** deixar o juiz detectar (mais lento, custa cota, não-determinístico); match fuzzy/regex (mais falsos positivos, mais difícil de raciocinar).

### Falha determinística define correctness=false, faithfulness/relevance=null
- **Status:** Ativa
- **Por quê:** esses critérios não foram avaliados; null os exclui da taxa de aprovação em vez de inventar um veredito.
- **Rejeitado:** marcar todos os critérios como reprovados (penaliza fidelidade por um problema de corretude).

### `evals/` é um pacote Python que adiciona `backend/` ao `sys.path`
- **Status:** Ativa
- **Por quê:** scripts executam como `python -m evals.<x>` a partir da raiz e são importáveis pelo pytest, sem hacks de path em cada arquivo.
- **Rejeitado:** colocar o código de eval dentro de `backend/app` (conflito de responsabilidade); tornar o backend um pacote instalável (config extra de build sem ganho).

---

## LLM-as-judge + runner

### Veredicto binário por critério (em vez de scores 1–5)
- **Status:** Ativa — ver também [ADR-0004](adr/0004-juiz-llm-binario.md)
- **Por quê:** vereditos binários são mais consistentes entre runs e agregam diretamente em taxa de aprovação.
- **Rejeitado:** scores Likert 1–5 com threshold (mais ruidosos; threshold é arbitrário).

### `refusal_ok` só para no_answer; forçado para null em código para outras categorias
- **Status:** Ativa
- **Por quê:** recusa só faz sentido quando a resposta não está nas fontes; a aplicação em código não depende do modelo seguir instruções.
- **Rejeitado:** confiar no `refusal_ok` do modelo para toda categoria.

### Rubrica é o system prompt em `prompts/judge_vN.md`; caso enviado como JSON na mensagem do usuário
- **Status:** Ativa — ver também [ADR-0003](adr/0003-prompts-versionados-imutaveis.md)
- **Por quê:** arquivo de rubrica versionado (versão gravada em run config); JSON mantém o caso claramente como dado, sem escapamento de template, e uma mudança de rubrica muda a chave de cache.
- **Rejeitado:** interpolar o caso no Markdown via template (escapamento de chaves, injeção de prompt).

### JSON mode + validação pydantic, uma nova tentativa com feedback de erro
- **Status:** Ativa
- **Por quê:** `response_mime_type=application/json` torna JSON válido provável; o prompt de nova tentativa inclui o erro, o que também contorna o output inválido cacheado em disco.
- **Rejeitado:** repetir o prompt idêntico (retornaria o mesmo output ruim cacheado).

### Casos com erro contam como falha nas taxas de aprovação *(substituída)*
- **Status:** Substituída por [ADR-0007](adr/0007-erros-nao-sao-falha.md) — ver também [ADR-0006](adr/0006-erros-como-falha.md)
- **Por quê (original):** um eval não pode parecer melhor quando o pipeline falha; `n_errors` era reportado separadamente.
- **Rejeitado (original):** excluir casos com erro do denominador (escondia regressões).
- **Por que foi substituída:** cota diária esgotada marcava metade do run como "falha de qualidade" quando na verdade era falha de infraestrutura.

### Resultados JSON + `index.json`, sem banco de dados
- **Status:** Ativa — ver também [ADR-0008](adr/0008-resultados-versionados-git.md)
- **Por quê:** arquivos bastam para um punhado de runs; o frontend lê `index.json` para a lista de runs.
- **Rejeitado:** sqlite (regra do projeto: sem banco).

### Tipos TS gerados a partir do JSON Schema por `app/export_schema.py`
- **Status:** Ativa
- **Por quê:** pydantic permanece a fonte única de verdade; um teste falha se schema/tipos divergirem.
- **Rejeitado:** TS escrito à mão (deriva); json-schema-to-typescript (dependência node para um schema pequeno).

### `app/rag.py` como stub de interface *(histórica)*
- **Status:** Histórica — pipeline RAG totalmente implementado desde os primeiros runs
- **Por quê (original):** o runner chamava `rag.answer` diretamente; o stub fixava o contrato (`RagResult`) antes do pipeline existir.
- **Rejeitado (original):** ir via API HTTP (mais lento, precisa de servidor rodando).

---

## Chunking

### Estratégia padrão "section"; "size" mantida como opção
- **Status:** Ativa — ver também [ADR-0002](adr/0002-chunking-secao-cabecalho.md)
- **Por quê:** fontes no estilo currículo são estruturadas (cabeçalhos em MAIÚSCULAS, um bloco por empresa separado por linha em branco); manter seção/empresa intacta garante que um chunk recuperado responda uma pergunta sobre ela, e listas como "NÃO TEM EXPERIÊNCIA COM" nunca são cortadas (casos no_answer dependem disso).
- **Como:** uma seção que cabe em `chunk_size` vira um chunk; uma seção maior é empacotada bloco a bloco, cada chunk prefixado com o cabeçalho; um bloco nunca é dividido mesmo se oversized.
- **Rejeitado:** janelas de tamanho fixo como padrão (cortam entries no meio, perdem cabeçalhos); um chunk por bloco (perde contexto de cabeçalho, divide listas curtas com linhas em branco).

### `chunk_strategy` gravado em run config
- **Status:** Ativa
- **Por quê:** runs com estratégias diferentes não são comparáveis; o painel deve mostrar qual foi usada.
- **Rejeitado:** manter implícito em `prompt_version` (esconde mudança de recuperação atrás de um nome de prompt).

---

## Resposta RAG

### Índice em memória, construído lazy; cosseno em Python puro
- **Status:** Ativa — ver [ADR-0001](adr/0001-indice-em-memoria.md)
- **Por quê:** dezenas de chunks de Markdown; varredura O(n) é instantânea, embeddings são cacheados em disco pelo `llm.embed` — restart não custa chamadas à API. A primeira requisição paga o build.
- **Rejeitado:** banco vetorial / FAISS / numpy (regra do projeto: sem banco; dependências extras sem ganho nesse tamanho); build no import/startup (atrasa testes e boot do servidor, precisa da chave de API só para importar).

### Prompt de resposta é um system prompt versionado (`prompts/answer_v1.md`), contexto na mensagem do usuário
- **Status:** Ativa — ver também [ADR-0003](adr/0003-prompts-versionados-imutaveis.md)
- **Por quê:** mesmo padrão do juiz; `PROMPT_VERSION` em run config o identifica; blocos numerados `[i] (source)` mantêm chunks distinguíveis.
- **Rejeitado:** prompt inline em f-string no código (sem versão, difícil de fazer diff).

### Frase "não sei" fixa (`NO_ANSWER`), retornada sem chamar o LLM quando nada é recuperado
- **Status:** Ativa
- **Por quê:** uma frase exata é fácil para o juiz e a UI reconhecerem; índice vazio ou resposta vazia do modelo mapeia para ela em vez de retornar texto em branco.
- **Rejeitado:** threshold de similaridade para recusar antes do LLM (precisa de calibração em dados reais; pode revisitar quando evals mostrarem falsas respostas).

### `/chat` chama `rag.answer` diretamente, endpoint síncrono
- **Status:** Ativa
- **Por quê:** mesmo código do runner de evals, então evals medem o que o usuário recebe; `def` síncrono roda na threadpool do FastAPI pois o cliente LLM é bloqueante.
- **Rejeitado:** endpoint async wrapping chamadas bloqueantes (bloquearia o event loop).

### Settings rejeita nomes de modelo vazios / chave de API vazia
- **Status:** Ativa
- **Por quê:** um run com falha registrou `answer_model: ""` de um `.env` vazio; falha no startup em vez de na execução.
- **Rejeitado:** default de nomes de modelo (regra do projeto: modelos só via env).

---

## Robustez do runner de evals

### Erros não são falhas (substitui "casos com erro contam como falha")
- **Status:** Ativa — ver [ADR-0007](adr/0007-erros-nao-sao-falha.md)
- **Decisão:** casos com erro (crash no rag/juiz, cota) são excluídos dos denominadores de taxa de aprovação e reportados separadamente: `n_cases`, `n_errors`, `n_judged`.
- **Por quê:** um erro significa "sem veredito", não "resposta ruim". Contá-lo como falha misturava problemas de infraestrutura (cota gratuita) com qualidade de resposta: um run que atingiu a cota na metade parecia uma regressão de qualidade. Erros ficam visíveis em `n_errors` e `--resume` os converte em vereditos.
- **Rejeitado:** erros como falha (regra anterior; confunde cota com qualidade); descartar casos com erro silenciosamente (esconde que o run está incompleto).

### Cota diária (429 com RetryInfo > 5 min, ou id de cota `PerDay`) não é retriável
- **Status:** Ativa
- **Por quê:** esperar horas dentro de um run é inútil; o runner para de chamar o LLM, marca o caso com falha e todos os restantes como erro, e ainda assim salva o run parcial. 429s curtos ainda fazem retry, respeitando o `RetryInfo` do servidor quando mais longo que nosso backoff. `/chat` retorna 503 para cota esgotada.
- **Rejeitado:** retry com backoff longo (paralisa o run por horas); abortar sem salvar (perde os casos já julgados e pagos).

### `--resume NAME` reexecuta apenas casos com erro
- **Status:** Ativa
- **Por quê:** com cota diária, um run termina ao longo de vários dias; casos já julgados ficam intactos, sumário e index são reescritos. Recusa se a config mudou — um run nunca mistura modelos/prompts.
- **Rejeitado:** reexecutar tudo (desperdiça cota; cache de disco ajuda, mas novas tentativas do juiz e prompts alterados ainda custam chamadas); permitir mudança de config no resume (casos incomparáveis).

### `index.json` é cache derivado, reconstruído a partir dos arquivos de run (`--rebuild-index`, automático quando inválido)
- **Status:** Ativa
- **Por quê:** ao adicionar `n_judged`, entradas legadas do index falhavam na validação de `RunIndex` e cada novo run crashava na atualização do index. Arquivos de run (config + casos) são a fonte de verdade; sumários são recomputados com o `summarize()` atual, então qualquer mudança de schema do sumário se autocura. Reconstrução automática quando o index não valida, após o novo arquivo de run ser escrito. Arquivos com sumário desatualizado são reescritos (casos intactos); `sample.json` nunca é indexado.
- **Rejeitado:** editar o JSON à mão (sujeito a erros, repete a cada mudança de schema); script de migração por versão (mais código que recomputar); tornar novos campos opcionais no schema (enfraquece os tipos no frontend para sempre).

---

## Experimentos

### Overrides de CLI para configs do RAG (`--top-k`, `--chunk-strategy`, `--prompt-version`)
- **Status:** Ativa
- **Por quê:** experimentos sem editar código. A config efetiva é validada (arquivo de prompt deve existir), gravada no run, e a função de resposta é construída *a partir dessa config* — o que está gravado é por construção o que rodou. Modelos continuam só via env. `--resume` reproduz as configs de RAG armazenadas e só exige que os campos derivados de env (modelos, rubrica) coincidam.
- **Rejeitado:** env vars para configs de RAG (fácil de esquecer o que estava configurado; não visível por run); registrar overrides separadamente da config (dois lugares para ler).

### `evals/compare.py`: deltas sobre casos julgados + flips por caso
- **Status:** Ativa
- **Por quê:** deltas de taxa de aprovação escondem churn (+1 corrigido, -1 quebrado = 0pp); flips por caso e critério mostram o que realmente mudou. Vereditos nulos e casos com erro nunca contam como flips. Sumários são recomputados no load, então runs antigos comparam bem.
- **Rejeitado:** comparar apenas números de sumário; diff do texto de resposta (ruidoso, não é um veredito).

### `latency_ms` exclui sono do rate-limiter e do backoff
- **Status:** Ativa
- **Por quê:** media nossa própria throttling, não o pipeline: com RPM baixo, a latência crescia com a ordem do caso. O módulo `llm` mantém um contador por thread dos segundos dormidos; o runner o subtrai. Latência ainda inclui o tempo de tentativas falhas que foram retriadas.
- **Rejeitado:** desabilitar o limiter durante evals (quebra a cota gratuita); medir apenas as chamadas brutas à API dentro do `llm` (perde tempo de recuperação/prompt, precisa de encanamento).

---

## Dashboard (frontend/)

### Dashboard estático lendo JSON copiado; sem backend
- **Status:** Ativa — ver também [ADR-0012](adr/0012-painel-estatico-modo-demo.md)
- **Por quê:** resultados já são arquivos; `npm run sync-data` copia `evals/results/<id>/` para `public/data/<id>/` (gitignored, gerado) e o app busca URLs relativas — deploy no GitHub Pages como arquivos estáticos. `base` padrão `./` (qualquer subpath), `VITE_BASE` sobrescreve.
- **Rejeitado:** servir resultados pelo app FastAPI (precisa de servidor para uma view somente-leitura); importar JSON no bundle (rebuild por run, engordam o bundle).

### Roteamento por hash (`#/cases?run=…&case=…`), filtros e seleção na URL
- **Status:** Ativa
- **Por quê:** funciona no Pages sem rewrites de servidor; toda view, filtro e caso aberto é um link compartilhável; sem dependência de router.
- **Rejeitado:** react-router com history mode (404s ao recarregar no Pages sem fallback hack).

### Helpers de dados espelham o Python, verificados contra fixture gerada pelo Python
- **Status:** Ativa
- **Por quê:** `summarize`, deltas e flips são reimplementados em `src/lib/metrics.ts` para que o Compare recompute sumários como `evals/compare.py`; uma vitest asserta que o sumário TS de `sample.json` é igual ao Python — os dois não podem divergir silenciosamente.
- **Rejeitado:** pré-computar comparações em Python para cada par de runs (n² arquivos); confiar nos sumários armazenados no Compare (desatualizam após mudanças de schema).

### Cores do gráfico: slot fixo por critério de uma paleta validada; status separado
- **Status:** Ativa
- **Por quê:** correctness/faithfulness/relevance/refusal sempre recebem o mesmo matiz (cor segue o critério, não a posição); a paleta de 4 slots passa nos testes CVD e visão normal em claro e escuro. Dois matizes claros ficam abaixo de 3:1 na superfície — todo gráfico tem legenda e uma view "Ver como tabela". Badges de veredito usam ícone + label com texto tinta; cor só reforça.
- **Rejeitado:** cores padrão do recharts (não testadas para CVD/escuro); texto colorido para vereditos (falha em contraste para amarelo/verde no claro).

### Recharts
- **Status:** Ativa
- **Por quê:** API React declarativa, container responsivo e tooltips nativos; dividido em chunk próprio para o código da app ficar pequeno.
- **Rejeitado:** SVG manual (mais código para eixos/tooltips); libs mais pesadas (echarts, plotly).

---

## UI de chat público

### Schema de resposta adiciona `contexts[{text, score}]`, `answer_model`, `latency_ms`
- **Status:** Ativa
- **Por quê:** a UI mostra quais chunks foram recuperados (e quão relevantes), qual modelo respondeu e quão rápido — sem esses campos o cliente não distingue resposta demo de resposta ao vivo nem mede qualidade de recuperação. `ContextItem` substituiu `str` em `RagResult.contexts`; o runner de evals foi atualizado para extrair `.text` de cada item — `Case.contexts: list[str]` continua inalterado.
- **Rejeitado:** endpoint separado `/chat/details` (round-trip extra); manter contextos como strings (o score é barato de passar e necessário para a UI mostrar confiança).

### Rate limit por IP em sliding window + cap diário global (em memória)
- **Status:** Ativa
- **Por quê:** protege a cota gratuita do Gemini de um cliente queimar tudo; em memória basta para um deploy de processo único, sem Redis. Rate limit por IP retorna 429 + `Retry-After`; cap diário e cota upstream esgotada retornam 503 + `Retry-After` (serviço indisponível, não culpa do cliente). Ambos os contadores resetam automaticamente (janela de IP: 60 s; cap: meia-noite UTC).
- **Rejeitado:** middleware (mais difícil de testar unitariamente com override de `Depends`); Redis (overkill para processo único, adiciona dependência).

### 429/5xx upstream mapeado para 503 `{error, retry_after}`; nunca repassar erros brutos da API
- **Status:** Ativa
- **Por quê:** mensagens de erro do Gemini podem conter IDs de cota, nomes de projeto ou outros detalhes internos. 503 "serviço temporariamente indisponível" é preciso e não vaza nada. O caminho 429 (por IP) continua 429 para clientes distinguirem "você está rápido demais" de "backend fora".
- **Rejeitado:** repassar `e.message` do `APIError` (vaza detalhes internos); usar 502 para cota esgotada (502 = erro de gateway, não cota; 503 é correto para "tente mais tarde").

### CORS origins via `get_cors_origins_at_startup()` (pydantic-settings, não `os.getenv`)
- **Status:** Ativa
- **Por quê (bug corrigido):** o `os.getenv("CORS_ORIGINS")` original lia apenas o ambiente do OS; pydantic-settings carrega `.env` em campos de modelo mas NÃO injeta em `os.environ` — um valor definido só no `.env` era silenciosamente ignorado e origins ficavam sempre vazios. Correção: `get_cors_origins_at_startup()` usa uma subclasse mínima de `BaseSettings` (sem campos obrigatórios) para ler `CORS_ORIGINS` do env / `.env`. `Settings` também expõe `cors_origins` como propriedade (via `cors_origins_raw: str` com `validation_alias="cors_origins"`) para que a mesma lógica seja acessível pelo objeto completo de settings. `cors_origins_raw` é `str` (não `list[str]`) para evitar que pydantic-settings tente JSON-parse em valores separados por vírgula, o que gera `SettingsError`. Middleware adicionado em tempo de import (antes do primeiro ASGI call); Starlette 1.10 lança `RuntimeError` se `add_middleware` é chamado dentro de um lifespan (o middleware stack é construído quando o evento lifespan dispara, antes do código do usuário rodar). Defaults de dev (`localhost:5173`) aplicam quando `CORS_ORIGINS` está ausente.
- **Rejeitado:** `os.getenv` (não lê `.env`); `add_middleware` baseado em lifespan (quebra no Starlette 1.10 — stack construído antes do código do lifespan do usuário rodar); tipo `list[str]` no campo (pydantic-settings faz JSON-parse e falha em strings com vírgula).

### run-010: v4 deixou a recusa em PT; heurística de idioma errou em s06_en; v5 + correção
- **Status:** Ativa
- **Problema 1:** `answer_v4` instruía o modelo a usar o idioma da pergunta, mas o `{{NO_ANSWER}}` continuava sendo a frase PT fixa — modelo ignorava a instrução para a recusa. Correção: `answer_v5` traz as duas frases literais (EN e PT) com condição explícita; `CorpusMeta` ganha `subject_en` (opcional, fallback para `subject`); `system_prompt()` renderiza `{{subject_en}}`.
- **Problema 2:** `detect_lang()` classificava resposta claramente inglesa (s06_en) como "pt" porque `"OS"` (sistema operacional) em um bullet markdown virava `"os"` (artigo PT plural). Correção: `"os"` removido de `_PT_STOPS` (homógrafo); `detect_lang` passa a retornar `None` em empate (zero stopwords ou contagens iguais); `None` não é falha no runner (apenas idioma confirmado causa falha).

### `answer_v4`: idioma da resposta via instrução no prompt
- **Status:** Ativa — ver [ADR-0015](adr/0015-idioma-resposta-via-prompt.md)
- **Decisão:** `answer_v4.md` herda as regras de `answer_v2.md` e acrescenta: responder no idioma da pergunta (inteiramente inglês → inglês; caso contrário → pt-BR); a recusa também segue o idioma. Nenhuma detecção de idioma no backend. `DatasetCase` ganha `expected_lang: "en"|"pt"` (opcional); o runner aplica heurística determinística de stopwords para validar o idioma da resposta. `answer_v2` permanece o default; `answer_v4` via `--prompt-version`.
- **Rejeitado:** detecção pré-LLM com biblioteca (adiciona dependência sem resolver o problema); prompt separado por idioma (proliferação); editar `answer_v2` (viola imutabilidade, ADR-0003).

### Modo demo no Chat: health-check `/health`, serve `demo-chat.json` se indisponível
- **Status:** Ativa — ver também [ADR-0012](adr/0012-painel-estatico-modo-demo.md)
- **Por quê:** o dashboard é uma página estática deployável no GitHub Pages sem servidor; sem modo demo mostraria um chat em branco com erro. `sync-data` gera `demo-chat.json` a partir do último run de evals — respostas reais do pipeline, não inventadas. A UI mostra um banner "modo demo" para o usuário saber que não está batendo no modelo ao vivo.
- **Rejeitado:** hard-coding de Q&A de exemplo (conteúdo inventado, não representativo); desabilitar a aba do chat sem servidor (inútil para um site de portfólio).

### Elemento nativo `<dialog>` para o drawer de detalhes do caso
- **Status:** Ativa
- **Por quê:** focus trap, Esc para fechar e clique no backdrop vêm de graça; sem JS para gerenciar foco ou bloquear scroll.
- **Rejeitado:** `div` customizado com `aria-modal` e gerenciamento manual de foco (mais código, mais edge cases).

### Correções de eval: deltas do compare sobre casos comuns; flag `cached` por caso; `--no-cache`

#### Deltas do `compare.py` sobre casos comuns apenas
- **Status:** Ativa
- **Decisão:** `format_comparison` usa sumários recomputados a partir dos casos presentes em AMBOS os runs (via `Comparison.common_summary_a/b`). Quando os conjuntos de casos diferem, uma nota é impressa e casos exclusivos são listados com seu veredito por caso (pass / fail: ... / error).
- **Por quê:** quando run A tem N casos e run B tem M casos, usar o sumário completo faz o delta depender de quais casos existem, não de se as respostas melhoraram. Restringir a casos comuns faz o delta responder "as respostas mudaram para as mesmas perguntas?".
- **Rejeitado:** sempre exigir conjuntos de casos idênticos (muito restritivo; runs podem diferir legitimamente se o dataset evoluiu); mostrar stats completas e comuns (ruidoso demais para saída CLI).

#### Flag `cached` por caso + `avg_latency_ms` exclui cache hits
- **Status:** Ativa
- **Decisão:** `Case.cached: bool = False` registra se a resposta LLM foi servida do cache de disco. `stats().avg_latency_ms` agora filtra casos cacheados (e casos de erro com latência nula). `--no-cache` em `evals/run.py` ignora o cache de disco para chamadas de resposta apenas (embeds e chamadas ao juiz não são afetados).
- **Por quê:** um cache hit custa ~1 ms (leitura de disco); incluí-lo na média de latência mascarava a latência real da API. Com caching habilitado, um segundo run do mesmo dataset mostra latência quase zero — `avg_latency_ms = null` quando todas as respostas vieram do cache torna isso explícito.
- **Rejeitado:** desabilitar o cache inteiro para runs de latência (desperdiça cota); uma métrica de latência separada ao lado de outra que inclui cache (mais campos de schema com benefício limitado).

### Resultados de evals versionados no repositório
- **Status:** Ativa — ver também [ADR-0008](adr/0008-resultados-versionados-git.md)
- **Decisão:** `evals/results/<corpus_id>/` (index, runs, sample) são rastreados pelo git.
- **Por quê:** os arquivos de resultado são a evidência primária do projeto (qual modelo, qual prompt, qual top_k gerou qual taxa de acerto) e a fonte de dados do dashboard estático. Sem versionamento, um resultado antigo se perde ao reexecutar; qualquer pessoa que clonar o projeto não consegue abrir o dashboard. Arquivos são pequenos (JSON de texto, dezenas de KB) e mudam raramente.
- **Rejeitado:** manter resultados fora do git e copiá-los manualmente (dificulta reprodução e colaboração); DVC / S3 (dependência extra desnecessária).

### Desacordo do juiz em s05 — expected corrigido; calibração humana necessária
- **Status:** Ativa
- **Decisão:** o campo `expected` de s05 ("O que ele fez com busca semântica?") foi corrigido para refletir a frase real da fonte (`curriculo.md`).
- **Por quê:** nos runs 001–005 o juiz reprovava respostas corretas do modelo em s05. O `expected` original era uma paráfrase mais curta que a fonte; o juiz cobrava a reescrita da página, mas o `expected` não a mencionava — desacordo sistemático. A correção torna o `expected` fiel à fonte.
- **Lição:** o LLM-juiz precisa de calibração humana periódica: um `expected` impreciso produz falsos negativos silenciosos. Revisar casos com discrepância recorrente entre runs é parte do ciclo de manutenção do dataset.

### Defaults RAG: top_k=8 e answer_v2 após runs 001–005 *(substituída)*
- **Status:** Substituída — `top_k` foi elevado para 12 em run-008; `rag_prompt_version` atualizado para `answer_v6` nesta entrada; ver [ADR-0013](adr/0013-top-k-8.md) e [ADR-0014](adr/0014-top-k-12.md)
- **Decisão (original):** `Settings.rag_top_k = 8` e `Settings.rag_prompt_version = "answer_v2"` como defaults após runs 001–005. `answer_v2` continua o default.
- **Por quê:** top_k=8 aumentava recall sem custo perceptível de latência; answer_v2 reduziu omissões em perguntas de síntese.
- **Rejeitado:** alterar `rag.TOP_K` e `rag.PROMPT_VERSION` diretamente (constantes de módulo não são configuráveis via env).

### Padrão passa a answer_v7 (regras de corpus desacopladas do prompt)
- **Status:** Ativa
- **Decisão:** `Settings.rag_prompt_version` atualizado para `"answer_v7"`. `answer_v7` = `answer_v5` + placeholder `{{regras_do_corpus}}`; cada corpus declara suas regras em `corpus.json["regras"]` (lista de strings). `rag.py` injeta as regras como linhas `"- rule"` ou remove o placeholder sem deixar linha em branco se a lista for vazia.
- **Motivo:** `answer_v6` embutiu a regra de contrato no prompt compartilhado. run-012 (kayky) mostrou que a regra de domínio da Vitta Distribuidora confundiu o modelo para perguntas sobre o Kayky — regressão em s04/s05. Mover a regra para `corpus.json` isola o impacto: cada corpus aplica só suas regras.
- **Equivalência provada por teste:** `render(v7, kayky) == render(v5, kayky)` e `render(v7, empresa) == render(v6, empresa)` byte-a-byte.
- **Rejeitado:** manter regra no prompt compartilhado (contamina corpora irrelevantes); prompt separado por corpus (proliferação de arquivos, duplica regras comuns).

### Padrão passa a answer_v6 *(substituída por answer_v7)*
- **Status:** Substituída
- **Decisão (original):** `Settings.rag_prompt_version` atualizado de `"answer_v2"` para `"answer_v6"` como prompt padrão do sistema (chat e eval runs sem `--prompt-version` explícito).
- **Motivo:** `answer_v6` acumula todas as melhorias anteriores — regra de idioma (EN/PT-BR via instrução no prompt), recusa bilíngue explícita com `{{subject_en}}` e regra de ID+fornecedor para contratos.
- **Evidência:** run-011 kayky (answer_v5, 32/32, 100%), run-003/004 empresa (answer_v6, 25/28, 89%). Falhas conhecidas: s01 (cálculo de janela de 90 dias), s05 (aritmética de receita), n04 (recusa incorreta) — mantidas como metas de melhoria futura.
- **Por que foi substituída:** run-012 kayky com answer_v6 mostrou regressão em s04/s05 — regra de contrato da Vitta no prompt compartilhado degradou respostas sobre o Kayky.

### `answer_v2.md`: regra extra para perguntas de resumo/visão geral
- **Status:** Ativa — ver [ADR-0003](adr/0003-prompts-versionados-imutaveis.md)
- **Decisão:** `answer_v2.md` herda todas as regras de `answer_v1.md` e acrescenta: para perguntas de resumo ou visão geral, citar todos os empregadores, projetos e clientes presentes no contexto sem omitir nenhum.
- **Por quê:** nos casos de categoria `synthesis`, o modelo às vezes omitia itens ao resumir. Uma regra explícita na v2 corrige isso sem alterar o comportamento das perguntas factuais (v1 permanece como referência histórica).
- **Rejeitado:** editar `answer_v1.md` (quebraria o princípio de imutabilidade; invalidaria comparações com runs anteriores); prompt separado por categoria (mais complexo, exige lógica de seleção no runner).

### Hook customizado `useAsync`; sem biblioteca de data-fetching
- **Status:** Ativa
- **Por quê:** o dashboard busca no máximo dois arquivos JSON por view (index + run); 15 linhas cobrem todo o ciclo de vida (cancelamento de respostas desatualizadas baseado em key, estados loading/error/ok) sem dependência extra.
- **Rejeitado:** SWR / React Query (pesados para arquivos estáticos somente-leitura sem invalidação de cache nem mutations).

---

## Atualização de corpus: `projetos.md` + chunker por cabeçalho, `corpus_hash`, `answer_v3`

### `projetos.md` e chunker por cabeçalho `##`
- **Status:** Ativa — ver [ADR-0002](adr/0002-chunking-secao-cabecalho.md)
- **Decisão:** adicionado `backend/data/kayky/sources/projetos.md` com seções `##` e separadores `---`, escrito em primeira pessoa. Novo `chunk_by_heading(text)` em `rag.py`: cada `## <Título>` vira um chunk prefixado com "Projeto: <Título>"; linhas `---` e preamble antes do primeiro `##` são descartados. `chunk_source()` despacha automaticamente: arquivos com `##` usam `chunk_by_heading`, demais usam `chunk()`. `build_index` chama `chunk_source` em vez de `chunk`.
- **Por quê:** `curriculo.md` usa cabeçalhos em MAIÚSCULAS e blocos por linha em branco; `projetos.md` tem uma seção por empresa/projeto com texto contínuo. Comportamentos separados evitam fragmentar seções de projeto.
- **Rejeitado:** estratégia única parametrizada (lógica condicional por arquivo dentro da função de chunking, misturando responsabilidades); detecção por nome de arquivo (frágil ao renomear).

### `corpus_hash` em `RunConfig`
- **Status:** Ativa — ver [ADR-0009](adr/0009-config-completa-por-run.md)
- **Decisão:** `RunConfig` ganha `corpus_hash: str = ""` (SHA-256[:16] das fontes + estratégia de chunking). Calculado antes de salvar o run. `compare.py` emite aviso visível quando os dois hashes diferem e não são vazios. Runs antigos carregam com `corpus_hash=""` e não disparam o aviso.
- **Por quê:** sem rastrear o corpus, comparar run-001 (apenas curriculo.md) com um run pós-adição de projetos.md não faz sentido — diferenças de qualidade podem vir do corpus, não do prompt.
- **Rejeitado:** hash do índice em memória (calculado de forma preguiçosa, não disponível ao salvar); campo separado fora de `RunConfig` (dificulta leitura no dashboard).

### `answer_v3.md`: fonte em primeira pessoa; resposta sempre em terceira pessoa + prosa de resumo
- **Status:** Ativa — ver [ADR-0003](adr/0003-prompts-versionados-imutaveis.md)
- **Decisão:** `answer_v3.md` herda as regras de `answer_v2.md` e acrescenta: (a) a fonte é escrita em primeira pessoa pelo próprio Kayky — sempre responder na terceira pessoa; (b) resumos em prosa natural por empregador/projeto, sem listar competências nem "não tem experiência" a não ser que seja perguntado. Não é o default do sistema.
- **Por quê:** `projetos.md` é escrito em primeira pessoa ("Trabalhei..."); sem a regra (a), o modelo pode espelhar "Trabalhei na Click Jobs...", incorreto para um assistente sobre Kayky.
- **Rejeitado:** alterar `answer_v2.md` (quebraria a imutabilidade; invalidaria comparações); pós-processamento da resposta no backend (adiciona latência e ponto de falha).

### `must_include` aceita alternativas (dataset v3)
- **Status:** Ativa — ver [ADR-0005](adr/0005-must-include-antes-do-juiz.md)
- **Decisão:** cada item de `must_include` pode ser string (backward-compatible) ou lista de strings alternativas (any-of). `normalize()` em `dataset.py` agora também remove acentos via NFKD. `dataset_version: str = ""` adicionado a `RunConfig` ("v3" em novos runs; `""` em runs antigos). Schema atualizado: `must_include_missing: list[str | list[str]]`. Regenerados: `results.schema.json`, `index.schema.json`, `frontend/src/types.ts`. `CaseDrawer.tsx` renderiza itens de lista como `[a | b]`.
- **Por quê:** run-006 gerou regressão falsa no caso f06 porque o modelo respondeu "março de 2025" em vez de "03/2025". O match literal exigia exatamente o formato do curriculo.md; formulações por extenso são igualmente corretas.
- **Rejeitado:** remover `must_include` de f06 (perde verificação determinística para datas); ampliar `expected` para incluir todas as variantes (redundante e frágil); match por regex (mais poderoso que necessário).

### Abstração de corpus: kayky como corpus padrão
- **Status:** Ativa — ver [ADR-0010](adr/0010-corpus-por-pasta.md)
- **Decisão:** fontes em `backend/data/<corpus_id>/sources/`; datasets em `evals/datasets/<corpus_id>.jsonl`; resultados em `evals/results/<corpus_id>/`. Corpus atual `kayky` manteve histórico via `git mv`. `RunConfig` ganha `corpus_id: str = "kayky"`. `corpus_hash` existente preservado (`kayky` gera `0c0cb3b44ba97ccb`, idêntico ao run-008 — 26/26 casos inalterados). API: `POST /chat` aceita `corpus_id` opcional (422 se desconhecido); `GET /corpora` lista ids + metadados. CLI: `--corpus` em `evals/run.py`, `evals/compare.py`, `evals/validate_dataset.py` (padrão `kayky`).
- **Por quê:** permitir um segundo corpus sem mexer na lógica existente; isolamento total de índice, dataset e resultados por corpus. Padrão `kayky` mantém compatibilidade retroativa.
- **Rejeitado:** corpus como env var (sem múltiplos corpora simultâneos na API); corpus como subdiretório dentro de `sources/` existente (mistura arquivos de corpora distintos); migration script separado (pydantic default torna a migração transparente).

### top_k=12: novo padrão do sistema
- **Status:** Ativa — ver [ADR-0014](adr/0014-top-k-12.md)
- **Decisão:** `Settings.rag_top_k` alterado de 8 para 12. Ponto único de verdade; `--top-k` ainda sobrescreve via CLI.
- **Evidência (run-007 vs run-008 no dataset de 26 casos):** s10 ("faça um resumo profissional"): fail → pass com top_k=12; sem regressões em outros casos; fidelidade e relevância 100% nos dois runs.
- **Trade-off:** latência média ~6,7 s (vs ~5 s com top_k=8); síntese ~9,5 s. Aceitável para o caso de uso.
- **Ressalva:** ajustado no conjunto de desenvolvimento (n=26). Wilson lower bound ~87% com IC 95%. Validar com conjunto maior antes de generalizar.
- **Rejeitado:** top_k=16 (latência acima de 12 s em síntese; ganho marginal não justifica); manter top_k=8 (s10 continuaria falhando em resumos que exigem visão completa do currículo).

### Prompts agnósticos ao corpus via `{{subject}}`
- **Status:** Ativa — ver [ADR-0010](adr/0010-corpus-por-pasta.md) e [ADR-0003](adr/0003-prompts-versionados-imutaveis.md)
- **Decisão:** `answer_v*/judge_v*` usam `{{subject}}` como único placeholder de nome; cada `corpus.json` tem campo `"subject"` obrigatório. Optionalmente, `"no_answer"` explicita a mensagem de recusa. Renderização ocorre em `system_prompt()` / `load_rubric()` no momento do uso, não em carga.
- **Por quê:** um único template por versão de prompt, independente do corpus, é mais fácil de manter e testar.
- **Rejeitado:** par `answer_vN_<corpus>.md` / `judge_vN_<corpus>.md` por corpus (proliferação de arquivos; mudança de rubrica obriga duplicação); subject como campo de `Settings` (impossibilitaria múltiplos corpora simultâneos).

---

## Ingestão de PDF (pypdf, extraction_mode="layout")

- **Status:** Ativa — ver [ADR-0011](adr/0011-ingestao-pdf-pypdf-layout.md)
- **Decisão:** usar `pypdf` para extração de texto de PDFs, com `extraction_mode="layout"` como padrão e fallback automático para `"plain"` quando o modo layout retorna texto vazio. Chunk = uma página; prefixo `[<arquivo> p.<N>]` no texto do chunk para rastreabilidade.
- **Por quê:** corpora empresariais frequentemente incluem tabelas em PDF. O modo layout mantém linhas de tabela intactas numa única linha. Fallback para plain garante que PDFs sem layout estruturado ainda sejam indexados. `corpus_hash` inclui `pdf_extract_mode` apenas quando há PDFs — corpora md-only (como kayky) não mudam de hash ao adicionar o parâmetro, preservando retrocompatibilidade com runs anteriores.
- **Rejeitado:** PDFMiner (mais pesado, sem fallback limpo); LangChain PDF loaders (dependência desnecessária); chunk por parágrafo em vez de por página (perde a âncora de página, dificulta citação de fonte).

---

### `answer_v8`: não voluntariar lista de "sem experiência" + must_not_include no dataset

- **Status:** Ativa — default permanece `answer_v7` até evals passarem
- **Problema:** em perguntas gerais ("Fale sobre as experiências dele"), o modelo listava tecnologias em que o Kayky não tem experiência (NestJS, Kubernetes, Kotlin…), poluindo a resposta com informação não solicitada.
- **Decisão:**
  1. `answer_v8.md` = `answer_v7` + regra: "Não mencione tecnologias, competências ou tópicos que o usuário não perguntou. Diga que não tem experiência com algo somente quando a pergunta for especificamente sobre aquele item ou sobre lacunas/limitações."
  2. `DatasetCase` ganha campo `must_not_include: list[str]` (padrão `[]`): qualquer termo encontrado na resposta (case/accent-insensitive) = falha determinística antes do juiz. `Case` em `schemas.py` ganha `must_not_include_found`. Dataset v5 → v6.
  3. Casos novos no kayky: `s12`/`s12_en` (síntese geral com must_not_include) e `f13`/`f13_en` (guard: pergunta direta sobre Kubernetes → esperado "sem experiência"; sem must_not_include, para verificar que a regra não impede respostas corretas quando perguntado diretamente).
- **Rejeitado:** pós-processar a resposta no backend para remover frases de "sem experiência" (frágil, dependente de heurística de texto); testar só via juiz (não garante falha determinística; juiz pode ser leniente).

---

## redesign: tema laranja, só claro; removido tema escuro

- **Status:** Ativa
- **Decisão:**
  1. Substituído o layout com cabeçalho superior por sidebar esquerda de 230 px (fundo `#24252C`) com submenu expansível por corpus, seção de evals (Visão geral, Comparar, Casos) e Documentos no rodapé com badge de contagem.
  2. Nova paleta laranja/coral (`--accent: #E5694B`, `--tint: #FEF1EC`) aplicada somente no modo claro. Removido completamente o suporte a tema escuro (tokens dark, toggle, chave localStorage).
  3. Rotas renomeadas para pt-BR: `overview→visao-geral`, `compare→comparar`, `cases→casos`, `docs→documentos`.
  4. Tela do chat redesenhada: estado vazio com hero icon, label "EVALS", título "Como posso ajudar?" e 3 cards de sugestão vindos de `corpus.sugestoes`; rodapé de disclaimer por corpus via `corpus.rodape`.
  5. Rail direito "Fontes" (colapsável) abre automaticamente quando a última resposta tem fontes; cada chip leva à aba Documentos na página/arquivo correto.
  6. Sidebar colapsa para ícones (`56 px`) abaixo de `900 px` e some abaixo de `640 px`.
- **Rejeitado:** manter dark mode com tokens orange (exigiria dobrar todos os overrides CSS; complexidade sem benefício concreto no contexto demo/portfólio).
