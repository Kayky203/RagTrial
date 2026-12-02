# project-evals

RAG que responde perguntas sobre a experiência profissional do Kayky, com um painel de evals
LLM-as-judge que pontua as respostas contra um dataset real.

## Arquitetura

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

**Componentes principais**

| Camada | Onde | Detalhe |
|--------|------|---------|
| Chunker | `backend/app/rag.py` | `section` (cabeçalhos MAIÚSCULOS de curriculo.md) ou `heading` (`## ` de projetos.md), auto-detectado por arquivo |
| Embeddings + índice | `backend/app/rag.py` | In-memory, construído lazily; `llm.embed` com cache em disco |
| Answer | `backend/app/prompts/answer_vN.md` | Prompt versionado; contexto numerado no user message |
| Judge | `backend/app/prompts/judge_vN.md` | Rubric versionada; JSON mode + validação pydantic |
| Runner | `evals/run.py` | Deterministic check (`must_include`) antes do judge; `--resume` retoma erros |
| Dashboard | `frontend/` | Vite + React, lê JSON copiados por `npm run sync-data` |

## Resultados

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

## Jornada dos runs

**run-001 — baseline** `top_k=4, answer_v1`: 23/26 (88%). Três casos falhando por recuperação
insuficiente — perguntas de síntese não tinham contexto suficiente com apenas 4 chunks.

**run-002/003 — top_k 4→6**: 25/26 (96%). Dois casos de síntese resolvidos; um restante (s10)
ainda falhava por necessitar de visão mais abrangente do currículo.

**run-004 — top_k 6→8**: manteve 25/26. Sem melhora em s10; a melhora veio do prompt.

**run-005 — answer_v2**: 26/26 (100%) ✓. Regra explícita de listagem em perguntas de síntese
(citar todos os empregadores/projetos do contexto sem omitir) resolveu o caso restante.

**run-006 — corpus +projetos.md**: 24/26 (92%) — aparente regressão. Duas causas:
- **f06**: falso negativo — `must_include` usava match literal `"03/2025"`, mas o modelo
  respondeu `"março de 2025"`, igualmente correto.
- **s10**: retrieval insuficiente — com mais chunks no índice, top_k=8 não trazia contexto
  suficiente para o resumo profissional completo.

**run-007 — dataset v3 (must_include any-of)**: 25/26 (96%). f06 corrigido com alternativas
`["03/2025","março de 2025","mar/2025"]`; s10 ainda falhava por recuperação.

**run-008 — top_k 8→12**: 26/26 (100%) ✓. s10 resolvido — 12 chunks trazem o contexto
completo para resumos profissionais abrangentes.

## Limitações

- **Dataset pequeno (n=26) ajustado no próprio dev set.** Wilson lower bound para 26/26 com
  IC 95% é ~87%. Os hiperparâmetros (top_k, prompt) foram escolhidos observando esse conjunto,
  então a taxa real de acerto em perguntas novas pode ser menor.
- **Juiz LLM não calibrado contra avaliação humana.** Falsamente positivos e negativos do juiz
  não são medidos. `docs/decisions.md` registra um caso de desacordo sistemático já corrigido
  (s05, expected impreciso).
- **Execução única por run.** Sem medida de variância — uma execução diferente do mesmo run pode
  produzir um resultado diferente por nondeterminismo do modelo.
- **Latência:** ~6,7 s média com top_k=12; perguntas de síntese chegam a ~9,5 s. A API gratuita
  do Gemini impõe cota diária, o que pode interromper um run a partir de ~20–25 chamadas.
- **Corpus manual.** `curriculo.md` e `projetos.md` são fontes estáticas; mudanças no currículo
  exigem atualização manual e um novo run.

## Como rodar

### Pré-requisitos

Copie `.env.example` para `.env` e preencha `GEMINI_API_KEY`, `ANSWER_MODEL`, `JUDGE_MODEL`,
`EMBED_MODEL`. Sem esses valores o backend recusa na inicialização.

### Backend

```bash
cd backend/
uv sync
uv run uvicorn app.main:app --reload   # API em localhost:8000
uv run pytest                          # testes
```

### Frontend (dashboard)

```bash
# da raiz: gera evals/results/ → public/data
npm run sync-data --prefix frontend

cd frontend/
npm install
npm run dev        # dashboard em localhost:5173
npm test           # vitest
npm run build      # build de produção
```

### Evals

```bash
# da raiz
uv run --project backend python -m evals.validate_dataset

# executar um run (--limit N para subset; --top-k, --prompt-version para experimentos)
uv run --project backend python -m evals.run --name meu-run

# retomar casos com erro (quota diária)
uv run --project backend python -m evals.run --resume meu-run

# comparar dois runs
uv run --project backend python -m evals.compare run-007 run-008

# regenerar tabela de resultados no README
python3 scripts/gen_readme_table.py
```

## Roadmap

- **Validação humana** de um subconjunto dos casos — calibrar o juiz LLM e medir taxa de
  desacordo antes de confiar nas métricas.
- **Conjunto de teste separado** — evitar overfitting ao dev set de 26 casos; introduzir casos
  novos que nunca guiaram escolhas de hiperparâmetro.
- **Múltiplas execuções por configuração** — estimar variância do modelo e do juiz; hoje um
  único run não permite distinguir ganho real de flutuação aleatória.
- **answer_v3 como default** — após validar que a perspectiva em terceira pessoa e as narrativas
  de projeto em prosa melhoram sínteses para leitores externos.
- **Dataset maior** — mais perguntas de síntese e de borda (`no_answer` ambíguo, datas cruzadas
  entre projetos) para aumentar a confiança estatística.
