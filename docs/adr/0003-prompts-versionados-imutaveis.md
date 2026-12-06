# ADR-0003: Prompts de resposta e rubrica versionados e imutáveis

- **Status:** Aceita
- **Data:** 2026-12-01

## Contexto

O prompt de resposta e a rubrica do juiz determinam o comportamento do pipeline. Comparar dois runs só é válido se o prompt for o mesmo em ambos. Editar um arquivo de prompt em uso invalida todas as comparações anteriores sem aviso.

## Decisão

- Cada versão de prompt é um arquivo separado em `backend/app/prompts/`: `answer_v1.md`, `answer_v2.md`, `answer_v3.md`, `judge_v1.md`.
- Arquivos existentes **nunca são editados**. Uma mudança gera um arquivo novo com número incrementado.
- As constantes `PROMPT_VERSION` (em `rag.py`) e `JUDGE_PROMPT_VERSION` (em `judge.py`) apontam para a versão padrão do sistema.
- A versão usada em cada run é gravada em `RunConfig.prompt_version` e `RunConfig.judge_prompt_version`.
- Placeholders: `{{subject}}` (nome do corpus) e `{{NO_ANSWER}}` (frase de recusa) são resolvidos em tempo de uso por `system_prompt()` e `load_rubric()`.
- O padrão atual do sistema é `answer_v2` (configurável via `RAG_PROMPT_VERSION` em `.env`).

## Alternativas consideradas

- **Prompt inline no código (f-string):** sem versionamento, difícil de revisar via diff, não registrado por run.
- **Editar o arquivo existente:** invalida comparações com runs anteriores sem deixar rastro.
- **Um arquivo de prompt por corpus:** proliferação de arquivos; mudança de rubrica obriga duplicação; `{{subject}}` resolve o problema sem arquivos extras.

## Consequências

### Ganhos
- `evals/compare.py` avisa quando os dois runs têm `prompt_version` diferente.
- Mudanças de prompt são rastreáveis via `git log`.
- Versão do prompt muda a chave de cache do LLM — uma mudança de prompt invalida respostas cacheadas da versão anterior automaticamente.

### Perdas
- Acúmulo de arquivos de versão ao longo do tempo (custo mínimo para arquivos de texto pequenos).

## Evidências

- Arquivos: `backend/app/prompts/answer_v1.md`, `answer_v2.md`, `answer_v3.md`, `judge_v1.md`.
- Implementação: `backend/app/rag.py::system_prompt()`, `backend/app/judge.py::load_rubric()`.
- Schema: `backend/app/schemas.py` — campos `RunConfig.prompt_version`, `RunConfig.judge_prompt_version`.
- Commit que adicionou `answer_v2`: `feat(prompts): adiciona answer_v2 com regra para perguntas de resumo` (2026-12-01).
